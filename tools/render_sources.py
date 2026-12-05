#!/usr/bin/env python3
"""Render the human-readable source catalog from sources.lock.json."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def render(root=ROOT):
    rows = json.loads((root / "sources.lock.json").read_text())["sources"]
    catalog = [
        "# Upstream sources", "",
        "Each link identifies the original repository at its locked commit. The source directories "
        "contain tracked Git trees or pinned submodules. Original licenses and notices apply. The license column summarizes principal project licenses and selected material exceptions; it is not a complete component-license inventory.", "",
        "| Source at recorded commit | Purpose | Local copy | License at pin |",
        "|---|---|---|---|",
    ]
    for row in rows:
        slug = row["repo"]
        link = f'https://github.com/{slug}/tree/{row["commit"]}'
        note = row.get("inclusionNote", "")
        local = f'[{row["mode"]}]({row["path"]})'
        if note:
            local += ". " + note
        catalog.append(f'| [{slug}]({link}) | {row["description"]} | {local} | {row["license"]} |')
    nested = sum(len(row.get("nestedSubmodules", [])) for row in rows if row["mode"] == "snapshot")
    count = sum(row["mode"] == "snapshot" for row in rows)
    catalog += ["", f'{len(rows)} distinct top-level repositories: {count} tracked snapshots and '
                f'{len(rows) - count} top-level pinned submodules. '
                f'The tracked snapshots also declare {nested} nested Git dependencies.', ""]
    return "\n".join(catalog)


def check_catalog(root=ROOT):
    if (root / "SOURCES.md").read_text() != render(root):
        raise ValueError("SOURCES.md differs from sources.lock.json; run python3 tools/render_sources.py")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--check", action="store_true", help="Compare without modifying the catalog")
    opts = args.parse_args()
    if opts.check:
        try:
            check_catalog()
        except ValueError as exc:
            args.exit(1, str(exc) + "\n")
    else:
        (ROOT / "SOURCES.md").write_text(render())


if __name__ == "__main__":
    main()
