"""Regression for the index-lock handoff race."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build_snapshots import ImportFailure, replace_index


class IndexLockTests(unittest.TestCase):
    def test_next_writer_lock_survives(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "index"
            shadow = Path(tmp) / "shadow"
            lock = Path(tmp) / "index.lock"
            index.write_bytes(b"old")
            shadow.write_bytes(b"new")
            rename = os.replace

            def interleave(src, dest):
                rename(src, dest)
                with lock.open("xb") as writer:
                    writer.write(b"other writer")

            with patch("build_snapshots.os.replace", side_effect=interleave):
                replace_index(index, shadow, b"old")
            self.assertEqual(index.read_bytes(), b"new")
            self.assertEqual(lock.read_bytes(), b"other writer")

    def test_failed_update_only_cleans_owned_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "index"
            shadow = Path(tmp) / "shadow"
            lock = Path(tmp) / "index.lock"
            index.write_bytes(b"changed")
            shadow.write_bytes(b"new")
            with self.assertRaises(ImportFailure):
                replace_index(index, shadow, b"old")
            self.assertFalse(lock.exists())
            self.assertEqual(index.read_bytes(), b"changed")
            lock.write_bytes(b"other writer")
            with self.assertRaisesRegex(ImportFailure, "locked"):
                replace_index(index, shadow, b"changed")
            self.assertEqual(lock.read_bytes(), b"other writer")


if __name__ == "__main__":
    unittest.main()
