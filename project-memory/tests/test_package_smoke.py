"""Package-local smoke tests for bundled project-memory scripts."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from metadata import repair_metadata


class PackageSmokeTests(unittest.TestCase):
    def test_metadata_module_repairs_missing_required_fields(self) -> None:
        repaired, changed = repair_metadata({}, "TASKS.md")

        self.assertTrue(changed)
        self.assertEqual(repaired["doc_type"], "task_state")
        self.assertEqual(repaired["status"], "active")
        self.assertIn("agent", repaired["audience"])


if __name__ == "__main__":
    unittest.main()
