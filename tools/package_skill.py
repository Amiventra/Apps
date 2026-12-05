#!/usr/bin/env python3
"""Build deterministic, versioned Apps packages from committed Git objects."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import zipfile

from check import ROOT, PLUGIN, SKILL, check_plugin


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def tracked_files():
    files = {}
    for line in git("ls-tree", "-rz", "HEAD", "--", "plugins/apps").split(b"\0"):
        if not line:
            continue
        fields, name = line.split(b"\t", 1)
        mode, kind, oid = fields.decode().split()
        path = PurePosixPath(name.decode("utf-8")).relative_to("plugins/apps")
        if kind != "blob" or mode not in {"100644", "100755"}:
            raise ValueError(f"Non-regular package member: {path}")
        files[path.as_posix()] = (int(mode, 8), git("cat-file", "blob", oid))
    return files


def write_zip(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for name, (mode, data) in sorted(files.items()):
            member = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            member.create_system = 3
            member.external_attr = mode << 16
            archive.writestr(member, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def package(out):
    if not __debug__:
        raise ValueError("Run with normal Python checks enabled")
    # Validate the actual checkout, but package only committed bytes (never caches or untracked files).
    if git("status", "--porcelain", "--untracked-files=normal", "--", "plugins/apps", ".agents/plugins"):
        raise ValueError("Commit or remove packaging changes before building a release")
    check_plugin()
    files = tracked_files()
    version = json.loads(files[".codex-plugin/plugin.json"][1])["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected a stable semantic version")
    prefix = "skills/apps-mobile-development/"
    standalone = {name.removeprefix("skills/"): content for name, content in files.items()
                  if name.startswith(prefix)}
    if not standalone:
        raise ValueError("Missing committed skill")
    out.mkdir(parents=True, exist_ok=True)
    archives = {}
    for kind, name, contents in (
        ("skill", f"apps-mobile-development-{version}.zip", standalone),
        ("plugin", f"apps-codex-plugin-{version}.zip", files),
    ):
        path = out / name
        write_zip(path, contents)
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None:
                raise ValueError(f"Invalid package: {name}")
        archives[kind] = {"name": name, "sha256": digest(path), "bytes": path.stat().st_size,
                          "files": len(contents)}
    manifest = {
        "schema": 1, "version": version, "source_commit": git("rev-parse", "HEAD").decode().strip(),
        "archives": archives,
    }
    (out / "release-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    package(args.out.resolve())
