#!/usr/bin/env python3
"""Report structural signals in a mobile project without running project code."""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import re
import stat
import sys

try:
    import tomllib
except ImportError:  # Python 3.10 and older: report unsupported TOML rather than guessing.
    tomllib = None

READ_LIMIT = 128 * 1024
MAX_LOCATIONS = 32
SKIP = {
    ".build", ".dart_tool", ".expo", ".git", ".gradle", ".idea", ".kotlin",
    ".next", ".nuxt", ".pnpm-store", ".swiftpm", ".terraform", ".venv",
    ".yarn", "Pods", "DerivedData", "__pycache__", "build", "builds", "coverage",
    "deps", "dist", "external", "node_modules", "out", "packages-cache", "target",
    "third-party", "third_party", "upstream", "upstreams", "vendor", "vendored", "venv",
}
SKIP_FOLDED = {name.casefold() for name in SKIP}


def strip_comments(data):
    """Ignore common Gradle/Swift comments without discarding quoted URLs."""
    tokens = re.compile(r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(/\*[\s\S]*?\*/|//[^\r\n]*)""")
    return tokens.sub(lambda match: match[1] if match[1] else re.sub(r"[^\n]", " ", match[2]), data)


class Inspector:
    def __init__(self, root, max_depth, max_entries):
        self.root = root
        self.max_depth = max_depth
        self.max_entries = max_entries
        self.groups = {key: defaultdict(set) for key in ("platforms", "backends", "api_contracts", "tests", "ci")}
        self.entries = 0
        self.directories = 0
        self.unreadable = 0
        self.limits_hit = set()
        self.manifest_warnings = set()

    def record(self, group, name, path):
        locations = self.groups[group][name]
        relative = path.relative_to(self.root).as_posix()
        if relative in locations or len(locations) < MAX_LOCATIONS:
            locations.add(relative)
        else:
            self.limits_hit.add("locations_per_signal")

    def warn(self, path, reason):
        if len(self.manifest_warnings) < MAX_LOCATIONS:
            self.manifest_warnings.add((path.relative_to(self.root).as_posix(), reason))
        else:
            self.limits_hit.add("manifest_warnings")

    def read_manifest(self, path):
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        try:
            with os.fdopen(os.open(path, flags), "rb") as source:
                info = os.fstat(source.fileno())
                if not stat.S_ISREG(info.st_mode):
                    return ""
                if info.st_size > READ_LIMIT:
                    self.limits_hit.add("manifest_bytes")
                    return ""
                data = source.read(READ_LIMIT + 1)
                if len(data) > READ_LIMIT:
                    self.limits_hit.add("manifest_bytes")
                    return ""
                return data.decode("utf-8", errors="replace")
        except OSError:
            self.unreadable += 1
            return ""

    def node_manifest(self, path):
        try:
            manifest = json.loads(self.read_manifest(path))
        except (ValueError, RecursionError):
            self.warn(path, "Invalid or unreadable JSON manifest")
            return
        if not isinstance(manifest, dict):
            self.warn(path, "Expected a JSON object")
            return
        deps = set()
        for key in ("dependencies", "devDependencies", "peerDependencies"):
            mapping = manifest.get(key)
            if isinstance(mapping, dict):
                deps.update(mapping)
        for package, signal in (("react-native", "react-native"), ("expo", "expo")):
            if package in deps:
                self.record("platforms", signal, path)
        for package in ("express", "fastify", "@nestjs/core", "hono"):
            if package in deps:
                self.record("backends", package, path)
        if "@supabase/supabase-js" in deps:
            self.record("backends", "supabase-client", path)
        for package in ("jest", "vitest", "detox", "@playwright/test"):
            if package in deps:
                self.record("tests", package, path)

    def gradle(self, path):
        data = strip_comments(self.read_manifest(path))
        declarations = (
            ("android", r"com\.android\.(?:application|library)|libs\.plugins\.android[.\w-]*(?:[Aa]pplication|[Ll]ibrary)"),
            ("kotlin-multiplatform", r"org\.jetbrains\.kotlin\.multiplatform|kotlin\s*\(\s*['\"]multiplatform|libs\.plugins\.kotlin[.\w-]*[Mm]ultiplatform"),
            ("compose-multiplatform", r"org\.jetbrains\.compose(?:['\"]|\s)|libs\.plugins\.compose[.\w-]*[Mm]ultiplatform"),
        )
        for signal, pattern in declarations:
            if re.search(pattern, data):
                self.record("platforms", signal, path)
        if re.search(r"['\"](?:io\.github\.jan-tennert\.supabase|io\.github\.supabase):[^'\"]+['\"]", data):
            self.record("backends", "supabase-client", path)

    def python_manifest(self, path):
        data = self.read_manifest(path)
        if path.name == "requirements.txt":
            dependencies = data.splitlines()
        else:
            if tomllib is None:
                self.warn(path, "TOML parsing requires Python 3.11+; inspect manifest manually")
                return
            try:
                parsed = tomllib.loads(data)
                project = parsed.get("project", {})
                dependencies = list(project.get("dependencies", []))
                for group in project.get("optional-dependencies", {}).values():
                    dependencies.extend(group)
                poetry = parsed.get("tool", {}).get("poetry", {})
                dependencies.extend(poetry.get("dependencies", {}).keys())
                for group in poetry.get("group", {}).values():
                    dependencies.extend(group.get("dependencies", {}).keys())
                if not all(isinstance(item, str) for item in dependencies):
                    raise ValueError("invalid dependency type")
            except (ValueError, TypeError, AttributeError, RecursionError):
                self.warn(path, "Invalid or unsupported TOML dependency metadata")
                return
        for dependency in dependencies:
            match = re.match(r"\s*([A-Za-z0-9_.-]+)(?=[=~<>!;\[\s@]|$)", dependency)
            if match and match[1].lower() in {"fastapi", "flask", "django"}:
                self.record("backends", match[1].lower(), path)

    def flutter_manifest(self, path):
        data = self.read_manifest(path)
        # Bounded heuristic for normal block and flow mappings, without a YAML runtime.
        data = "\n".join(line for line in data.splitlines() if not line.lstrip().startswith("#"))
        if re.search(r"""(?m)^\s*sdk:\s*['"]?flutter['"]?\s*(?:#.*)?$""", data) or re.search(
                r"""(?:^|[\s{,])['"]?flutter['"]?\s*:\s*\{[^}\n]*\bsdk\s*:\s*['"]?flutter['"]?(?=[\s,}])""", data):
            self.record("platforms", "flutter", path)
        if re.search(r"""(?:^|[\s{,])['"]?supabase_flutter['"]?\s*:""", data):
            self.record("backends", "supabase-client", path)
        if re.search(r"(?m)^\s*(?:dependencies|dev_dependencies):\s*[*&!]", data):
            self.warn(path, "YAML anchors, tags or aliases may require manual dependency inspection")

    def kotlin_test_source(self, path, parts):
        # Use the source-set boundary; package names such as androidx/test are not test roots.
        folder_parts = parts[:-1]
        if "src" in folder_parts:
            pos = folder_parts.index("src")
            source_set = folder_parts[pos + 1] if pos + 1 < len(folder_parts) else ""
            if source_set in {"androidTest", "androidInstrumentedTest"} or source_set.startswith("androidTest"):
                kind = "android-instrumentation"
            elif source_set in {"test", "androidUnitTest"} or source_set.startswith("test"):
                kind = "jvm-tests"
            elif re.fullmatch(r"[A-Za-z][A-Za-z0-9]*Test", source_set):
                kind = "kotlin-multiplatform-tests"
            else:
                return
            self.record("tests", kind, self.root.joinpath(*folder_parts[:pos + 2]))
        elif folder_parts and folder_parts[0] in {"test", "tests", "androidTest"}:
            self.record("tests", "android-instrumentation" if folder_parts[0] == "androidTest" else "jvm-tests",
                        self.root / folder_parts[0])

    def inspect_file(self, path):
        name = path.name
        parts = path.relative_to(self.root).parts
        if name == "pubspec.yaml":
            self.flutter_manifest(path)
        elif name == "package.json":
            self.node_manifest(path)
        elif name in {"build.gradle", "build.gradle.kts"}:
            self.gradle(path)
        elif name == "AndroidManifest.xml":
            self.record("platforms", "android", path)
        elif name == "project.pbxproj" and path.parent.suffix == ".xcodeproj":
            self.record("platforms", "xcode-project", path.parent)
            data = strip_comments(self.read_manifest(path))
            if re.search(r"IPHONEOS_DEPLOYMENT_TARGET|SDKROOT\s*=\s*iphone(?:os|simulator)", data):
                self.record("platforms", "ios", path.parent)
            if re.search(r"https://github\.com/supabase/supabase-swift(?:\.git)?", data, re.I):
                self.record("backends", "supabase-client", path)
        elif name == "contents.xcworkspacedata" and path.parent.suffix == ".xcworkspace":
            self.record("platforms", "xcode-workspace", path.parent)
        elif name == "Package.swift":
            self.record("platforms", "swift-package", path)
            if re.search(r"https://github\.com/supabase/supabase-swift(?:\.git)?", strip_comments(self.read_manifest(path)), re.I):
                self.record("backends", "supabase-client", path)
        if name in {"pyproject.toml", "requirements.txt"}:
            self.python_manifest(path)
        if name == "config.toml" and path.parent.name == "supabase":
            self.record("backends", "supabase", path)
        if "supabase" in parts and "migrations" in parts and path.suffix == ".sql":
            self.record("backends", "supabase-migrations", path.parent)
        if "supabase" in parts and "functions" in parts and name in {"index.ts", "index.js"}:
            self.record("backends", "supabase-edge-functions", path.parent)
        if name in {"wrangler.toml", "wrangler.jsonc", "wrangler.json", "firebase.json"}:
            self.record("backends", "firebase" if name == "firebase.json" else "cloudflare", path)
        if name.casefold() in {"openapi.yaml", "openapi.yml", "openapi.json", "swagger.json", "swagger.yaml", "swagger.yml"}:
            self.record("api_contracts", "openapi", path)
        if name in {"schema.graphql", "schema.graphqls", "schema.gql"}:
            self.record("api_contracts", "graphql", path)
        if path.suffix == ".proto":
            self.record("api_contracts", "protobuf", path.parent)
        if ".github" in parts and path.parent.name == "workflows" and path.suffix in {".yml", ".yaml"}:
            self.record("ci", "github-actions", path.parent)
        if name in {".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile", "bitrise.yml", "codemagic.yaml"}:
            self.record("ci", name, path)
        if name == "Fastfile" and path.parent.name == "fastlane":
            self.record("ci", "fastlane", path)
        if ".maestro" in parts and path.suffix in {".yaml", ".yml"}:
            self.record("tests", "maestro", path.parent)
        if name.endswith("_test.dart"):
            self.record("tests", "flutter-integration" if "integration_test" in parts else "dart-tests", path.parent)
        if path.suffix in {".kt", ".java"}:
            self.kotlin_test_source(path, parts)
        if path.suffix == ".swift" and any(part.endswith("Tests") for part in parts[:-1]):
            kind = "xcode-ui-tests" if any(part.endswith("UITests") for part in parts[:-1]) else "swift-tests"
            self.record("tests", kind, path.parent)
        if (name.startswith("test_") or name.endswith("_test.py")) and path.suffix == ".py":
            self.record("tests", "python-tests", path.parent)

    def run(self):
        queue = [(self.root, 0)]
        while queue and self.entries < self.max_entries:
            folder, depth = queue.pop()
            self.directories += 1
            children = []
            try:
                with os.scandir(folder) as items:
                    for item in items:
                        if self.entries >= self.max_entries:
                            self.limits_hit.add("entries")
                            break
                        self.entries += 1
                        if item.name.casefold() in SKIP_FOLDED or item.is_symlink():
                            continue
                        path = Path(item.path)
                        if item.is_dir(follow_symlinks=False):
                            if depth < self.max_depth:
                                children.append((path, depth + 1))
                            else:
                                self.limits_hit.add("depth")
                        elif item.is_file(follow_symlinks=False):
                            self.inspect_file(path)
            except OSError:
                self.unreadable += 1
            queue.extend(sorted(children, reverse=True))
        if queue:
            self.limits_hit.add("entries")
        return {
            "schema_version": 1,
            "signals": {group: {k: sorted(v) for k, v in sorted(names.items())}
                        for group, names in self.groups.items()},
            "scan": {"directories": self.directories, "entries": self.entries,
                     "unreadable": self.unreadable, "limits_hit": sorted(self.limits_hit),
                     "manifest_warnings": [{"path": path, "reason": reason}
                                           for path, reason in sorted(self.manifest_warnings)]},
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", nargs="?", default=".", type=Path)
    parser.add_argument("--max-depth", type=int, default=12, help="directory levels to descend (0–24)")
    parser.add_argument("--max-entries", type=int, default=30000, help="entries to inspect (1–100000)")
    args = parser.parse_args()
    if not 0 <= args.max_depth <= 24 or not 1 <= args.max_entries <= 100000:
        parser.error("limits out of range")
    if args.project.is_symlink() or not args.project.is_dir():
        parser.error("project must be an existing directory, not a symlink")
    result = Inspector(args.project.absolute(), args.max_depth, args.max_entries).run()
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
