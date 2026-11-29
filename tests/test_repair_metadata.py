"""Repair CLI behavior for existing documents and unsafe destinations."""

from datetime import date
from pathlib import Path
import tempfile
import unittest

from cli_support import BODY, TYPES, document, run_cli
import repair_metadata
import validate_metadata
from metadata_frontmatter import parse_frontmatter


class RepairTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.docs = self.root / "docs"
        self.docs.mkdir()
        self.tasks = self.docs / "TASKS.md"

    def test_touch_and_idempotence(self):
        for name in TYPES:
            (self.docs / name).write_text(document(name))
        original = self.tasks.read_bytes()
        code, output = run_cli(repair_metadata, self.root)
        self.assertEqual(code, 0)
        self.assertEqual(output.count("Skipped unchanged:"), len(TYPES))
        self.assertNotIn("Updated metadata", output)
        self.assertEqual(self.tasks.read_bytes(), original)
        self.assertEqual(run_cli(repair_metadata, self.root, "--touch")[0], 0)
        data, body, _ = parse_frontmatter(self.tasks.read_text())
        self.assertEqual(data["updated"], date.today().isoformat())
        self.assertEqual(body, "\n" + BODY)
        self.assertEqual(list(data), ["title", "description", "doc_type", "status", "created",
                                     "updated", "tags", "audience", "related", "custom_field"])

    def test_plain_and_malformed_documents(self):
        self.tasks.write_text(BODY)
        code, output = run_cli(validate_metadata, self.root)
        self.assertEqual(code, 1)
        self.assertIn("No YAML frontmatter found", output)
        self.assertEqual(run_cli(repair_metadata, self.root)[0], 0)
        self.assertTrue(self.tasks.read_text().endswith(BODY))
        for block in ("title: T\ninvalid line\n---", "title: T", "title: T\ntitle: T\n---",
                      "title: T\n  - item\n---"):
            with self.subTest(block=block):
                original = f"---\n{block}\n{BODY}".encode()
                self.tasks.write_bytes(original)
                code, output = run_cli(repair_metadata, self.root)
                self.assertEqual(code, 1)
                self.assertIn("SKIPPED: docs/TASKS.md", output)
                self.assertEqual(self.tasks.read_bytes(), original)

    def test_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp)
            self.docs.rmdir()
            self.docs.symlink_to(outside)
            code, output = run_cli(repair_metadata, self.root)
            self.assertEqual(code, 1)
            self.assertIn("ERROR: docs/", output)
            self.assertEqual(list(outside.iterdir()), [])
            self.docs.unlink()
            self.docs.mkdir()
            target = outside / "notes"
            self.tasks.symlink_to(target)
            for exists in (False, True):
                if exists:
                    target.write_text(BODY)
                code, output = run_cli(repair_metadata, self.root)
                self.assertEqual(code, 1)
                self.assertIn("SKIPPED: docs/TASKS.md", output)
                self.assertEqual(target.exists(), exists)
                if exists:
                    self.assertEqual(target.read_text(), BODY)
