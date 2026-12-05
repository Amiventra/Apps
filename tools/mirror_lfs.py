#!/usr/bin/env python3
"""Verify pinned Rive LFS objects and optionally upload them to Amiventra/Apps."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

# Repository, reviewed commit, number of distinct objects, total uncompressed bytes.
REVIEWED = {
    "rive-app/rive-flutter": ("8fd5845bcd10593792e7cc2b814f490bf2f166c9", 10, 2929725),
    "rive-app/rive-android": ("aa2ba2051899ceb03ec25b7d27341913fe7eab28", 6, 2437527),
}


def git(directory, *args):
    return subprocess.check_output(["git", "-C", str(directory), *map(str, args)], text=True).strip()


def download(repository, row, work, storage):
    commit, expected_count, expected_bytes = REVIEWED[repository]
    if row["commit"] != commit:
        raise ValueError(f"{repository} pin changed. Review its LFS inventory before mirroring.")
    work.mkdir()
    git(work, "init", "-q")
    git(work, "remote", "add", "origin", f"https://github.com/{repository}.git")
    git(work, "fetch", "--quiet", "--no-tags", "--depth=1", "origin", commit)
    if git(work, "rev-parse", "FETCH_HEAD") != commit:
        raise ValueError(f"{repository} returned a different commit")
    sizes = {}
    for entry in git(work, "lfs", "ls-files", "--long", commit).splitlines():
        oid, _, path = entry.split(" ", 2)
        pointer = git(work, "show", f"{commit}:{path}")
        match = re.fullmatch(
            r"version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize (\d+)",
            pointer,
        )
        if not match or match[1] != oid:
            raise ValueError(f"Invalid Git LFS pointer in {repository} at {path}")
        sizes[oid] = int(match[2])
    if (len(sizes), sum(sizes.values())) != (expected_count, expected_bytes):
        raise ValueError(f"Unexpected LFS count or byte total in {repository}")

    git(work, "-c", f"lfs.storage={storage}", "lfs", "fetch", "--include=", "--exclude=", "origin", commit)
    for oid, size in sizes.items():
        payload = storage / "objects" / oid[:2] / oid[2:4] / oid
        if payload.stat().st_size != size or hashlib.sha256(payload.read_bytes()).hexdigest() != oid:
            raise ValueError(f"Size or SHA-256 mismatch for {repository} object {oid}")
    print(f"Verified {repository} at {commit}: {len(sizes)} objects, {expected_bytes} bytes.", flush=True)
    return set(sizes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Apps checkout containing sources.lock.json")
    parser.add_argument("--verify-only", action="store_true", help="Download and hash-check without uploading")
    args = parser.parse_args()
    root = args.root.resolve()
    rows = {r["repo"]: r for r in json.loads((root / "sources.lock.json").read_text())["sources"]}
    if not args.verify_only:
        destination = git(root, "remote", "get-url", "--push", "origin")
        if not re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)Amiventra/Apps(?:\.git)?/?", destination, re.I):
            raise ValueError("Expected the GitHub Amiventra/Apps origin")
    with tempfile.TemporaryDirectory(prefix="apps-rive-lfs-") as temporary:
        cache = Path(temporary)
        storage = cache / "lfs"
        verified = set()
        for repository in REVIEWED:
            row = rows[repository]
            if row["mode"] == "snapshot":
                verified.update(download(repository, row, cache / repository.split("/")[1], storage))
            elif row["mode"] != "submodule":
                raise ValueError(f"Unknown integration mode for {repository}")
        if verified and not args.verify_only:
            git(root, "-c", f"lfs.storage={storage}", "-c", "lfs.url=https://github.com/Amiventra/Apps.git/info/lfs",
                "-c", "lfs.pushurl=https://github.com/Amiventra/Apps.git/info/lfs",
                "lfs", "push", "--object-id", "origin", *sorted(verified))
            print(f"Uploaded or confirmed {len(verified)} objects at the Apps LFS origin.")


if __name__ == "__main__":
    main()
