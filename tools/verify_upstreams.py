#!/usr/bin/env python3
"""Resolve locked upstream revisions to their actual Git trees before publishing."""
import argparse
import json
from pathlib import Path
import tempfile

from build_snapshots import ImportFailure, github_name, open_source, sources


def verify_upstreams(repo, source_root=None):
    """Verify canonical commit/tree pairs, including already imported snapshots."""
    rows = sources(repo / "sources.lock.json")
    for row in rows:
        if "tree" not in row:
            raise ImportFailure(f"Missing locked tree for {row['repo']}")
        with tempfile.TemporaryDirectory(prefix="apps-provenance-") as tmp:
            upstream, tree = open_source(repo, row, Path(tmp), source_root, metadata_only=True)
            if tree != row["tree"]:
                raise ImportFailure(f"Upstream commit/tree mismatch: {row['repo']}")
        for child in row.get("nestedSubmodules", []):
            with tempfile.TemporaryDirectory(prefix="apps-nested-pin-") as tmp:
                open_source(repo, child, Path(tmp), source_root, metadata_only=True)
    print(f"Canonical upstream commit/tree pairs verified: {len(rows)}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    try:
        verify_upstreams(args.root.resolve())
    except (ImportFailure, OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Upstream provenance failed: {exc}\n")
