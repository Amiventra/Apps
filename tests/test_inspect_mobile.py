"""Command-line tests for the bundled project inspector."""
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = (Path(__file__).resolve().parents[1] / "plugins/apps/skills/apps-mobile-development/scripts/inspect_mobile.py")
if not SCRIPT.exists():
    # Also permit running from a colocated packaging workspace.
    SCRIPT = Path(__file__).with_name("inspect_mobile.py")


class InspectorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.root = self.directory / "project"
        self.root.mkdir()

    def write(self, path, content=""):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def invoke(self, *args, root=None, check=True):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(root or self.root), *args],
            text=True, capture_output=True, check=check,
            env={**os.environ, "SYNTHETIC_TEST_TOKEN": "synthetic-environment-secret"},
        )

    def test_monorepo_platforms_backend_contracts_and_automation(self):
        self.write("clients/a/pubspec.yaml", "dependencies:\n  flutter:\n    sdk: flutter\n  supabase_flutter: ^2.0.0")
        self.write("clients/a/test/widget_test.dart")
        self.write("clients/b/package.json", json.dumps({"dependencies": {"expo": "*", "react-native": "*"}}))
        self.write("clients/k/shared/build.gradle.kts", 'plugins { kotlin("multiplatform"); id("org.jetbrains.compose") }')
        self.write("clients/k/android/app/build.gradle.kts", "plugins { alias(libs.plugins.android.application) }")
        self.write("clients/ios/Reader.xcodeproj/project.pbxproj", "SDKROOT = iphoneos;")
        self.write("clients/ios/ReaderUITests/ReaderTests.swift")
        self.write("backend/supabase/config.toml")
        self.write("backend/supabase/functions/api/index.ts")
        self.write("backend/supabase/migrations/001.sql")
        self.write("backend/openapi.yaml")
        self.write("backend/api/requirements.txt", "fastapi>=0.95.0\n")
        self.write(".github/workflows/test.yml")
        self.write(".maestro/launch.yml")
        data = json.loads(self.invoke().stdout)
        signals = data["signals"]
        self.assertTrue({"flutter", "android", "ios", "react-native", "expo", "kotlin-multiplatform", "compose-multiplatform"} <= signals["platforms"].keys())
        self.assertEqual(signals["platforms"]["flutter"], ["clients/a/pubspec.yaml"])
        self.assertTrue({"fastapi", "supabase", "supabase-client", "supabase-edge-functions", "supabase-migrations"} <= signals["backends"].keys())
        self.assertEqual(signals["api_contracts"]["openapi"], ["backend/openapi.yaml"])
        self.assertTrue({"maestro", "dart-tests", "xcode-ui-tests"} <= signals["tests"].keys())
        self.assertEqual(signals["ci"]["github-actions"], [".github/workflows"])
        self.assertEqual(data["scan"]["limits_hit"], [])

    def test_untrusted_files_and_links(self):
        sensitive = "synthetic-project-secret"
        self.write(".env", sensitive)
        self.write("package.json", json.dumps({"name": sensitive, "scripts": {"install": sensitive}, "dependencies": {"expo": sensitive}}))
        self.write("upstreams/foreign/pubspec.yaml", "dependencies:\n  flutter:\n    sdk: flutter\n")
        self.write("node_modules/foreign/AndroidManifest.xml")
        outside = self.directory / "outside"
        outside.mkdir()
        (outside / "AndroidManifest.xml").write_text(sensitive)
        (self.root / "linkdir").symlink_to(outside, target_is_directory=True)
        (self.root / "AndroidManifest.xml").symlink_to(outside / "AndroidManifest.xml")
        result = self.invoke()
        self.assertNotIn(sensitive, result.stdout + result.stderr)
        self.assertNotIn("synthetic-environment-secret", result.stdout + result.stderr)
        self.assertNotIn(str(self.root), result.stdout)
        platforms = json.loads(result.stdout)["signals"]["platforms"]
        self.assertEqual(set(platforms), {"expo"})
        self.assertEqual(self.invoke(root=self.root / "linkdir", check=False).returncode, 2)

    def test_limits_and_bad_manifest(self):
        self.write("one/two/AndroidManifest.xml")
        self.write("package.json", "x" * (129 * 1024))
        data = json.loads(self.invoke("--max-depth", "0").stdout)
        self.assertEqual(set(data["scan"]["limits_hit"]), {"depth", "manifest_bytes"})
        self.assertFalse(data["signals"]["platforms"])
        self.write("package.json", "{ invalid: _: }")
        self.assertIn("entries", json.loads(self.invoke("--max-entries", "1").stdout)["scan"]["limits_hit"])
        self.assertEqual(self.invoke("--max-depth", "-1", check=False).returncode, 2)

    def test_kotlin_source_sets_not_package_names(self):
        self.write("Auth/src/commonTest/kotlin/a/AuthTest.kt", "@Test fun works() {}")
        self.write("Auth/src/iosTest/kotlin/a/AppleTest.kt")
        self.write("android/src/androidTest/kotlin/a/DeviceTest.kt")
        self.write("android/src/test/kotlin/a/UnitTest.kt")
        self.write("benchmarks/src/main/kotlin/androidx/test/uiautomator/Helper.kt")
        data = json.loads(self.invoke().stdout)["signals"]["tests"]
        self.assertEqual(data["kotlin-multiplatform-tests"], ["Auth/src/commonTest", "Auth/src/iosTest"])
        self.assertEqual(data["jvm-tests"], ["android/src/test"])
        self.assertEqual(data["android-instrumentation"], ["android/src/androidTest"])

    def test_manifest_syntax_and_comments(self):
        self.write("flutter/pubspec.yaml", "dependencies: {flutter: {sdk: flutter}, supabase_flutter: any}\n")
        self.write("backend/pyproject.toml", '[project]\nname = "test"\ndependencies = ["fastapi>=0.1", "Django"]\n')
        self.write("swift/Package.swift", 'let p = .package(url: "https://github.com/supabase/supabase-swift.git", from: "2.0.0")')
        self.write("kotlin/build.gradle.kts", 'implementation("io.github.jan-tennert.supabase:auth-kt:3.0.0")')
        self.write("java/build.gradle.kts", '// id("com.android.application")\n/* id("org.jetbrains.kotlin.multiplatform")\n id("org.jetbrains.compose") */\n')
        self.write("bad/package.json", "{invalid}")
        self.write("bad/pyproject.toml", "[broken")
        data = json.loads(self.invoke().stdout)
        self.assertEqual(set(data["signals"]["platforms"]), {"flutter", "swift-package"})
        self.assertEqual(data["signals"]["backends"]["supabase-client"],
                         ["flutter/pubspec.yaml", "kotlin/build.gradle.kts", "swift/Package.swift"])
        if sys.version_info >= (3, 11):
            self.assertIn("fastapi", data["signals"]["backends"])
            self.assertIn("django", data["signals"]["backends"])
        self.assertTrue({"bad/package.json", "bad/pyproject.toml"} <=
                        {w["path"] for w in data["scan"]["manifest_warnings"]})

    def test_empty_or_unrelated_directory(self):
        self.write("build.gradle", "tasks { }")
        self.write("logs/last-read.txt", "flutter react-native supabase")
        data = json.loads(self.invoke().stdout)
        self.assertTrue(all(not group for group in data["signals"].values()))
        self.assertEqual(data["schema_version"], 1)


if __name__ == "__main__":
    unittest.main()
