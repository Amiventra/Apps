#!/usr/bin/env python3
"""Publish one pinned source at a time from the disposable Apps GitHub Actions job."""
import json
import os
from pathlib import Path
import subprocess
import sys

from verify_upstreams import verify_upstreams
from build_snapshots import ImportFailure, module_map
from check import check_sources


class PublishError(Exception):
    pass


def run(repo, args, label):
    result = subprocess.run(args, cwd=repo, capture_output=True)
    if result.returncode:
        # GitHub rejection output may include a credential or its location.
        raise PublishError(f"{label} failed (exit {result.returncode})")
    return result.stdout


def git(repo, *args):
    return run(repo, ["git", "-c", "core.hooksPath=/dev/null", *args], f"git {args[0]}")


def oid(repo, rev="HEAD"):
    return git(repo, "rev-parse", "--verify", rev).decode().strip()


def remote_head(repo):
    text = git(repo, "ls-remote", "--exit-code", "origin", "refs/heads/main").decode().strip()
    fields = text.split()
    if len(fields) != 2 or fields[1] != "refs/heads/main":
        raise PublishError("Could not establish the remote main head")
    return fields[0]


def remote_is(repo, sha):
    if remote_head(repo) != sha:
        raise PublishError("Remote main changed. Restart from a fresh checkout of main.")


def reject_reason(output):
    text = output.lower()
    if b"gh013" in text and b"push cannot contain secrets" in text:
        return "GitHub push protection declined the source snapshot. The original commit remains pinned upstream."
    if b"gh008" in text and b"unknown git lfs object" in text:
        return "GitHub declined the source snapshot because referenced Git LFS objects were unavailable. The original commit remains pinned upstream."
    return None


def push(repo, before, after):
    remote_is(repo, before)
    result = subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", "push", "--quiet", "origin", after + ":refs/heads/main"],
        cwd=repo, capture_output=True,
    )
    remote = remote_head(repo)
    if remote == after:
        return None
    if remote != before:
        raise PublishError("Remote main changed during publication. Restart from a fresh checkout.")
    reason = reject_reason(result.stdout + result.stderr) if result.returncode else None
    if not reason:
        raise PublishError(f"Push to main was not confirmed (exit {result.returncode}). Inspect the repository rules or connection.")
    return reason


def tree_entry(repo, revision, path):
    record = git(repo, "ls-tree", "-z", revision, "--", path)
    fields, separator, name = record.partition(b"\t")
    parts = fields.decode().split()
    if not separator or name != path.encode() + b"\0" or len(parts) != 3:
        raise PublishError(f"Missing expected tree entry: {path}")
    return parts[0], parts[2]


def verify_checkout(repo):
    expected = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
                "GITHUB_REF": "refs/heads/main", "GITHUB_REPOSITORY": "Amiventra/Apps"}
    if any(os.environ.get(key, "").casefold() != value.casefold() for key, value in expected.items()):
        raise PublishError("Publish only from the GitHub-hosted workflow on Amiventra/Apps main")
    if not os.environ.get("GITHUB_WORKSPACE") or Path(os.environ["GITHUB_WORKSPACE"]).resolve() != repo:
        raise PublishError("The publisher must run at the root of its GitHub workspace")
    origin = git(repo, "remote", "get-url", "--push", "origin").decode().strip().removesuffix(".git").lower()
    if origin != "https://github.com/amiventra/apps":
        raise PublishError("Expected the action checkout's HTTPS origin for Amiventra/Apps")
    if git(repo, "symbolic-ref", "--short", "HEAD").strip() != b"main":
        raise PublishError("Expected a local checkout of main")
    if git(repo, "status", "--porcelain", "-z", "--untracked-files=normal"):
        raise PublishError("The publishing checkout must be clean")
    remote_is(repo, oid(repo))


def preserve_gitlink(repo, lock, row, before, rejected, reason):
    # Restore only paths in the rejected source's unpublished, direct-child commit.
    remote_is(repo, before)
    if oid(repo) != rejected or oid(repo, rejected + "^") != before:
        raise PublishError("Unexpected local history; leaving the checkout untouched")
    prefix = row["path"]
    changed = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z", before, rejected).split(b"\0")
    if any(p and p != b".gitmodules" and p != prefix.encode() and
           not p.startswith(prefix.encode() + b"/") for p in changed):
        raise PublishError("The rejected commit includes unrelated files")
    if tree_entry(repo, before, prefix) != ("160000", row["commit"]):
        raise PublishError("The fallback parent does not contain the original gitlink")
    if tree_entry(repo, rejected, prefix) != ("040000", row["tree"]):
        raise PublishError("The rejected tree does not match the source lock")
    cfg = repo / ".gitmodules"
    if cfg.is_symlink() or cfg.read_bytes() != git(repo, "show", rejected + ":.gitmodules"):
        raise PublishError("Working .gitmodules changed after staging")
    # The original files were never checked out. This resets the two index paths
    # without materializing upstream files or disturbing previously imported work.
    git(repo, "reset", "--quiet", before, "--", ".gitmodules", prefix)
    git(repo, "update-ref", "refs/heads/main", before, rejected)
    cfg.write_bytes(git(repo, "show", before + ":.gitmodules"))
    if oid(repo, "HEAD^{tree}") != git(repo, "write-tree").decode().strip():
        raise PublishError("Restored index differs from the published parent")
    # The retained upstream checkout owns its own nested module configuration.
    for old_path, section in module_map(repo, cfg).items():
        if old_path.startswith(prefix + "/"):
            git(repo, "config", "--file", str(cfg), "--remove-section", section)
    row["mode"] = "submodule"
    row["inclusionNote"] = reason
    (repo / "sources.lock.json").write_text(json.dumps(lock, indent=2, ensure_ascii=False) + "\n")
    run(repo, [sys.executable, "tools/render_sources.py"], "source catalog generation")
    git(repo, "add", "--", "sources.lock.json", "SOURCES.md", ".gitmodules")
    git(repo, "commit", "--quiet", "--no-gpg-sign", "-m", f"Keep {row['repo']} pinned as an upstream submodule")
    fallback = oid(repo)
    validate_candidate(repo)
    if push(repo, before, fallback):
        raise PublishError("GitHub also declined the manifest-only update. Stopping.")
    print(f"pinned {row['repo']} as a submodule: {reason}", flush=True)


def validate_candidate(repo):
    try:
        check_sources(False, root=repo)
    except (AssertionError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        raise PublishError(f"Candidate failed source validation before push: {exc}") from exc


def publish(repo, source_root=None):
    verify_upstreams(repo, source_root)
    lock = json.loads((repo / "sources.lock.json").read_text())
    for row in lock["sources"]:
        name, path = row["repo"], row["path"]
        if path != "upstreams/" + name:
            raise PublishError("Unexpected source path in lock")
        mode, current = tree_entry(repo, "HEAD", path)
        if row["mode"] == "submodule":
            if (mode, current) != ("160000", row["commit"]):
                raise PublishError(f"Submodule pin differs for {name}")
            continue
        if row["mode"] != "snapshot":
            raise PublishError(f"Unknown source mode for {name}")
        if (mode, current) == ("040000", row["tree"]):
            print(f"already published {name}", flush=True)
            continue
        if (mode, current) != ("160000", row["commit"]):
            raise PublishError(f"Existing source tree or pin differs for {name}")
        before = oid(repo)
        remote_is(repo, before)
        print(f"preparing {name}", flush=True)
        run(repo, [sys.executable, "tools/build_snapshots.py", "--repo", name, "--commit-each"], "pinned source import")
        candidate = oid(repo)
        if oid(repo, candidate + "^") != before or tree_entry(repo, candidate, path) != ("040000", row["tree"]):
            raise PublishError(f"Unexpected importer result for {name}")
        validate_candidate(repo)
        reason = push(repo, before, candidate)
        if reason:
            preserve_gitlink(repo, lock, row, before, candidate, reason)
        else:
            print(f"published {name} at {candidate}", flush=True)
    validate_candidate(repo)
    remote_is(repo, oid(repo))


if __name__ == "__main__":
    try:
        root = Path.cwd().resolve()
        verify_checkout(root)
        publish(root)
    except (PublishError, OSError, ValueError, KeyError, ImportFailure) as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
