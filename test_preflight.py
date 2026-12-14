import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from preflight import audit, main

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def add(self, name, text="content"):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def test_empty(self):
        self.assertEqual(audit(self.root)["required_missing"], 2)
        self.assertEqual(audit(self.root)["recommended_missing"], 4)

    def test_complete(self):
        for path in ("README.md", "LICENSE", "docs/CONTRIBUTING.md", ".github/SECURITY.md",
                     "CHANGELOG.md", ".github/workflows/ci.yml"):
            self.add(path)
        report = audit(self.root)
        self.assertEqual(report["required_missing"], 0)
        self.assertEqual(report["recommended_missing"], 0)

    def test_empty_file_not_pass(self):
        self.add("README.md", "")
        self.assertEqual(audit(self.root)["required_missing"], 2)

    def test_non_yaml_workflow(self):
        self.add(".github/workflows/notes.txt")
        self.assertEqual(audit(self.root)["findings"][-1]["status"], "missing")

    def test_cli_exit_codes(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(self.root)]), 1)
            self.add("README.md")
            self.add("LICENSE")
            self.assertEqual(main([str(self.root), "--json"]), 0)
            self.assertEqual(main([str(self.root), "--strict"]), 1)

    def test_invalid_root(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main([str(self.root / "not-there")]), 2)

if __name__ == "__main__":
    unittest.main()
