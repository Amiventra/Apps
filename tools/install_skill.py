#!/usr/bin/env python3
"""Verify and install an Apps standalone ZIP, retaining previous installations."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tempfile
from uuid import uuid4
import zipfile

from check import check_skill

NAME = "apps"
LEGACY_NAME = "apps-mobile-development"
MAX_FILES = 128
MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 8 * 1024 * 1024


def verify_archive(path, expected):
    if not re.fullmatch(r"[a-fA-F0-9]{64}", expected):
        raise ValueError("Expected SHA-256 must contain 64 hexadecimal characters")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != expected.lower():
        raise ValueError("Archive SHA-256 mismatch; nothing installed")
    return digest


def extract(path, stage):
    seen = set()
    total = 0
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        if not members or len(members) > MAX_FILES:
            raise ValueError("Invalid archive member count")
        for member in members:
            name = member.orig_filename
            parts = PurePosixPath(name).parts
            mode = member.external_attr >> 16
            if (not name or "\\" in name or "\x00" in name or name.startswith("/")
                    or len(parts) < 2 or parts[0] != NAME or name != "/".join(parts)
                    or any(p in {"", ".", ".."} or ":" in p for p in parts)
                    or member.is_dir() or stat.S_IFMT(mode) not in {0, stat.S_IFREG}
                    or name.casefold() in seen):
                raise ValueError(f"Unsafe or duplicate ZIP member: {name!r}")
            seen.add(name.casefold())
            total += member.file_size
            if member.file_size > MAX_FILE or total > MAX_TOTAL:
                raise ValueError("ZIP exceeds allowed package size")
            target = stage.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, target.open("xb") as dest:
                shutil.copyfileobj(source, dest)
            target.chmod(0o755 if mode & 0o111 else 0o644)
    check_skill(stage / NAME)
    return stage / NAME


def contents(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"Expected a real skill directory: {path}")
    result = {}
    for entry in path.rglob("*"):
        if entry.is_symlink() or not (entry.is_file() or entry.is_dir()):
            raise ValueError(f"Refusing to inspect a special file: {entry}")
        if entry.is_file():
            result[entry.relative_to(path).as_posix()] = (
                hashlib.sha256(entry.read_bytes()).hexdigest(), entry.stat().st_mode & 0o111
            )
    return result


def install(path, expected, dest, replace=False):
    if not __debug__:
        raise ValueError("Run with normal Python checks enabled")
    # Read and validate the same private copy to avoid a changed input between hash and extraction.
    path = path.resolve()
    dest = dest.expanduser().resolve()
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / NAME
    legacy = dest / LEGACY_NAME
    lock = dest.parent / ".apps-skill-install.lock"
    try:
        lock.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise ValueError(f"Install lock exists: {lock}; check for an active installer") from exc
    try:
        with tempfile.TemporaryDirectory(prefix=".apps-install-", dir=dest.parent) as temp:
            stage = Path(temp)
            local = stage / "input.zip"
            if path.stat().st_size > MAX_TOTAL:
                raise ValueError("Archive too large")
            shutil.copyfile(path, local)
            sha = verify_archive(local, expected)
            new = extract(local, stage)
            # Inspect both paths before moving either. The legacy name is the
            # exact directory used by Apps <= 1.1.0.
            exists = lambda p: p.exists() or p.is_symlink()
            current = contents(target) if exists(target) else None
            previous = contents(legacy) if exists(legacy) else None
            same = current is not None and current == contents(new)
            if same and previous is None:
                return {"status": "already-current", "path": str(target), "sha256": sha}
            if (current is not None or previous is not None) and not replace:
                raise ValueError("Existing Apps skill found. Re-run with --replace to retain it as a backup")
            moves = {}
            backup_root = dest.parent / "apps-skill-backups"
            if current is not None or previous is not None:
                if backup_root.is_symlink():
                    raise ValueError("Backup directory is a symlink")
                backup_root.mkdir(mode=0o700, exist_ok=True)
            try:
                for installed in (legacy, target):
                    if not exists(installed) or (installed == target and same):
                        continue
                    saved = backup_root / (installed.name + "-" + uuid4().hex)
                    installed.rename(saved)
                    moves[installed] = saved
                if not same:
                    new.rename(target)
            except BaseException:
                for installed, saved in reversed(list(moves.items())):
                    if not exists(installed):
                        saved.rename(installed)
                raise
            backup = moves.get(target)
            legacy_backup = moves.get(legacy)
            return {"status": "installed" if not same else "already-current",
                    "path": str(target), "sha256": sha,
                    "backup": str(backup) if backup else None,
                    "legacy_backup": str(legacy_backup) if legacy_backup else None}
    finally:
        lock.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--sha256", required=True, help="Expected hash from the verified release manifest")
    parser.add_argument("--dest", type=Path, default=Path(os.environ.get("CODEX_HOME", "~/.codex")).expanduser() / "skills")
    parser.add_argument("--replace", action="store_true", help="Back up and replace an existing different skill")
    args = parser.parse_args()
    try:
        print(json.dumps(install(args.archive, args.sha256, args.dest, args.replace), indent=2))
    except (OSError, ValueError, AssertionError, zipfile.BadZipFile, RuntimeError) as exc:
        parser.exit(1, f"Installation failed: {exc}\n")
