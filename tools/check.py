#!/usr/bin/env python3
"""Verify marketplace packaging, skill resources and exact Git identities offline."""
import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/apps"
SKILL = PLUGIN / "skills/apps"


def git(*args, root=ROOT):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


REQUIRED_GUIDES = frozenset({"mobile-ui.md", "platforms.md", "backend.md", "operations.md", "release.md", "upstreams.md"})


def check_plugin():
    market = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text())
    manifest = json.loads((PLUGIN / ".codex-plugin/plugin.json").read_text())
    entry, = market["plugins"]
    assert (ROOT / entry["source"]["path"]).resolve() == PLUGIN
    assert entry["name"] == manifest["name"] == "apps"
    assert (PLUGIN / manifest["skills"]).resolve() == SKILL.parent
    assert str(manifest["version"]).count(".") == 2
    assert {p.name for p in SKILL.parent.iterdir() if p.is_dir()} == {"apps"}, "Expected exactly one Apps skill"
    check_skill(SKILL)
    assert not any(f.is_symlink() for f in PLUGIN.rglob("*")), "Plugin contains external symlink"


def check_skill(skill):
    body = (skill / "SKILL.md").read_text()
    assert body.startswith("---\nname: apps\ndescription: ")
    assert "\n---\n" in body
    ui = (skill / "agents/openai.yaml").read_text()
    assert 'display_name: "Apps"' in ui, "Expected display name Apps"
    assert "$apps " in ui, "Expected $apps invocation"
    routes = set(re.findall(r"\]\((references/[^)]+)\)", body))
    for guide in REQUIRED_GUIDES:
        ref = "references/" + guide
        assert ref in routes and (skill / ref).is_file(), f"Missing required guide or route: {guide}"
    for ref in routes:
        assert (skill / ref).is_file(), ref
    for f in (skill / "references").glob("*.md"):
        assert f"references/{f.name}" in routes, f"Missing route to {f.name}"
    assert (skill / "scripts/inspect_mobile.py").is_file()
    assert (skill / "LICENSE").is_file() and "MIT License" in (skill / "LICENSE").read_text(), "Missing standalone reuse license"
    assert not any(f.is_symlink() for f in skill.rglob("*")), "Skill contains external symlink"


def check_sources(strict, root=ROOT):
    rows = json.loads(git("show", "HEAD:sources.lock.json", root=root))["sources"]
    assert rows and len({r["repo"].lower() for r in rows}) == len(rows)
    actual = {}
    gitlinks = {}
    for line in git("ls-tree", "-r", "-t", "HEAD", "--", "upstreams", root=root).splitlines():
        metadata, path = line.split("\t", 1)
        if metadata.startswith("160000 "):
            gitlinks[path] = metadata.split()[2]
        if len(path.split("/")) == 3:
            actual[path] = metadata.split()
    assert set(actual) == {r["path"] for r in rows}, "Upstream list differs from lock"
    modules = {}
    for r in rows:
        repo = r["repo"]
        path = r["path"]
        assert re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) and ".." not in repo
        assert path == "upstreams/" + repo
        assert all(re.fullmatch(r"[0-9a-f]{40}", r[k]) for k in ("commit", "tree"))
        assert r["mode"] in {"snapshot", "submodule"}
        mode, kind, oid = actual[path]
        if mode == "160000":
            assert (kind, oid) == ("commit", r["commit"]), f"Bad gitlink for {repo}"
            modules[path] = "https://github.com/" + repo + ".git"
            assert gitlinks.pop(path) == r["commit"]
            assert not strict or r["mode"] == "submodule", f"Snapshot still pending: {repo}"
        else:
            assert (mode, kind, oid) == ("040000", "tree", r["tree"]), f"Bad tree for {repo}"
            assert r["mode"] == "snapshot", f"Link-only source unexpectedly copied: {repo}"
            for child in r.get("nestedSubmodules", []):
                child_path = path + "/" + child["path"]
                assert gitlinks.pop(child_path) == child["commit"], f"Bad nested link in {repo}"
                modules[child_path] = "https://github.com/" + child["repo"] + ".git"
    assert not gitlinks, f"Uncatalogued submodules: {list(gitlinks)}"
    tracked = git("show", "HEAD:.gitmodules", root=root) if git("ls-tree", "HEAD", "--", ".gitmodules", root=root) else ""
    from configparser import RawConfigParser
    config = RawConfigParser()
    if tracked:
        config.read_string(tracked)
    configured = {config[s]["path"]: config[s]["url"] for s in config.sections()}
    assert configured == modules and len(configured) == len(config.sections()), "Incorrect submodule URL or path"
    pinned = sum(actual[r["path"]][0] == "160000" for r in rows)
    print(f"{len(rows)} local upstream representations checked (not remote provenance): {len(rows) - pinned} snapshots, {pinned} top-level submodules, {len(modules) - pinned} nested gitlinks")


def main():
    if not __debug__:
        raise SystemExit("Run validation with normal Python assertion checks enabled.")
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--require-snapshots", action="store_true")
    args.add_argument("--plugin-only", action="store_true")
    args.add_argument("--verify-upstream", action="store_true", help="Fetch canonical commit objects and compare their trees")
    args.add_argument("--check-worktree", action="store_true", help="Verify all source files and initialized submodules on disk")
    opts = args.parse_args()
    check_plugin()
    if not opts.plugin_only:
        check_sources(opts.require_snapshots)
        from render_sources import check_catalog
        check_catalog(ROOT)
        if opts.verify_upstream:
            assert git("show", "HEAD:sources.lock.json") == (ROOT / "sources.lock.json").read_text().strip(), "Commit lockfile edits before verifying provenance"
            from verify_upstreams import verify_upstreams
            verify_upstreams(ROOT)
        if opts.check_worktree:
            from check_checkout import check_checkout
            check_checkout(ROOT)
    print("Apps plugin structure and references verified")


if __name__ == "__main__":
    main()
