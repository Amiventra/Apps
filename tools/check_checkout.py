#!/usr/bin/env python3
"""Check materialized source paths and initialized submodule identities."""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess


class CheckoutError(Exception):
    pass


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def records(root, prefix=None):
    args = ["ls-tree", "-rz", "HEAD"]
    if prefix:
        args += ["--", prefix]
    for entry in git(root, *args).split(b"\0"):
        if entry:
            fields, name = entry.split(b"\t", 1)
            mode, kind, oid = fields.decode("ascii").split()
            yield mode, kind, oid, os.fsdecode(name)


def verify_files(root, prefix=None, expected_trees=None):
    expected_trees = expected_trees or {}
    # Sparse and assume-unchanged flags can mask missing or modified files.
    args = ["ls-files", "-vz"]
    if prefix:
        args += ["--", prefix]
    for entry in git(root, *args).split(b"\0"):
        if entry and (entry[:1] == b"S" or entry[:1].islower()):
            raise CheckoutError(f"Skipped or assume-unchanged source: {os.fsdecode(entry[2:])}")
    count = links = 0
    for mode, kind, oid, name in records(root, prefix):
        path = root / name
        try:
            info = path.lstat()
        except FileNotFoundError:
            raise CheckoutError(f"Missing source path: {path}") from None
        if kind == "commit":
            if not stat.S_ISDIR(info.st_mode) or path.resolve() != path:
                raise CheckoutError(f"Submodule is not a real directory: {path}")
            try:
                actual_root = Path(os.fsdecode(git(path, "rev-parse", "--show-toplevel").rstrip(b"\n"))).resolve()
                actual_head = git(path, "rev-parse", "HEAD").decode().strip()
            except subprocess.CalledProcessError:
                raise CheckoutError(f"Uninitialized submodule: {path}") from None
            if actual_root != path or actual_head != oid:
                raise CheckoutError(f"Wrong or uninitialized submodule: {path}; expected {oid}")
            if name in expected_trees and git(path, "rev-parse", "HEAD^{tree}").decode().strip() != expected_trees[name]:
                raise CheckoutError(f"Submodule tree differs from lock: {path}")
            child_count, child_links = verify_files(path)
            count += child_count
            links += 1 + child_links
        else:
            valid = stat.S_ISLNK(info.st_mode) if mode == "120000" else stat.S_ISREG(info.st_mode)
            if not valid or path.parent.resolve() != path.parent:
                raise CheckoutError(f"Unexpected source file type or symlinked parent: {path}")
            count += 1
    args = ["diff", "--quiet", "--no-ext-diff", "--ignore-submodules=none", "HEAD"]
    if prefix:
        args += ["--", prefix]
    if subprocess.run(["git", "-C", str(root), *args]).returncode:
        raise CheckoutError(f"Tracked worktree differs from HEAD: {root}; inspect git status")
    return count, links


def check_checkout(root):
    root = root.resolve()
    rows = json.loads(git(root, "show", "HEAD:sources.lock.json"))["sources"]
    if not rows:
        raise CheckoutError("No sources in committed lock")
    # Check top-level materialization separately from Git metadata.
    for row in rows:
        if not (root / row["path"]).is_dir():
            raise CheckoutError(f"Missing upstream directory: {row['path']}")
    count, links = verify_files(root, "upstreams", {r["path"]: r["tree"] for r in rows})
    if not count:
        raise CheckoutError("No materialized source files")
    print(f"Worktree verified: {count} tracked files/symlinks and {links} initialized submodules")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    try:
        check_checkout(args.root)
    except (CheckoutError, OSError, subprocess.CalledProcessError, ValueError, KeyError) as exc:
        parser.exit(1, f"Checkout verification failed: {exc}\n")
