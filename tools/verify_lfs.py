#!/usr/bin/env python3
"""Read back the reviewed Rive assets from Apps, and verify their payloads."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from mirror_lfs import REVIEWED


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *map(str, args)], text=True).strip()


def pointers(root, rows):
    expected = {}
    for repository, (pin, count, size) in REVIEWED.items():
        row = rows[repository]
        if row["mode"] != "snapshot":
            continue
        if row["commit"] != pin:
            raise ValueError(f"Review new LFS inventory for {repository}")
        prefix = row["path"] + "/"
        # Pending imports are allowed by pre-import CI but not by the strict final check.
        if not git(root, "ls-tree", "HEAD", "--", row["path"]).startswith("040000 "):
            print(f"LFS read-back deferred until snapshot publication: {repository}")
            continue
        found = {}
        for entry in git(root, "lfs", "ls-files", "--long", "HEAD").splitlines():
            oid, _, path = entry.split(" ", 2)
            if not path.startswith(prefix):
                continue
            pointer = git(root, "show", "HEAD:" + path)
            match = re.fullmatch(r"version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize (\d+)", pointer)
            if not match or match[1] != oid:
                raise ValueError(f"Invalid LFS pointer: {path}")
            found[oid] = int(match[2])
        if (len(found), sum(found.values())) != (count, size):
            raise ValueError(f"Unexpected LFS inventory for {repository}")
        expected.update(found)
    return expected


def verify(root):
    rows = {r["repo"]: r for r in json.loads(git(root, "show", "HEAD:sources.lock.json"))["sources"]}
    expected = pointers(root, rows)
    if not expected:
        print("No published reviewed LFS payloads to verify")
        return
    includes = ",".join(rows[r]["path"] + "/**" for r in REVIEWED if rows[r]["mode"] == "snapshot")
    # A fresh cache proves availability at the destination instead of accepting a local cache hit.
    with tempfile.TemporaryDirectory(prefix="apps-lfs-readback-") as temp:
        storage = Path(temp)
        git(root, "-c", f"lfs.storage={storage}", "-c",
            "lfs.url=https://github.com/Amiventra/Apps.git/info/lfs",
            "lfs", "fetch", "--include=" + includes, "--exclude=", "origin", "HEAD")
        for oid, size in expected.items():
            payload = storage / "objects" / oid[:2] / oid[2:4] / oid
            if payload.stat().st_size != size or hashlib.sha256(payload.read_bytes()).hexdigest() != oid:
                raise ValueError(f"LFS payload mismatch: {oid}")
    print(f"Read-back verified {len(expected)} LFS payloads, {sum(expected.values())} bytes")


if __name__ == "__main__":
    verify(Path(__file__).resolve().parents[1])
