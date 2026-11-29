"""CLI validation, including all 16 distributions of per-file decoding errors."""

from datetime import date
from itertools import product
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from cli_support import BODY, TYPES, document, run_cli
from metadata_frontmatter import parse_frontmatter
import repair_metadata
import validate_metadata

class ValidationTests(unittest.TestCase):
    def test_standalone_commands_with_cwd_and_explicit_root(self):
        for explicit in (False, True):
            with self.subTest(explicit=explicit), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                args = ["--root", tmp] if explicit else []
                (root / "AGENTS.md").write_text("# Local instructions\n")
                for module, code in ((validate_metadata, 1), (repair_metadata, 0), (validate_metadata, 0)):
                    result = subprocess.run([sys.executable, module.__file__, *args],
                                            cwd=None if explicit else root, capture_output=True, text=True)
                    self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                    self.assertEqual(result.stderr, "")
                    if module is validate_metadata:
                        self.assertIn("validation failed." if code else "validation passed.", result.stdout)
                self.assertEqual({p.name for p in (root / "docs").iterdir()}, set(TYPES))
                self.assertEqual((root / "AGENTS.md").read_text(), "# Local instructions\n")

    def test_every_subset_of_unreadable_files(self):
        # 89f54e9. A single error must survive any number of subsequent successes.
        malformed = (b"\xff", b"\xf0\x9f", b"\x80", b"\xed\xa0\x80")
        for flags in product((False, True), repeat=len(TYPES)):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                docs = root / "docs"
                docs.mkdir()
                for name, bad, invalid in zip(TYPES, flags, malformed):
                    if bad:
                        (docs / name).write_bytes(invalid)
                code, output = run_cli(repair_metadata, root)
                self.assertEqual(code, int(any(flags)), output)
                self.assertEqual({p.name for p in docs.iterdir()}, set(TYPES))
                for name, bad, invalid in zip(TYPES, flags, malformed):
                    path = docs / name
                    if bad:
                        self.assertIn(f"SKIPPED: docs/{name} (cannot read:", output)
                        self.assertEqual(path.read_bytes(), invalid)
                    else:
                        self.assertIn(f"Created metadata: docs/{name}", output)
                        self.assertTrue(path.read_bytes().startswith(b"---\n"))
                before = {p: p.read_bytes() for p in docs.iterdir()}
                code, output = run_cli(validate_metadata, root)
                self.assertEqual(code, int(any(flags)), output)
                for name, bad in zip(TYPES, flags):
                    self.assertIn(f"{'ERROR' if bad else 'OK'}: docs/{name}", output)
                self.assertEqual(output.count("Cannot read file:"), sum(flags))
                self.assertEqual({p: p.read_bytes() for p in docs.iterdir()}, before)
                for name, bad in zip(TYPES, flags):
                    if bad:
                        (docs / name).write_text(BODY)
                self.assertEqual(run_cli(repair_metadata, root)[0], 0)
                self.assertEqual(run_cli(validate_metadata, root)[0], 0)

    def test_field_diagnostics_and_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            for name in TYPES:
                (docs / name).write_text(document(name))
            path = docs / "TASKS.md"
            for old, new, message in (
                ("updated: 2020-01-01\n", "", "Missing required field: updated"),
                ("task_state", "wrong", "Invalid doc_type: wrong"),
                ("task_state", "context", "expected task_state"),
                ("created: 2020-01-01", "created: June 13", "Invalid date format"),
                ("created: 2020-01-01", "created: 2026-02-31", "Invalid date format for created"),
            ):
                with self.subTest(new=new):
                    path.write_text(document("TASKS.md").replace(old, new))
                    code, output = run_cli(validate_metadata, root)
                    self.assertEqual(code, 1)
                    self.assertIn(message, output)
                    self.assertEqual(run_cli(repair_metadata, root)[0], 0)
                    self.assertEqual(run_cli(validate_metadata, root)[0], 0)
                    data, body, _ = parse_frontmatter(path.read_text())
                    self.assertEqual(body, "\n" + BODY)
                    self.assertEqual(data["custom_field"], "my_value")
                    self.assertEqual(data["updated"], date.today().isoformat())
                    if old.startswith("created:"):
                        self.assertEqual(data["created"], date.today().isoformat())
