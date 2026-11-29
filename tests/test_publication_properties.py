"""Generated cases for metadata repair invariants."""

from itertools import combinations, product
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "project-memory" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from metadata_defaults import ALLOWED_DOC_TYPES, MEMORY_FILES, expected_metadata
from metadata_frontmatter import parse_frontmatter, render_frontmatter
from metadata_repair import ensure_frontmatter, repair_metadata
from metadata_validation import validate_metadata


class RepairProperties(unittest.TestCase):
    def test_repair_projects_supported_metadata_onto_a_fixed_point(self) -> None:
        today = "2026-11-29"
        old_date = "2000-02-29"
        body = "\n# Progress café 🧪\n\n---\nFinal line."
        with patch("metadata_repair.today", return_value=today):
            for filename in MEMORY_FILES:
                defaults = expected_metadata(filename)
                valid = {
                    **defaults,
                    "title": "Custom: title",
                    "description": "Progress café",
                    "status": "archived",
                    "created": old_date,
                    "updated": old_date,
                    "tags": ["tag"],
                    "audience": ["developer"],
                    "related": ["custom.md"],
                    "extension": "# literal",
                }
                invalid = {
                    "title": None,
                    "description": None,
                    "doc_type": next(kind for kind in ALLOWED_DOC_TYPES if kind != valid["doc_type"]),
                    "status": "retired",
                    "created": "2001-02-29",
                    "updated": "2000-13-01",
                    "tags": "tag",
                    "audience": ["developer", "guest"],
                    "related": "custom.md",
                }
                # Cover each subset of independent repairs and both date policies.
                for count in range(len(invalid) + 1):
                    for fields, touch in product(combinations(invalid, count), (False, True)):
                        data = {**valid, **{field: invalid[field] for field in fields}}
                        expected = {**valid, **{field: defaults[field] for field in fields}}
                        if "created" in fields:
                            expected["created"] = today
                        if fields or touch:
                            expected["updated"] = today

                        repaired, changed = repair_metadata(data, filename, touch=touch)
                        case = (filename, fields, touch)
                        self.assertEqual(repaired, expected, case)
                        self.assertEqual(changed, bool(fields) or touch, case)
                        self.assertEqual(validate_metadata(repaired, filename), [], case)
                        self.assertEqual(repair_metadata(repaired, filename, touch=touch), (repaired, False), case)
                        self.assertTrue(all(data[field] == invalid[field] for field in fields), case)

                        original = f"---\n{render_frontmatter(data)}---\n{body}"
                        result, status = ensure_frontmatter(original, filename, touch=touch)
                        self.assertEqual(status, "updated" if changed else "unchanged", case)
                        self.assertEqual(parse_frontmatter(result), (expected, body, True), case)
                        self.assertEqual(ensure_frontmatter(result, filename, touch=touch), (result, "unchanged"), case)
