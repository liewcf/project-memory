"""Failure and publication properties for descriptor-relative writes."""

from contextlib import contextmanager, nullcontext
import errno
from itertools import product
import os
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "project-memory/scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import path_safety


@contextmanager
def project_file():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with path_safety.open_project_directory(root, Path(".")) as fd:
            yield root / "TASKS.md", fd


def write(target, fd, text="replacement", *, create=False, version=None):
    path_safety.write_text_at(fd, target.name, target.name, text, create=create, expected_version=version)


def read(target, fd):
    return path_safety.read_text_with_version_at(fd, target.name, target.name)


def mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def intercept_io(method, effect):
    fdopen = os.fdopen

    @contextmanager
    def wrapped(*args, **kwargs):
        with fdopen(*args, **kwargs) as handle:
            stream = Mock(wraps=handle)
            getattr(stream, method).side_effect = lambda *values: effect(handle, *values)
            yield stream

    return patch.object(os, "fdopen", wrapped)


@unittest.skipUnless(path_safety.descriptor_safety_supported(), "requires descriptor-relative writes")
class AtomicWriteTests(unittest.TestCase):
    def test_read_refuses_a_file_changed_during_read(self) -> None:
        with project_file() as (target, fd):
            target.write_text("original")

            def read_and_edit(handle):
                result = handle.read()
                target.write_text("concurrent longer edit")
                return result

            with intercept_io("read", read_and_edit):
                with self.assertRaisesRegex(path_safety.UnsafeProjectPath, "changed during read"):
                    read(target, fd)
            self.assertEqual(target.read_text(), "concurrent longer edit")

    @unittest.skipUnless(sys.platform in {"darwin", "linux"}, "requires native metadata copying")
    def test_replacement_rejects_detected_version_changes(self) -> None:
        phases = ("since read", "during write", "during write without read version")
        for phase, change in product(phases, ("contents", "mode", "inode")):
            with self.subTest(phase=phase, change=change), project_file() as (target, fd):
                during_write = phase.startswith("during")
                message = "changed during write" if during_write else "changed since read"
                target.write_bytes(b"original")
                target.chmod(0o600)
                _, version = read(target, fd)
                real_sync = os.fsync

                def mutate():
                    if change == "contents":
                        target.write_bytes(b"modified")  # Same byte count.
                    elif change == "mode":
                        target.chmod(0o640)
                    else:
                        other = target.with_suffix(".edited")
                        other.write_bytes(b"original")
                        other.chmod(0o600)
                        other.replace(target)

                def sync_and_mutate(staged_fd):
                    real_sync(staged_fd)
                    mutate()

                if not during_write:
                    mutate()
                if phase.endswith("without read version"):
                    version = None
                with patch.object(os, "fsync", side_effect=sync_and_mutate) as sync:
                    with self.assertRaisesRegex(path_safety.UnsafeProjectPath, message):
                        write(target, fd, version=version)
                self.assertEqual(sync.call_count, int(during_write))
                self.assertEqual(target.read_bytes(), b"modified" if change == "contents" else b"original")
                self.assertEqual(mode(target), 0o640 if change == "mode" else 0o600)
                self.assertEqual(list(target.parent.iterdir()), [target])

    @unittest.skipUnless(sys.platform in {"darwin", "linux"}, "requires native metadata copying")
    def test_prepublication_failures_keep_the_previous_destination(self) -> None:
        error = OSError(errno.EIO, "injected publication failure")
        cleanup_error = PermissionError(errno.EACCES, "cleanup denied")

        def write_prefix(handle, text):
            handle.write(text[:3])
            handle.flush()
            raise error

        for create, fail_at, cleanup_fails in product((False, True), ("write", "metadata", "sync", "publish"), (False, True)):
            if create and fail_at == "metadata":
                continue
            with self.subTest(create=create, failure=fail_at, cleanup=cleanup_fails), project_file() as (target, fd):
                if not create:
                    target.write_bytes(b"original")
                    target.chmod(0o640)
                    before = target.stat()
                faults = {
                    "write": intercept_io("write", write_prefix),
                    "metadata": patch.object(path_safety, "copy_file_metadata", side_effect=error),
                    "sync": patch.object(os, "fsync", side_effect=error),
                    "publish": patch.object(os, "link" if create else "rename", side_effect=error),
                }
                cleanup = patch.object(os, "unlink", side_effect=cleanup_error) if cleanup_fails else nullcontext()
                with faults[fail_at], cleanup, self.assertRaises(OSError) as raised:
                    write(target, fd, create=create)
                self.assertIs(raised.exception, cleanup_error if cleanup_fails else error)
                self.assertEqual(len(list(target.parent.glob(".*.tmp"))), int(cleanup_fails))
                if create:
                    self.assertFalse(target.exists())
                else:
                    self.assertEqual(target.read_bytes(), b"original")
                    after = target.stat()
                    self.assertEqual((after.st_ino, after.st_mode), (before.st_ino, before.st_mode))

    def test_creation_preserves_occupied_destinations_at_link_time(self) -> None:
        for timing, kind in product(("before staging", "at link"), ("regular", "directory", "symlink")):
            with self.subTest(timing=timing, kind=kind), project_file() as (target, fd):
                other = target.with_suffix(".outside")
                other.write_bytes(b"original")
                real_link = os.link

                def occupy_destination():
                    if kind == "regular":
                        target.write_bytes(b"existing")
                    elif kind == "directory":
                        target.mkdir()
                    else:
                        target.symlink_to(other)

                def link(*args, **kwargs):
                    if timing == "at link":
                        occupy_destination()
                    return real_link(*args, **kwargs)

                if timing == "before staging":
                    occupy_destination()
                with patch.object(os, "link", side_effect=link), self.assertRaises(path_safety.UnsafeProjectPath):
                    write(target, fd, create=True)
                if kind == "regular":
                    self.assertEqual(target.read_bytes(), b"existing")
                elif kind == "directory":
                    self.assertTrue(target.is_dir())
                else:
                    self.assertEqual(target.readlink(), other)
                self.assertEqual(other.read_bytes(), b"original")
                self.assertEqual(set(target.parent.iterdir()), {other, target})

    def test_link_cleanup_failure_keeps_a_complete_published_inode(self) -> None:
        for payload, error_number in product(("", "new value\n", "unicode 🧪"), (None, errno.EACCES)):
            with self.subTest(payload=payload, errno=error_number), project_file() as (target, fd):
                denial = OSError("cleanup denied") if error_number is None else OSError(error_number, "cleanup denied")
                with patch.object(os, "unlink", side_effect=denial), self.assertRaises(path_safety.PublishedCleanupError) as raised:
                    write(target, fd, payload, create=True)
                error = raised.exception
                staged = target.parent / error.temporary_name
                self.assertEqual(error.errno, error_number)
                self.assertIs(error.cleanup_error, denial)
                self.assertEqual(error.relative_path, target.name)
                self.assertEqual(set(target.parent.iterdir()), {target, staged})
                self.assertTrue(target.samefile(staged))
                self.assertEqual(target.read_text(encoding="utf-8"), payload)

    def test_missing_safety_primitives_fail_before_creating_files(self) -> None:
        with project_file() as (target, fd):
            with patch.object(path_safety, "descriptor_safety_supported", return_value=False):
                with self.assertRaisesRegex(path_safety.UnsafeProjectPath, "unavailable"):
                    write(target, fd, create=True)
            self.assertEqual(list(target.parent.iterdir()), [])

    def test_replacement_requires_an_existing_regular_file(self) -> None:
        with project_file() as (target, fd):
            with self.assertRaises(FileNotFoundError):
                write(target, fd)
            self.assertEqual(list(target.parent.iterdir()), [])
            other = target.with_suffix(".outside")
            other.write_bytes(b"original")
            target.symlink_to(other)
            with self.assertRaises(path_safety.UnsafeProjectPath):
                write(target, fd)
            self.assertEqual(target.readlink(), other)
            self.assertEqual(other.read_bytes(), b"original")
            self.assertEqual(set(target.parent.iterdir()), {other, target})
