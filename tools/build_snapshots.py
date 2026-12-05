#!/usr/bin/env python3
"""Stage pinned upstream source trees without running hooks or checking out upstream files."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


GIT_SETTINGS = ["-c", "core.hooksPath=/dev/null", "-c", "maintenance.auto=false", "-c", "gc.auto=0"]


class ImportFailure(Exception):
    """A precondition or Git operation failed."""


def git(repo, *args, data=None, env=None, check=True):
    cmd = ["git", *GIT_SETTINGS, "-C", str(repo), *args]
    process = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    if check and process.returncode:
        detail = process.stderr.decode(errors="replace").strip()
        raise ImportFailure(f"git {args[0]} failed in {repo}: {detail}")
    return process


def line(repo, *args, env=None):
    return git(repo, *args, env=env).stdout.decode("ascii").strip()


def github_name(name):
    parts = name.split("/")
    return (len(parts) == 2 and
            all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) and not part.startswith(".")
                for part in parts))


def github_url_matches(raw, name):
    value = raw.decode().strip().removesuffix(".git").casefold()
    return value in {f"https://github.com/{name}".casefold(),
                     f"git@github.com:{name}".casefold(),
                     f"ssh://git@github.com/{name}".casefold()}


def sources(manifest):
    rows = json.loads(manifest.read_text())["sources"]
    seen = set()
    for entry in rows:
        name = entry["repo"]
        if not github_name(name):
            raise ImportFailure(f"Invalid GitHub owner/repository: {name!r}")
        if entry["path"] != f"upstreams/{name}" or name.casefold() in seen:
            raise ImportFailure(f"Duplicate or invalid path for {name}")
        seen.add(name.casefold())
        if not re.fullmatch(r"[0-9a-f]{40}", entry["commit"]):
            raise ImportFailure(f"Expected a full lowercase commit hash for {name}")
        if "tree" in entry and not re.fullmatch(r"[0-9a-f]{40}", entry["tree"]):
            raise ImportFailure(f"Invalid pinned root tree for {name}")
        if entry["mode"] not in {"snapshot", "submodule"}:
            raise ImportFailure(f"Unknown inclusion mode for {name}")
        nested_paths = set()
        for nested in entry.get("nestedSubmodules", []):
            path = nested["path"]
            if (path in nested_paths or
                    any(not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", p) for p in path.split("/")) or
                    not github_name(nested["repo"]) or not re.fullmatch(r"[0-9a-f]{40}", nested["commit"])):
                raise ImportFailure(f"Invalid nested submodule pin for {name}: {path!r}")
            nested_paths.add(path)
    return rows


def module_map(repo, config):
    result = git(repo, "config", "--file", str(config), "--null", "--get-regexp",
                 r"^submodule\..+\.path$", check=False)
    if result.returncode not in (0, 1):
        raise ImportFailure("Could not read staged .gitmodules")
    mapping = {}
    for record in result.stdout.rstrip(b"\0").split(b"\0") if result.stdout else []:
        key, value = record.decode().split("\n", 1)
        if value in mapping:
            raise ImportFailure(f"Multiple submodule sections claim {value}")
        mapping[value] = key.rsplit(".", 1)[0]
    return mapping


def nested_modules(repo, tree, entry, scratch):
    expected = {sub["path"]: sub for sub in entry.get("nestedSubmodules", [])}
    actual = {}
    for record in git(repo, "ls-tree", "-rz", tree).stdout.split(b"\0"):
        if record.startswith(b"160000 "):
            fields, path = record.split(b"\t", 1)
            actual[path.decode()] = fields.split()[2].decode()
    if actual != {path: sub["commit"] for path, sub in expected.items()}:
        raise ImportFailure(f"Nested gitlinks disagree with lock for {entry['repo']}: {actual!r}")
    if not actual:
        return []
    data = git(repo, "show", f"{tree}:.gitmodules").stdout
    src_config = scratch / "source.gitmodules"
    src_config.write_bytes(data)
    sections = module_map(repo, src_config)
    result = []
    for path, sub in expected.items():
        if path not in sections:
            raise ImportFailure(f"Missing upstream nested submodule section for {entry['repo']}/{path}")
        url = git(repo, "config", "--file", str(src_config), "--get", sections[path] + ".url").stdout
        if not github_url_matches(url, sub["repo"]):
            raise ImportFailure(f"Unexpected nested submodule URL for {entry['repo']}/{path}")
        result.append((entry["path"] + "/" + path, sub["repo"]))
    return result


def expose_nested_modules(repo, config, nested, check_only=False):
    sections = module_map(repo, config)
    for path, name in nested:
        expected_url = f"https://github.com/{name}.git"
        if path in sections:
            url = git(repo, "config", "--file", str(config), "--get", sections[path] + ".url").stdout
            if url.decode().strip() != expected_url:
                raise ImportFailure(f"Unexpected top-level URL for nested submodule {path}")
        elif check_only:
            raise ImportFailure(f"Missing top-level section for nested submodule {path}")
        else:
            key = "submodule." + path
            if key in sections.values():
                raise ImportFailure(f"Submodule section name already used for another path: {path}")
            git(repo, "config", "--file", str(config), key + ".path", path)
            git(repo, "config", "--file", str(config), key + ".url", expected_url)


def open_source(repo, entry, sandbox, local_root, metadata_only=False):
    name, sha = entry["repo"], entry["commit"]
    if local_root:
        candidates = [local_root / name, local_root / name.replace("/", "--"),
                      local_root / (name + ".git")]
        upstream = next((p for p in candidates if p.is_dir()), None)
        if upstream is None:
            raise ImportFailure(f"Missing pinned local clone of {name} below {local_root}")
    else:
        upstream = sandbox / "upstream"
        git(repo, "init", "--quiet", "--bare", str(upstream))
        fetch = ["fetch", "--no-tags", "--no-recurse-submodules", "--depth=1"]
        if metadata_only:
            fetch.append("--filter=blob:none")
        git(upstream, *fetch, f"https://github.com/{name}.git", sha)
    if line(upstream, "rev-parse", "--verify", f"{sha}^{{commit}}") != sha:
        raise ImportFailure(f"Upstream pin is not the expected commit: {name}")
    return upstream, line(upstream, "rev-parse", f"{sha}^{{tree}}")


def import_objects(repo, upstream, tree):
    # A tree-only pack has no commits or parent edges. It therefore never changes
    # the destination's history depth. The pack streams between the processes.
    common = ["git", *GIT_SETTINGS, "-C"]
    with tempfile.TemporaryFile() as sender_error:
        sender = subprocess.Popen([*common, str(upstream), "pack-objects", "--stdout",
                                   "--revs"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=sender_error)
        try:
            sender.stdin.write((tree + "\n").encode("ascii"))
            sender.stdin.close()
            receiver = subprocess.run([*common, str(repo), "index-pack", "--stdin"],
                                      stdin=sender.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            sender.stdout.close()
            send_rc = sender.wait()
            if receiver.returncode or send_rc:
                sender_error.seek(0)
                error = receiver.stderr + sender_error.read()
                raise ImportFailure(f"Could not transfer pinned tree: {error.decode(errors='replace')}")
        finally:
            if sender.poll() is None:
                sender.kill()
                sender.wait()
            sender.stdout.close()


def check_blob_sizes(repo, tree):
    entries = git(repo, "ls-tree", "-rlz", tree).stdout.split(b"\0")
    for item in filter(None, entries):
        fields, path = item.split(b"\t", 1)
        _, kind, oid, size = fields.split()
        if kind == b"blob" and int(size) > 100 * 1024 * 1024:
            raise ImportFailure(f"GitHub blob limit exceeded by {path!r} ({size.decode()} bytes; {oid.decode()})")


def replace_index(index, shadow, original):
    lock = index.with_name(index.name + ".lock")
    try:
        handle = lock.open("xb")
    except FileExistsError as exc:
        raise ImportFailure("Git index is locked by another operation") from exc
    owned = os.fstat(handle.fileno())
    published = False
    try:
        with handle:
            if index.read_bytes() != original:
                raise ImportFailure("Git index changed during import. Retry on a clean checkout.")
            with shadow.open("rb") as contents:
                shutil.copyfileobj(contents, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(lock, index)
        published = True
    finally:
        # A subsequent writer can create a new lock immediately after the rename.
        # Never unlink that new lock. On failure, only clean up our own inode.
        if not published:
            try:
                current = lock.lstat()
                if (current.st_dev, current.st_ino) == (owned.st_dev, owned.st_ino):
                    lock.unlink()
            except FileNotFoundError:
                pass


def process_group(repo, rows, local_root, commit, gitdir):
    head = line(repo, "rev-parse", "--verify", "HEAD")
    index = Path(os.fsdecode(git(repo, "rev-parse", "--path-format=absolute", "--git-path", "index").stdout.rstrip(b"\n")))
    stage_before = line(repo, "write-tree")
    original = index.read_bytes()
    work_config = repo / ".gitmodules"
    if work_config.is_symlink() or (work_config.exists() and not work_config.is_file()):
        raise ImportFailure("Expected .gitmodules to be a regular file.")
    original_config = git(repo, "show", f"{head}:.gitmodules", check=False)
    base_config = original_config.stdout if original_config.returncode == 0 else b""
    actual_config = work_config.read_bytes() if work_config.is_file() else b""
    committed_tree = line(repo, "rev-parse", f"{head}^{{tree}}")

    with tempfile.TemporaryDirectory(prefix="apps-snapshot-", dir=gitdir) as folder:
        tmp = Path(folder)
        shadow = tmp / "index"
        environ = {**os.environ, "GIT_INDEX_FILE": str(shadow)}
        # Start from HEAD to recreate a proposed state independently of any staged files.
        # Copy the current index when clean so prior imported skip-worktree bits persist.
        if stage_before == committed_tree:
            shutil.copyfile(index, shadow)
        else:
            git(repo, "read-tree", head, env=environ)
        cfg = tmp / "modules"
        cfg.write_bytes(base_config)
        modules = module_map(repo, cfg)
        changed = []
        for number, row in enumerate(rows):
            name, pin, prefix = row["repo"], row["commit"], row["path"]
            record = git(repo, "ls-tree", "-z", head, "--", prefix).stdout
            if not record:
                raise ImportFailure(f"Missing initial gitlink for {name}")
            mode, kind, oid = record.split(b"\t", 1)[0].decode().split()
            if mode == "160000" and (oid != pin or prefix not in modules):
                raise ImportFailure(f"Initial .gitmodules section or pin disagrees for {name}")
            if mode == "160000":
                url = git(repo, "config", "--file", str(cfg), "--get", modules[prefix] + ".url").stdout
                if not github_url_matches(url, name):
                    raise ImportFailure(f"Initial submodule URL disagrees for {name}")
            if row["mode"] == "submodule":
                if mode != "160000":
                    raise ImportFailure(f"Expected gitlink for {name}")
                continue

            source_dir = tmp / str(number)
            source_dir.mkdir()
            upstream, tree = open_source(repo, row, source_dir, local_root, metadata_only=(mode == "040000"))
            if row.get("tree", tree) != tree:
                raise ImportFailure(f"Locked tree differs from pinned commit for {name}")
            if mode == "040000":
                if oid != tree or prefix in modules:
                    raise ImportFailure(f"Committed snapshot differs from pinned source for {name}")
                nested = nested_modules(repo, tree, row, source_dir)
                expose_nested_modules(repo, cfg, nested, check_only=True)
                print(f"verified {name} {pin}", flush=True)
                continue
            if kind != "commit":
                raise ImportFailure(f"Unexpected existing path type for {name}")
            nested = nested_modules(upstream, tree, row, source_dir)
            existing = repo / prefix
            if existing.is_symlink() or (existing.exists() and
                    (not existing.is_dir() or any(existing.iterdir()))):
                raise ImportFailure(f"Use a clean checkout with the submodule uninitialized: {prefix}")
            import_objects(repo, upstream, tree)
            check_blob_sizes(repo, tree)
            git(repo, "update-index", "--force-remove", "--", prefix, env=environ)
            git(repo, "read-tree", "-i", f"--prefix={prefix}/", tree, env=environ)
            # Imported paths are not materialized in this worktree. Preserve their
            # exact bytes/modes in the index and silence worktree deletion noise.
            names = git(repo, "ls-tree", "-rz", "--name-only", tree).stdout.split(b"\0")
            prefixes = [(prefix + "/").encode() + item for item in names if item]
            if prefixes:
                git(repo, "update-index", "--skip-worktree", "-z", "--stdin",
                    data=b"\0".join(prefixes) + b"\0", env=environ)
            git(repo, "config", "--file", str(cfg), "--remove-section", modules[prefix])
            # A repin may delete, rename, or retarget nested dependencies.
            for old_path, section in module_map(repo, cfg).items():
                if old_path.startswith(prefix + "/"):
                    git(repo, "config", "--file", str(cfg), "--remove-section", section)
            expose_nested_modules(repo, cfg, nested)
            changed.append((name, prefix, tree))
            print(f"prepared {name} {pin}", flush=True)
            shutil.rmtree(source_dir)
        if changed:
            config_blob = line(repo, "hash-object", "-w", str(cfg))
            git(repo, "update-index", "--add", "--cacheinfo", f"100644,{config_blob},.gitmodules", env=environ)
        new_tree = line(repo, "write-tree", env=environ)
        for name, path, tree in changed:
            if line(repo, "rev-parse", f"{new_tree}:{path}") != tree:
                raise ImportFailure(f"Git tree equality check failed for {name}")
        if stage_before not in {committed_tree, new_tree}:
            raise ImportFailure("The index contains other staged changes; use a clean disposable checkout.")
        if actual_config not in {base_config, cfg.read_bytes()}:
            raise ImportFailure("Working .gitmodules contains unrelated changes.")
        if new_tree == committed_tree:
            return
        if line(repo, "rev-parse", "HEAD") != head:
            raise ImportFailure("HEAD changed during import.")
        if stage_before != new_tree:
            replace_index(index, shadow, original)
        if actual_config != cfg.read_bytes():
            shutil.copyfile(cfg, work_config)
        if commit:
            git(repo, "commit", "--quiet", "--no-gpg-sign", "-m", f"Import pinned source for {changed[0][0]}")
            print(f"committed {changed[0][0]} {line(repo, 'rev-parse', 'HEAD')}", flush=True)
        else:
            print(f"staged {len(changed)} verified source trees", flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="sources.lock.json", type=Path)
    parser.add_argument("--source-root", type=Path, help="Use existing pinned owner/name or owner--name clones.")
    parser.add_argument("--repo", action="append", default=[], help="Only process this owner/name (repeatable).")
    parser.add_argument("--commit-each", action="store_true", help="Create one local commit per imported source.")
    opts = parser.parse_args(argv)
    repo = Path(os.fsdecode(git(Path.cwd(), "rev-parse", "--show-toplevel").stdout.rstrip(b"\n")))
    gitdir = Path(os.fsdecode(git(repo, "rev-parse", "--absolute-git-dir").stdout.rstrip(b"\n")))
    rows = sources(repo / opts.manifest)
    missing = set(opts.repo) - {row["repo"] for row in rows}
    if missing:
        raise ImportFailure("Unknown repository: " + ", ".join(sorted(missing)))
    selected = [row for row in rows if not opts.repo or row["repo"] in opts.repo]
    groups = ([entry] for entry in selected) if opts.commit_each else [selected]
    for group in groups:
        process_group(repo, group, opts.source_root.resolve() if opts.source_root else None, opts.commit_each, gitdir)


if __name__ == "__main__":
    try:
        main()
    except (ImportFailure, OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
