"""Release ZIP and safe standalone install regression coverage."""
import contextlib
import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from package_skill import package, digest
from install_skill import install, NAME, LEGACY_NAME
from check import check_skill


class DistributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        with contextlib.redirect_stdout(io.StringIO()):
            cls.manifest = package(cls.root / "release")
        cls.archive = cls.root / "release" / cls.manifest["archives"]["skill"]["name"]
        cls.sha = cls.manifest["archives"]["skill"]["sha256"]

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.temp2 = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp2.cleanup)
        self.root2 = Path(self.temp2.name)
        self.dest = self.root2 / "skills"

    def test_reproducible_isolated_packages(self):
        with contextlib.redirect_stdout(io.StringIO()):
            second = package(self.root2 / "other")
        self.assertEqual(self.manifest, second)
        for kind, entry in self.manifest["archives"].items():
            file = self.root / "release" / entry["name"]
            self.assertEqual(digest(file), entry["sha256"])
            with zipfile.ZipFile(file) as z:
                names = z.namelist()
                self.assertFalse(any("upstreams/" in n or "__pycache__" in n for n in names))
                self.assertIn(NAME + "/SKILL.md" if kind == "skill" else ".codex-plugin/plugin.json", names)

    def test_fresh_install_and_idempotent_reinstall(self):
        first = install(self.archive, self.sha, self.dest)
        self.assertEqual(first["status"], "installed")
        check_skill(self.dest / NAME)
        self.assertEqual(install(self.archive, self.sha, self.dest)["status"], "already-current")

    def test_upgrade_retains_previous_bytes(self):
        old = self.dest / NAME
        old.mkdir(parents=True)
        (old / "custom.txt").write_text("my local edits")
        with self.assertRaisesRegex(ValueError, "--replace"):
            install(self.archive, self.sha, self.dest)
        result = install(self.archive, self.sha, self.dest, replace=True)
        self.assertEqual((Path(result["backup"]) / "custom.txt").read_text(), "my local edits")
        self.assertFalse((old / "custom.txt").exists())
        check_skill(old)

    def test_legacy_rename_preserves_old_skill_and_removes_duplicate(self):
        old = self.dest / LEGACY_NAME
        old.mkdir(parents=True)
        (old / "SKILL.md").write_text("---\nname: apps-mobile-development\n---\n")
        with self.assertRaisesRegex(ValueError, "--replace"):
            install(self.archive, self.sha, self.dest)
        result = install(self.archive, self.sha, self.dest, replace=True)
        self.assertFalse(old.exists())
        self.assertIn("name: apps-mobile-development", (Path(result["legacy_backup"]) / "SKILL.md").read_text())
        check_skill(self.dest / NAME)
        self.assertEqual({p.name for p in self.dest.iterdir()}, {NAME})
        self.assertEqual(install(self.archive, self.sha, self.dest)["status"], "already-current")

    def test_legacy_and_current_rollback_on_failure(self):
        self.dest.mkdir()
        for name in (NAME, LEGACY_NAME):
            installed = self.dest / name
            installed.mkdir()
            (installed / "local").write_text(name)
        rename = Path.rename
        def fail_new(source, target):
            if source.parent.name.startswith(".apps-install-"):
                raise OSError("synthetic install failure")
            return rename(source, target)
        with patch.object(Path, "rename", fail_new):
            with self.assertRaisesRegex(OSError, "synthetic"):
                install(self.archive, self.sha, self.dest, replace=True)
        for name in (NAME, LEGACY_NAME):
            self.assertEqual((self.dest / name / "local").read_text(), name)

    def test_current_skill_cleans_legacy_duplicate_with_backup(self):
        install(self.archive, self.sha, self.dest)
        old = self.dest / LEGACY_NAME
        old.mkdir()
        (old / "local").write_text("legacy")
        with self.assertRaisesRegex(ValueError, "--replace"):
            install(self.archive, self.sha, self.dest)
        result = install(self.archive, self.sha, self.dest, replace=True)
        self.assertEqual(result["status"], "already-current")
        self.assertEqual((Path(result["legacy_backup"]) / "local").read_text(), "legacy")
        self.assertFalse(old.exists())
        check_skill(self.dest / NAME)

    def test_hash_mismatch_does_not_change_install(self):
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            install(self.archive, "0" * 64, self.dest, replace=True)
        self.assertFalse((self.dest / NAME).exists())

    def test_path_traversal_and_case_duplicate_rejected(self):
        for names in [(NAME + "/../outside",), (NAME + "/A", NAME + "/a")]:
            bad = self.root2 / "bad.zip"
            with zipfile.ZipFile(bad, "w") as z:
                for name in names:
                    z.writestr(name, "bad")
            with self.assertRaisesRegex(ValueError, "Unsafe or duplicate"):
                install(bad, digest(bad), self.dest, replace=True)
        self.assertFalse((self.dest / NAME).exists())
        self.assertFalse((self.root2 / "outside").exists())

    def test_existing_symlink_refused(self):
        self.dest.mkdir()
        outside = self.root2 / "outside"
        outside.mkdir()
        (self.dest / NAME).symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "real skill directory"):
            install(self.archive, self.sha, self.dest, replace=True)
        self.assertTrue((self.dest / NAME).is_symlink())

    def test_failed_new_rename_restores_backup(self):
        old = self.dest / NAME
        old.mkdir(parents=True)
        (old / "keep").write_text("original")
        rename = Path.rename
        def fail_new(source, target):
            if source.parent.name.startswith(".apps-install-"):
                raise OSError("synthetic rename failure")
            return rename(source, target)
        with patch.object(Path, "rename", fail_new):
            with self.assertRaisesRegex(OSError, "synthetic"):
                install(self.archive, self.sha, self.dest, replace=True)
        self.assertEqual((old / "keep").read_text(), "original")


if __name__ == "__main__":
    unittest.main()
