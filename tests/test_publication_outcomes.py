"""Check how setup and repair report saved files with cleanup failures."""

import errno
from itertools import product
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cli_support import invoke
from metadata import MEMORY_FILES, parse_frontmatter, validate_metadata
from path_safety import PublishedCleanupError
from setup_project_memory import migrate_legacy_files


class PublicationOutcomeTests(unittest.TestCase):
    def assert_valid(self, path: Path) -> None:
        values, _, had_frontmatter = parse_frontmatter(path.read_text(encoding="utf-8"))
        self.assertTrue(had_frontmatter)
        self.assertEqual(validate_metadata(values, path.name), [])

    def test_commands_report_published_destinations_when_cleanup_fails(self) -> None:
        for script, filename in product(("repair_metadata.py", "setup_project_memory.py"), MEMORY_FILES):
            with self.subTest(script=script, filename=filename), TemporaryDirectory() as tmp:
                real_unlink = os.unlink

                def unlink(path, *args, **kwargs):
                    if str(path).startswith(f".{filename}."):
                        raise PermissionError(errno.EACCES, "injected temporary-file cleanup denial")
                    return real_unlink(path, *args, **kwargs)

                with patch.object(os, "unlink", side_effect=unlink):
                    result = invoke(script, cwd=tmp)
                self.assertEqual(result.returncode, 1)
                label = "PUBLISHED:" if script == "repair_metadata.py" else "Published"
                self.assertIn(f"{label} docs/{filename}", result.stdout + result.stderr)
                self.assertIn("cleanup failed", result.stdout + result.stderr)
                self.assertNotIn(f"SKIPPED: docs/{filename}", result.stdout)
                names = MEMORY_FILES if script == "repair_metadata.py" else (filename,)
                for name in names:
                    self.assert_valid(Path(tmp, "docs", name))

    def test_migration_keeps_legacy_source_after_published_cleanup_failure(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "TASKS.md"
            body = "# Synthetic legacy body\n"
            source.write_text(body, encoding="utf-8")
            with patch.object(os, "unlink", side_effect=PermissionError(errno.EACCES, "cleanup denied")):
                with self.assertRaises(PublishedCleanupError) as raised:
                    migrate_legacy_files(root)
            self.assertEqual(source.read_text(encoding="utf-8"), body)
            destination = root / "docs" / source.name
            self.assertIn(body, destination.read_text(encoding="utf-8"))
            self.assertTrue(destination.samefile(destination.parent / raised.exception.temporary_name))
            self.assert_valid(destination)

    @unittest.skipUnless(sys.platform == "darwin", "requires native Darwin deny-delete ACLs")
    def test_native_deny_delete_acl_reports_published_files(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            subprocess.run(["chmod", "+a", "everyone deny delete,file_inherit", str(docs)], check=True)
            try:
                result = invoke("repair_metadata.py", cwd=root)
                self.assertEqual(result.returncode, 1)
                self.assertNotIn("SKIPPED:", result.stdout)
                self.assertEqual(result.stdout.count("PUBLISHED:"), len(MEMORY_FILES))
                for filename in MEMORY_FILES:
                    self.assert_valid(docs / filename)
            finally:
                for path in (docs, *docs.iterdir()):
                    subprocess.run(["chmod", "-N", str(path)], check=True)
