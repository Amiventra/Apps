"""Exercise publication with disposable local repositories and synthetic GitHub replies."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
TOOLS = HERE if (HERE / "publish_snapshots.py").exists() else HERE.parent / "tools"
sys.path.insert(0, str(TOOLS))
SPEC = importlib.util.spec_from_file_location("publisher", TOOLS / "publish_snapshots.py")
publisher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(publisher)


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], stderr=subprocess.PIPE).decode().strip()


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.repo = base / "apps"
        self.remote = base / "origin.git"
        self.repo.mkdir()
        self.remote.mkdir()
        git(self.remote, "init", "--bare", "-q")
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.name", "Test")
        git(self.repo, "config", "user.email", "test@example.invalid")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        sources = self.sources = base / "mirrors"
        rows = []
        for name in ["one", "two"]:
            slug = f"team/{name}"
            source = sources / slug
            source.mkdir(parents=True)
            git(source, "init", "-q")
            (source / "README").write_text(name)
            git(source, "add", "README")
            git(source, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")
            row = {"repo": slug, "path": "upstreams/" + slug, "commit": git(source, "rev-parse", "HEAD"),
                   "tree": git(source, "rev-parse", "HEAD^{tree}"), "mode": "snapshot"}
            rows.append(row)
            (self.repo / row["path"]).mkdir(parents=True)
            git(self.repo, "config", "-f", ".gitmodules", f"submodule.{name}.path", row["path"])
            git(self.repo, "config", "-f", ".gitmodules", f"submodule.{name}.url", f"https://github.com/{slug}.git")
            git(self.repo, "update-index", "--add", "--cacheinfo", f"160000,{row['commit']},{row['path']}")
        (self.repo / "sources.lock.json").write_text(json.dumps({"sources": rows}, indent=2) + "\n")
        tools = self.repo / "tools"
        tools.mkdir()
        # Host the unmodified importer behind an offline mirror option.
        shutil.copy(TOOLS / "build_snapshots.py", tools / "real_importer.py")
        (tools / "build_snapshots.py").write_text(
            "import os,sys\nos.execv(sys.executable,[sys.executable,'tools/real_importer.py',"
            + repr("--source-root") + "," + repr(str(sources)) + ",*sys.argv[1:]])\n")
        (tools / "render_sources.py").write_text(
            "from pathlib import Path\nimport json\n"
            "src=json.loads(Path('sources.lock.json').read_text())['sources']\n"
            "Path('SOURCES.md').write_text('\\n'.join(r['repo']+' '+r['mode'] for r in src))")
        (self.repo / "SOURCES.md").write_text("catalog")
        git(self.repo, "add", ".gitmodules", "tools", "sources.lock.json", "SOURCES.md")
        git(self.repo, "commit", "-qm", "Start from links")
        git(self.repo, "push", "-q", "origin", "main")
        self.base = git(self.repo, "rev-parse", "HEAD")
        self.rows = rows

    def simulate(self, rejection=None):
        self.output = io.StringIO()
        original = subprocess.run
        fired = False
        def run(args, *a, **kw):
            nonlocal fired
            if not fired and "push" in args and rejection is not None:
                fired = True
                return subprocess.CompletedProcess(args, 1, b"", rejection)
            return original(args, *a, **kw)
        with patch.object(subprocess, "run", run), contextlib.redirect_stdout(self.output):
            publisher.publish(self.repo, self.sources)

    def test_bad_commit_and_tree_stop_before_any_publication(self):
        for field in ("commit", "tree"):
            original = self.rows[0][field]
            self.rows[0][field] = "0" * 40
            (self.repo / "sources.lock.json").write_text(json.dumps({"sources": self.rows}))
            with self.assertRaises(publisher.ImportFailure):
                self.simulate()
            self.assertEqual(git(self.remote, "rev-parse", "refs/heads/main"), self.base)
            self.rows[0][field] = original

    def test_success_and_repeat(self):
        self.simulate()
        end = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(git(self.remote, "rev-parse", "refs/heads/main"), end)
        self.assertEqual(git(self.repo, "rev-list", "--count", self.base + "..HEAD"), "2")
        self.simulate()
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), end)

    def test_secret_rule_restores_link_and_continues(self):
        self.simulate(b"GH013: rules. Push cannot contain secrets. fabricated-sensitive-value")
        local = json.loads((self.repo / "sources.lock.json").read_text())["sources"]
        self.assertEqual(local[0]["mode"], "submodule")
        self.assertIn("push protection", local[0]["inclusionNote"])
        self.assertIn("team/one submodule", (self.repo / "SOURCES.md").read_text())
        self.assertEqual(git(self.remote, "ls-tree", "refs/heads/main", self.rows[0]["path"]).split()[0], "160000")
        self.assertEqual(git(self.remote, "rev-parse", "refs/heads/main:" + self.rows[1]["path"]), local[1]["tree"])
        self.assertIn("team/one", git(self.remote, "show", "refs/heads/main:.gitmodules"))
        self.assertEqual(git(self.repo, "rev-list", "--count", self.base + "..HEAD"), "2")
        self.assertNotIn("fabricated-sensitive-value", self.output.getvalue())
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")

    def update_lock(self):
        (self.repo / "sources.lock.json").write_text(json.dumps({"sources": self.rows}, indent=2) + "\n")

    def repin(self, row, message):
        self.update_lock()
        git(self.repo, "config", "-f", ".gitmodules", "submodule.repin.path", row["path"])
        git(self.repo, "config", "-f", ".gitmodules", "submodule.repin.url", "https://github.com/" + row["repo"] + ".git")
        entries = subprocess.check_output(["git", "-C", str(self.repo), "ls-files", "-z", "--", row["path"]])
        subprocess.run(["git", "-C", str(self.repo), "update-index", "--force-remove", "-z", "--stdin"],
                       input=entries, check=True, capture_output=True)
        git(self.repo, "update-index", "--add", "--cacheinfo", f"160000,{row['commit']},{row['path']}")
        git(self.repo, "add", "sources.lock.json", ".gitmodules")
        git(self.repo, "commit", "-qm", message)
        git(self.repo, "push", "-q", "origin", "main")

    def test_nested_dependency_removal_and_rename(self):
        parent, child = self.rows
        src = self.sources / parent["repo"]
        previous = None
        for name in ("old", "new", None):
            if previous:
                git(src, "update-index", "--force-remove", "--", previous)
                (src / ".gitmodules").unlink()
                git(src, "add", "-u")
            nested = []
            if name:
                path = "deps/" + name
                git(src, "config", "-f", ".gitmodules", "submodule.child.path", path)
                git(src, "config", "-f", ".gitmodules", "submodule.child.url", "https://github.com/" + child["repo"] + ".git")
                git(src, "add", ".gitmodules")
                git(src, "update-index", "--add", "--cacheinfo", f"160000,{child['commit']},{path}")
                nested = [{"path": path, "repo": child["repo"], "commit": child["commit"]}]
            git(src, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "change nested")
            parent.update(commit=git(src, "rev-parse", "HEAD"), tree=git(src, "rev-parse", "HEAD^{tree}"), nestedSubmodules=nested)
            # The first repin replaces the original gitlink, later repins replace snapshots.
            if previous is None and name == "old":
                git(self.repo, "config", "-f", ".gitmodules", "--remove-section", "submodule.one")
            self.repin(parent, "repin")
            self.simulate()
            modules = git(self.remote, "show", "refs/heads/main:.gitmodules")
            if previous:
                self.assertNotIn(parent["path"] + "/" + previous, modules)
            if name:
                self.assertIn(parent["path"] + "/" + path, modules)
            previous = path if name else None

    def test_candidate_validation_rejection_does_not_push(self):
        with patch.object(publisher, "check_sources", side_effect=AssertionError("bad candidate")):
            with self.assertRaisesRegex(publisher.PublishError, "before push"):
                self.simulate()
        self.assertEqual(git(self.remote, "rev-parse", "refs/heads/main"), self.base)

    def test_lfs_classifier_is_specific(self):
        self.assertIn("Git LFS", publisher.reject_reason(b"GH008: At least 1 unknown Git LFS object"))
        self.assertIsNone(publisher.reject_reason(b"GH008 unrelated"))
        self.assertIsNone(publisher.reject_reason(b"GH013 signed commits required"))

    def test_other_rejections_leave_remote_intact(self):
        with self.assertRaisesRegex(publisher.PublishError, "not confirmed"):
            self.simulate(b"GH013: protected branch requires signed commit")
        self.assertEqual(git(self.remote, "rev-parse", "refs/heads/main"), self.base)
        self.assertEqual(json.loads((self.repo / "sources.lock.json").read_text())["sources"][0]["mode"], "snapshot")

    def test_divergent_remote_stops_without_rewriting(self):
        self.simulate()
        head = git(self.repo, "rev-parse", "HEAD")
        git(self.remote, "update-ref", "refs/heads/main", self.base, head)
        with self.assertRaisesRegex(publisher.PublishError, "Remote main changed"):
            self.simulate()
        self.assertEqual(git(self.remote, "rev-parse", "refs/heads/main"), self.base)


if __name__ == "__main__":
    unittest.main()
