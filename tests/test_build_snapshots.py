"""Offline integration tests for pinned Git source imports."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
SCRIPT = next(p for p in (HERE / "build_snapshots.py", HERE.parent / "tools" / "build_snapshots.py") if p.exists())


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.sources = base / "clones"
        self.target = base / "apps"
        self.target.mkdir()
        self.rows = []
        self.git(self.target, "init", "-q")
        # Keep disposable objects alive only for the test, without detached Git housekeeping.
        self.git(self.target, "config", "maintenance.auto", "false")
        self.git(self.target, "config", "gc.auto", "0")
        self.git(self.target, "config", "user.name", "Test")
        self.git(self.target, "config", "user.email", "test@example.invalid")
        for n, mode in [("alpha", "snapshot"), ("beta", "snapshot"), ("reserved", "submodule")]:
            name = f"Test/{n}"
            src = self.sources / name
            src.mkdir(parents=True)
            self.git(src, "init", "-q")
            self.git(src, "config", "maintenance.auto", "false")
            self.git(src, "config", "gc.auto", "0")
            (src / "LICENSE").write_bytes(b"License fixture\n")
            run = src / "run-me"
            run.write_bytes(b"#!/bin/sh\nexit 99\n")
            run.chmod(0o755)
            (src / "pointer").symlink_to("run-me")
            # Exercise Git's NUL-delimited handling on legal non-text paths.
            (src / "name\nwith tab\t").write_bytes(n.encode() + b"\0data\r\n")
            self.git(src, "add", ".")
            self.git(src, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "commit", "-qm", "fixture")
            sha = self.git(src, "rev-parse", "HEAD")
            path = "upstreams/" + name
            (self.target / path).mkdir(parents=True)
            tree = self.git(src, "rev-parse", "HEAD^{tree}")
            self.rows.append({"repo": name, "path": path, "mode": mode, "commit": sha, "tree": tree})
            self.git(self.target, "config", "-f", ".gitmodules", f"submodule.{n}.path", path)
            self.git(self.target, "config", "-f", ".gitmodules", f"submodule.{n}.url", f"https://github.com/{name}.git")
            self.git(self.target, "update-index", "--add", "--cacheinfo", f"160000,{sha},{path}")
        (self.target / "sources.lock.json").write_text(json.dumps({"sources": self.rows}))
        self.git(self.target, "add", "sources.lock.json", ".gitmodules")
        self.git(self.target, "commit", "-qm", "seed")
        self.base = self.git(self.target, "rev-parse", "HEAD")

    def publish_test_pin(self, row):
        src = self.sources / row["repo"]
        self.git(src, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "new upstream revision")
        row["commit"] = self.git(src, "rev-parse", "HEAD")
        row["tree"] = self.git(src, "rev-parse", "HEAD^{tree}")
        (self.target / "sources.lock.json").write_text(json.dumps({"sources": self.rows}))
        self.git(self.target, "add", "sources.lock.json")
        self.git(self.target, "update-index", "--cacheinfo", f"160000,{row['commit']},{row['path']}")
        self.git(self.target, "commit", "-qm", "advance test pin")

    def git(self, cwd, *args):
        p = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, check=True)
        return os.fsdecode(p.stdout).strip()

    def invoke(self, *args, ok=True):
        res = subprocess.run([sys.executable, str(SCRIPT), "--source-root", str(self.sources), *args],
                             cwd=self.target, text=True, capture_output=True)
        if ok:
            self.assertEqual(res.returncode, 0, res.stderr)
        else:
            self.assertNotEqual(res.returncode, 0, res.stdout)
        return res

    def test_stage_commit_preserve_modes_and_nested_names_then_repeat(self):
        self.invoke()
        self.invoke()
        self.assertEqual(self.git(self.target, "rev-parse", "HEAD"), self.base)
        for row in self.rows[:2]:
            expected = self.git(self.sources / row["repo"], "rev-parse", "HEAD^{tree}")
            tree = self.git(self.target, "write-tree")
            self.assertEqual(self.git(self.target, "rev-parse", f"{tree}:{row['path']}"), expected)
            self.assertFalse((self.target / row["path"] / "run-me").exists())
        self.git(self.target, "commit", "-qm", "import fixture")
        self.assertEqual(self.git(self.target, "status", "--porcelain"), "")
        self.assertTrue(self.git(self.target, "ls-tree", "HEAD", self.rows[2]["path"]).startswith("160000 "))
        self.assertEqual(self.git(self.target, "config", "-f", ".gitmodules", "--name-only", "--get-regexp", "url"),
                         "submodule.reserved.url")
        self.invoke()
        self.assertEqual(self.git(self.target, "status", "--porcelain"), "")

    def test_local_commits_resumable_one_per_import(self):
        self.invoke("--repo", self.rows[0]["repo"], "--commit-each")
        self.invoke("--commit-each")
        self.assertEqual(self.git(self.target, "rev-list", "--count", f"{self.base}..HEAD"), "2")
        self.assertEqual(self.git(self.target, "status", "--porcelain"), "")
        self.assertEqual(self.git(self.target, "rev-parse", "--is-shallow-repository"), "false")

    def test_existing_index_does_not_lose_unrelated_staging(self):
        (self.target / "unrelated").write_text("leave this intact")
        self.git(self.target, "add", "unrelated")
        tree = self.git(self.target, "write-tree")
        self.invoke(ok=False)
        self.assertEqual(self.git(self.target, "write-tree"), tree)
        self.assertEqual(self.git(self.target, "rev-parse", "HEAD"), self.base)

    def test_reject_oversized_blob_without_changing_index(self):
        row = self.rows[0]
        src = self.sources / row["repo"]
        with (src / "large-fixture").open("wb") as blob:
            blob.truncate(100 * 1024 * 1024 + 1)
        self.git(src, "add", ".")
        self.publish_test_pin(row)
        result = self.invoke("--repo", row["repo"], ok=False)
        self.assertIn("GitHub blob limit", result.stderr)
        self.assertEqual(self.git(self.target, "write-tree"), self.git(self.target, "rev-parse", "HEAD^{tree}"))

    def make_nested(self):
        parent, child = self.rows[:2]
        path = "submodules/nested-child"
        src = self.sources / parent["repo"]
        self.git(src, "config", "--file", ".gitmodules", "submodule.child.path", path)
        self.git(src, "config", "--file", ".gitmodules", "submodule.child.url", "git@github.com:Test/beta.git")
        self.git(src, "add", ".gitmodules")
        self.git(src, "update-index", "--add", "--cacheinfo", f"160000,{child['commit']},{path}")
        parent["nestedSubmodules"] = [{"path": path, "repo": child["repo"], "commit": child["commit"]}]
        self.publish_test_pin(parent)
        return parent, child, path

    def test_preserve_nested_link_and_attach_root_mapping(self):
        parent, child, path = self.make_nested()
        self.invoke("--commit-each")
        prefix = parent["path"] + "/" + path
        url = self.git(self.target, "config", "--file", ".gitmodules", f"submodule.{prefix}.url")
        self.assertEqual(url, "https://github.com/Test/beta.git")
        self.assertEqual(self.git(self.target, "rev-parse", "HEAD:" + prefix), child["commit"])
        self.assertEqual(self.git(self.target, "rev-parse", "HEAD:" + parent["path"]), parent["tree"])
        self.assertIn("git@github.com:Test/beta.git",
                      self.git(self.target, "show", "HEAD:" + parent["path"] + "/.gitmodules"))
        self.invoke("--commit-each")
        self.assertEqual(self.git(self.target, "status", "--porcelain"), "")

    def test_reject_wrong_tree_unlisted_nested_or_altered_nested_url(self):
        parent, child, path = self.make_nested()
        original_tree = parent["tree"]
        def check(reason):
            (self.target / "sources.lock.json").write_text(json.dumps({"sources": self.rows}))
            self.assertIn(reason, self.invoke("--repo", parent["repo"], ok=False).stderr)
            self.assertEqual(self.git(self.target, "write-tree"), self.git(self.target, "rev-parse", "HEAD^{tree}"))
        parent["tree"] = "a" * 40
        check("Locked tree differs")
        parent["tree"] = original_tree
        parent["nestedSubmodules"] = []
        check("Nested gitlinks disagree")
        parent["nestedSubmodules"] = [{"path": path, "repo": "Other/fork", "commit": child["commit"]}]
        check("Unexpected nested submodule URL")

    def test_wrong_pin_is_rejected_before_staging(self):
        self.rows[1]["commit"] = "f" * 40
        (self.target / "sources.lock.json").write_text(json.dumps({"sources": self.rows}))
        self.invoke(ok=False)
        self.assertEqual(self.git(self.target, "write-tree"), self.git(self.target, "rev-parse", "HEAD^{tree}"))

    def test_checkout_default_fetch_resolves_real_git_commit(self):
        # Rewrite public origins to disposable test repositories in this process only.
        env = {**os.environ, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": f"url.{self.sources.as_uri()}/.insteadOf",
               "GIT_CONFIG_VALUE_0": "https://github.com/"}
        for repo in self.sources.glob("*/*"):
            repo.rename(repo.with_name(repo.name + ".git"))
        p = subprocess.run([sys.executable, str(SCRIPT), "--repo", self.rows[0]["repo"]], cwd=self.target,
                           env=env, text=True, capture_output=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.git(self.target, "rev-parse", "--is-shallow-repository"), "false")


if __name__ == "__main__":
    unittest.main()
