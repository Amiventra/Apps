#!/usr/bin/env python3
"""Render the human-readable source catalog from sources.lock.json."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    rows = json.loads((ROOT / "sources.lock.json").read_text())["sources"]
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
    (ROOT / "SOURCES.md").write_text("\n".join(catalog))


if __name__ == "__main__":
    main()
