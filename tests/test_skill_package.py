"""Verify the actual distributable skill and a basic installed consumer."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from check import SKILL, REQUIRED_GUIDES, check_skill


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.installed = self.root / "skills" / SKILL.name
        archive = self.root / "skill.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as out:
            for f in SKILL.rglob("*"):
                if f.is_file() and "__pycache__" not in f.parts:
                    out.write(f, f.relative_to(SKILL.parent))
        with zipfile.ZipFile(archive) as incoming:
            self.assertIsNone(incoming.testzip())
            incoming.extractall(self.installed.parent)

    def test_installed_package_routes_and_read_only_consumer(self):
        check_skill(self.installed)
        self.assertEqual(len(REQUIRED_GUIDES), 6)
        project = self.root / "project"
        project.mkdir()
        (project / "pubspec.yaml").write_text("dependencies:\n  flutter:\n    sdk: flutter\n")
        (project / "supabase").mkdir()
        (project / "supabase/config.toml").write_text("project_id = 'synthetic'\n")
        before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
        run = subprocess.run([sys.executable, str(self.installed / "scripts/inspect_mobile.py"), str(project)],
                             text=True, capture_output=True, check=True)
        signals = json.loads(run.stdout)["signals"]
        self.assertIn("flutter", signals["platforms"])
        self.assertIn("supabase", signals["backends"])
        self.assertEqual(before, {p: p.read_bytes() for p in project.rglob("*") if p.is_file()})

    def test_release_guide_has_conditional_deletion_gate(self):
        guide = (self.installed / "references/release.md").read_text()
        for marker in ("Account deletion acceptance gate", "signed test build", "Backend completion",
                       "Sessions and identity providers", "Offline and retry behavior",
                       "Google Play external route", "Deferred or rejected request"):
            self.assertIn(marker, guide)
        self.assertIn("account deletion acceptance gate", (self.installed / "SKILL.md").read_text())

    def test_delete_guide_and_route_is_rejected(self):
        for name in sorted(REQUIRED_GUIDES):
            guide = self.installed / "references" / name
            original = guide.read_bytes()
            router = self.installed / "SKILL.md"
            body = router.read_text()
            guide.unlink()
            router.write_text("\n".join(line for line in body.splitlines() if "references/" + name not in line))
            with self.assertRaisesRegex(AssertionError, "Missing required guide"):
                check_skill(self.installed)
            guide.write_bytes(original)
            router.write_text(body)


if __name__ == "__main__":
    unittest.main()
