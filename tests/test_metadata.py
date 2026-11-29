"""Public metadata API contracts, exercised across all four document types."""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "project-memory/scripts"))
import metadata as m


FILES = ("PROJECT_CONTEXT.md", "DECISIONS.md", "TASKS.md", "CHANGELOG_WORK.md")
TYPES = ("context", "decision_log", "task_state", "work_log")
FIELDS = ("title", "description", "doc_type", "status", "created", "updated", "tags", "audience", "related")


class MetadataTests(unittest.TestCase):
    def test_public_defaults(self):
        self.assertEqual(m.DOCS_DIR, Path("docs"))
        self.assertEqual(m.resolve_root(), Path.cwd())
        self.assertEqual(m.resolve_root("/tmp/foo"), Path("/tmp/foo"))
        self.assertEqual(m.MEMORY_FILES, FILES)
        self.assertEqual(m.ALLOWED_DOC_TYPES, TYPES)
        self.assertEqual(m.REQUIRED_FIELDS, FIELDS)
        self.assertTrue({"active", "stable"} <= set(m.ALLOWED_STATUSES))
        for filename, doc_type in zip(FILES, TYPES):
            with self.subTest(filename=filename):
                defaults = m.expected_metadata(filename)
                self.assertEqual(defaults["doc_type"], doc_type)
                self.assertEqual(defaults["status"], "stable" if doc_type == "context" else "active")
                if filename == "TASKS.md":
                    self.assertEqual(defaults["title"], "Current Tasks")
                for field in ("created", "updated"):
                    self.assertEqual(defaults[field], date.today().isoformat())
                for field in ("tags", "audience", "related"):
                    self.assertIsInstance(defaults[field], list)
                self.assertEqual(m.repair_metadata({}, filename), (defaults, True))
                self.assertEqual(m.validate_metadata(defaults, filename), [])
                body = m.default_body(filename)
                self.assertTrue(body.startswith("#") and body.endswith("\n"))

    def test_frontmatter_envelope_and_supported_forms(self):
        for text in ("# Hello\n\nSome content.\n", "---not-frontmatter\ntitle: Keep me\n---\n# Body\n"):
            self.assertEqual(m.parse_frontmatter(text), ({}, text, False))
            updated, status = m.ensure_frontmatter(text, "TASKS.md")
            self.assertEqual(status, "added")
            self.assertTrue(updated.endswith(text))
        for header, data in (
            ("", {}),
            ("title: Test\ndoc_type: context\n", {"title": "Test", "doc_type": "context"}),
            ("# comment\ntitle: Test\n", {"title": "Test"}),
            ("tags:\n  - a\n  - b\n", {"tags": ["a", "b"]}),
            ("title: 'My Project'\n", {"title": "My Project"}),
            ('title: "My Project"\n', {"title": "My Project"}),
        ):
            with self.subTest(header=header):
                self.assertEqual(m.parse_frontmatter(f"---\n{header}---\n# Body\n"), (data, "# Body\n", True))

    def test_invalid_transitions(self):
        for block, message in (
            ("title: first\ntitle: second", "Duplicate.*title"),
            ("title:\n  - first\ntitle: second", "Duplicate.*title"),
            ("title: first\n  - item", "list.*scalar"),
            ("  - orphan", "list"),
            ("tags:\n  - one\n    - two", "nested"),
            ("title: x\nnot valid yaml", "unrecognized top-level"),
            ("owner: {name: test}", "Unsupported YAML"),
            ("complex:\n  child: true", "Unsupported nested"),
        ):
            with self.subTest(block=block), self.assertRaisesRegex(ValueError, message):
                m.parse_frontmatter(f"---\n{block}\n---\n")
        with self.assertRaisesRegex(ValueError, "closing delimiter"):
            m.parse_frontmatter("---\ntitle: Keep me\n# Body\n")

    def test_render_order_and_repair_fixed_point(self):
        for filename in FILES:
            valid = m.expected_metadata(filename)
            valid.update(title="My Custom Title", tags=["a", "b"], updated="2020-01-01")
            valid = {"custom_field": "custom_value", **valid}
            rendered = m.render_frontmatter(valid)
            keys = [line.split(":")[0] for line in rendered.splitlines() if not line.startswith(" ")]
            self.assertEqual(keys, [*FIELDS, "custom_field"])
            self.assertIn("tags:\n  - a\n  - b\n", rendered)
            self.assertTrue(rendered.endswith("custom_field: custom_value\n"))
            text = f"---\n{rendered}---\n\n# Body\n"
            self.assertEqual(m.ensure_frontmatter(text, filename), (text, "unchanged"))
            self.assertEqual(m.repair_metadata(valid, filename), (valid, False))
            touched, changed = m.repair_metadata(valid, filename, touch=True)
            self.assertTrue(changed)
            self.assertEqual(touched, {**valid, "updated": date.today().isoformat()})

    def test_field_errors_and_repair(self):
        for filename, doc_type in zip(FILES, TYPES):
            valid = m.expected_metadata(filename)
            valid["updated"] = "2020-01-01"
            for field, bad, message in (
                ("doc_type", "invalid", "Invalid doc_type"),
                ("doc_type", next(t for t in TYPES if t != doc_type), f"expected {doc_type}"),
                ("status", "unknown", "Invalid status"),
                ("audience", ["agent", "robot"], "Invalid audience value"),
                ("created", "June 13", "Invalid date format"),
                ("created", "2026-02-31", "Invalid date format"),
                *((k, "scalar", f"{k} must be a list") for k in ("tags", "audience", "related")),
            ):
                with self.subTest(filename=filename, field=field, bad=bad):
                    broken = {**valid, field: bad}
                    self.assertIn(message, "\n".join(m.validate_metadata(broken, filename)))
                    repaired, changed = m.repair_metadata(broken, filename)
                    self.assertTrue(changed)
                    self.assertEqual(repaired, m.expected_metadata(filename))
            for field in FIELDS:
                broken = valid.copy()
                del broken[field]
                self.assertIn(f"Missing required field: {field}", m.validate_metadata(broken))
            self.assertEqual(m.validate_metadata({**valid, "created": "2024-02-29"}, filename), [])
            self.assertEqual(m.validate_metadata({**valid, "doc_type": "context"}, "NOTES.md"), [])
            text, status = m.ensure_frontmatter("---\ntitle: Wrong\ndoc_type: bad\n---\n# Body\n", filename)
            self.assertEqual((status, m.parse_frontmatter(text)[0]["doc_type"]), ("updated", doc_type))
