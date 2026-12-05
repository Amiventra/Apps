"""Consumer worktree controls; no remote or native SDK needed."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from check_checkout import CheckoutError, check_checkout


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE).decode().strip()


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        git(self.root, "init", "-q")
        git(self.root, "config", "user.name", "Test")
        git(self.root, "config", "user.email", "test@example.invalid")
        self.path = self.root / "upstreams/test/source"
        self.path.mkdir(parents=True)
        (self.path / "file.txt").write_text("fixture\n")
        git(self.root, "add", "upstreams")
        git(self.root, "commit", "-qm", "snapshot")
        tree = git(self.root, "rev-parse", "HEAD:upstreams/test/source")
        (self.root / "sources.lock.json").write_text(json.dumps({"sources": [{"path": "upstreams/test/source", "tree": tree}]}))
        git(self.root, "add", "sources.lock.json")
        git(self.root, "commit", "-qm", "lock")

    def test_clean_and_missing_or_changed_file(self):
        check_checkout(self.root)
        (self.path / "file.txt").unlink()
        with self.assertRaisesRegex(CheckoutError, "Missing source"):
            check_checkout(self.root)
        (self.path / "file.txt").write_text("changed\n")
        with self.assertRaisesRegex(CheckoutError, "differs"):
            check_checkout(self.root)

    def test_sparse_skipped_file(self):
        git(self.root, "update-index", "--skip-worktree", "upstreams/test/source/file.txt")
        (self.path / "file.txt").unlink()
        with self.assertRaisesRegex(CheckoutError, "Skipped"):
            check_checkout(self.root)

    def test_uninitialized_or_wrong_submodule(self):
        source = self.root / "external"
        source.mkdir()
        git(source, "init", "-q")
        git(source, "config", "user.name", "Test")
        git(source, "config", "user.email", "test@example.invalid")
        (source / "sample").write_text("one")
        git(source, "add", "sample")
        git(source, "commit", "-qm", "one")
        path = "upstreams/test/sub"
        git(self.root, "-c", "protocol.file.allow=always", "submodule", "add", str(source), path)
        git(self.root, "commit", "-qam", "add submodule")
        check_checkout(self.root)
        sub = self.root / path
        git(sub, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "--allow-empty", "-qm", "different")
        with self.assertRaisesRegex(CheckoutError, "Wrong"):
            check_checkout(self.root)
        git(self.root, "submodule", "deinit", "-f", "--", path)
        with self.assertRaisesRegex(CheckoutError, "Wrong|Uninitialized"):
            check_checkout(self.root)


if __name__ == "__main__":
    unittest.main()
