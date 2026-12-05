"""Prove catalog drift is detected without changing any file."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from render_sources import ROOT, check_catalog, render


class CatalogTests(unittest.TestCase):
    def test_live_catalog_matches_lock(self):
        check_catalog(ROOT)

    def test_stale_catalog_is_rejected_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lock = {"sources": [{"repo": "test/example", "commit": "a" * 40,
                                 "path": "upstreams/test/example", "mode": "snapshot",
                                 "description": "Fixture", "license": "MIT"}]}
            (root / "sources.lock.json").write_text(json.dumps(lock))
            catalog = root / "SOURCES.md"
            catalog.write_text(render(root))
            check_catalog(root)
            catalog.write_text("# deliberately stale\n")
            with self.assertRaisesRegex(ValueError, "differs"):
                check_catalog(root)
            self.assertEqual(catalog.read_text(), "# deliberately stale\n")


if __name__ == "__main__":
    unittest.main()
