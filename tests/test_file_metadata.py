"""Filesystem metadata must survive atomic replacement and legacy migration."""

from itertools import product
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "project-memory/scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import path_safety
import setup_project_memory


DARWIN = sys.platform == "darwin"
ATTRIBUTE = "com.example.project-memory-test" if DARWIN else "user.project_memory_test"
ORIGINAL = "# Original body\n"


def metadata(path):
    info = path.stat()
    if DARWIN:
        listing = subprocess.check_output(["ls", "-le", str(path)], text=True)
        acl = listing.splitlines()[1:]
        attribute = bytes.fromhex(subprocess.check_output(["xattr", "-px", ATTRIBUTE, str(path)], text=True))
    else:
        acl = None
        attribute = os.getxattr(path, ATTRIBUTE)
    return info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), acl, attribute


@unittest.skipUnless(sys.platform in {"darwin", "linux"}, "requires supported filesystem metadata APIs")
class MetadataPreservationTests(unittest.TestCase):
    def test_publication_preserves_exact_metadata_and_hard_link_aliases(self) -> None:
        source_acls = (None, "user:daemon deny read", "everyone allow read") if DARWIN else (None,)
        for migrate, mode, source_acl in product((False, True), (0o600, 0o640), source_acls):
            with self.subTest(migration=migrate, mode=oct(mode), acl=source_acl), TemporaryDirectory() as tmp:
                root = Path(tmp)
                if DARWIN:
                    subprocess.run(["chmod", "-N", str(root)], check=True)
                source = root / "TASKS.md"
                source.write_text(ORIGINAL, encoding="utf-8")
                source.chmod(mode)
                alias = root / "alias.md"
                alias.hardlink_to(source)
                target_directory = root / "docs" if migrate else root
                target_directory.mkdir(exist_ok=True)
                attr = b"preserved\x00binary\xff"
                if DARWIN:
                    if source_acl:
                        subprocess.run(["chmod", "+a", source_acl, str(source)], check=True)
                    subprocess.run(["xattr", "-wx", ATTRIBUTE, attr.hex(), str(source)], check=True)
                    subprocess.run(
                        ["chmod", "+a", "everyone allow read,file_inherit,directory_inherit", str(target_directory)],
                        check=True,
                    )
                else:
                    os.setxattr(source, ATTRIBUTE, attr)
                before = metadata(source)
                if DARWIN and source_acl is None:
                    self.assertEqual(before[3], [])

                if migrate:
                    self.assertEqual(setup_project_memory.migrate_legacy_files(root), ([source.name], []))
                    self.assertFalse(source.exists())
                    target = target_directory / source.name
                    self.assertIn(ORIGINAL, target.read_text(encoding="utf-8"))
                else:
                    target = source
                    with path_safety.open_project_directory(root, Path(".")) as fd:
                        text, version = path_safety.read_text_with_version_at(fd, source.name, source.name)
                        self.assertEqual(text, ORIGINAL)
                        path_safety.write_text_at(
                            fd, source.name, source.name, "replacement", create=False, expected_version=version,
                        )
                    self.assertEqual(target.read_text(encoding="utf-8"), "replacement")

                self.assertEqual(metadata(target), before)
                self.assertEqual(metadata(alias), before)
                self.assertEqual(alias.read_text(encoding="utf-8"), ORIGINAL)
                self.assertFalse(target.samefile(alias))
