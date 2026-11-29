"""Generated properties for setup planning, migration, and instruction files."""

from contextlib import redirect_stdout
import io
from itertools import product
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "project-memory" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import setup_project_memory as setup


def snapshot(root):
    return {
        path.relative_to(root): (path.lstat().st_ino, path.lstat().st_mode, path.lstat().st_mtime_ns,
                                path.read_bytes() if path.is_file() else None)
        for path in root.rglob("*")
    }


def run_setup(root, *args):
    output = io.StringIO()
    with mock.patch.object(Path, "cwd", return_value=root), redirect_stdout(output):
        if setup.main(list(args)) != 0:
            raise AssertionError(output.getvalue())
    return output.getvalue().splitlines()[2:]


class SetupProperties(unittest.TestCase):
    def test_requirement_scan_matches_full_markdown_inspection(self):
        surroundings = (
            "", "# Local guidance\n\nKeep the user's bytes.  \n", "Unmatched `, ``, and ~ runs\n",
            "\tIndented `example\n    <!-- project-memory:begin v9 -->\n",
            "A `multiline\nexample` finishes here.\n", "<!-- unclosed\n", "```md\n", "~~~\n",
            "Project\tMemory Requirement\n===========================\n", "<!-- -->\n",
            "## ProjecT  MEMORY\u00a0Requirement ###\n", "A # heading ends without a newline",
            "## Project<!-- note -->Memory Requirement\n", "A non-ASCII separator\u2028",
        )
        blocks = (
            "", setup.AGENTS_REQUIREMENT, setup.AGENTS_REQUIREMENT.rstrip("\n"),
            setup.AGENTS_REQUIREMENT.replace(" v1 ", " v9 "), *setup.LEGACY_REQUIREMENTS,
        )

        def outcome(text):
            try:
                return setup.requirement_change(text)
            except setup.UnsafeProjectPath as exc:
                return type(exc), str(exc)

        for case in product(surroundings, blocks, surroundings, ("\n", "\r\n")):
            prefix, block, suffix, newline = case
            text = (prefix + block + suffix).replace("\n", newline)
            with self.subTest(case=case):
                actual = outcome(text)
                with mock.patch.object(setup, "needs_requirement_scan", return_value=True):
                    self.assertEqual(actual, outcome(text))

    def test_preview_apply_and_repeat_preserve_all_memory_location_combinations(self):
        states = ((False, False), (True, False), (False, True), (True, True))
        for file_states in product(states, repeat=len(setup.MEMORY_FILES)):
            with self.subTest(file_states=file_states), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                docs = root / "docs"
                for filename, (legacy, current) in zip(setup.MEMORY_FILES, file_states):
                    if legacy:
                        (root / filename).write_bytes(f"# Legacy {filename}\n".encode())
                    if current:
                        docs.mkdir(exist_ok=True)
                        (docs / filename).write_bytes(f"# Docs {filename}\n".encode())
                before = snapshot(root)
                preview = run_setup(root, "--dry-run")
                self.assertEqual(snapshot(root), before)
                self.assertEqual(run_setup(root), preview)
                applied = snapshot(root)
                run_setup(root)
                self.assertEqual(snapshot(root), applied)

                for filename, (legacy, current) in zip(setup.MEMORY_FILES, file_states):
                    destination = Path("docs") / filename
                    source = Path(filename)
                    self.assertIn(destination, applied)
                    self.assertEqual(source in applied, legacy and current)
                    if current:
                        self.assertEqual(applied[destination], before[destination])
                    elif legacy:
                        content = applied[destination][-1]
                        metadata, body, had_frontmatter = setup.parse_frontmatter(content.decode("utf-8"))
                        self.assertTrue(had_frontmatter)
                        self.assertEqual(metadata["doc_type"], setup.expected_metadata(filename)["doc_type"])
                        self.assertEqual(body.lstrip("\n").encode("utf-8"), before[source][-1])
                    if legacy and current:
                        self.assertEqual(applied[source], before[source])

    def test_refuses_unsafe_setup_paths_before_any_publication(self):
        relatives = (Path("AGENTS.md"), Path("docs"), *(Path(name) for name in setup.MEMORY_FILES),
                     *(Path("docs") / name for name in setup.MEMORY_FILES))
        for relative, target_kind in product(relatives, ("file", "directory", "missing")):
            with self.subTest(relative=relative, target_kind=target_kind), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                target = root / "target"
                target_file = target
                if target_kind == "directory":
                    target.mkdir()
                    target_file = target / "sentinel"
                if target_kind != "missing":
                    target_file.write_bytes(b"outside memory paths")
                path = root / relative
                path.parent.mkdir(exist_ok=True)
                path.symlink_to(target, target_is_directory=target_kind == "directory")
                before = sorted(root.rglob("*"))
                for args in (("--dry-run",), ()):
                    with self.assertRaisesRegex(setup.UnsafeProjectPath, "symlinked"):
                        run_setup(root, *args)
                    self.assertEqual(sorted(root.rglob("*")), before)
                    self.assertEqual(path.readlink(), target)
                    if target_kind != "missing":
                        self.assertEqual(target_file.read_bytes(), b"outside memory paths")

    def test_migration_failures_preserve_recoverable_copies(self):
        for filename, stage in product(setup.MEMORY_FILES, ("publish", "remove", "source changed")):
            with self.subTest(filename=filename, stage=stage), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                source = root / filename
                destination = root / "docs" / filename
                source.write_bytes(b"# Old body\n")
                changes = setup.plan_memory_files(root)
                if stage == "source changed":
                    source.write_bytes(b"# New body\n")
                    with self.assertRaisesRegex(setup.UnsafeProjectPath, "changed before migration"):
                        setup.migrate_legacy_files(root, changes)
                    self.assertEqual(source.read_bytes(), b"# New body\n")
                    self.assertFalse(destination.exists())
                    continue

                owner, operation = (setup, "write_text_at") if stage == "publish" else (os, "unlink")
                original = getattr(owner, operation)

                def fail(name, *args, **kwargs):
                    # Only fail removal of the source entry, leaving staging cleanup alone.
                    if stage == "publish" or name == filename:
                        raise PermissionError("injected migration failure")
                    return original(name, *args, **kwargs)

                with mock.patch.object(owner, operation, side_effect=fail):
                    with self.assertRaisesRegex(PermissionError, "injected migration failure"):
                        setup.migrate_legacy_files(root, changes)
                self.assertEqual(source.read_bytes(), b"# Old body\n")
                if stage == "remove":
                    self.assertTrue(destination.read_bytes().endswith(source.read_bytes()))
                else:
                    self.assertFalse(destination.exists())

    def test_malformed_legacy_frontmatter_stops_setup_before_publication(self):
        malformed_headers = (
            "title: Missing closing delimiter\n",
            "title: Unsupported syntax\nmapping without colon\n---\n",
            "title: Repeated key\ntitle: Duplicate\n---\n",
        )
        for filename, header in product(setup.MEMORY_FILES, malformed_headers):
            with self.subTest(filename=filename, header=header), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                (root / filename).write_text(f"---\n{header}# Body\n", encoding="utf-8")
                before = snapshot(root)
                for args in (("--dry-run",), ()):
                    with self.assertRaises(ValueError):
                        run_setup(root, *args)
                    self.assertEqual(snapshot(root), before)

    def test_dated_setup_templates_use_the_frontmatter_date(self):
        for filename, date in product(("DECISIONS.md", "CHANGELOG_WORK.md"),
                                      ("2000-02-29", "2026-12-31", "2027-01-01")):
            with self.subTest(filename=filename, date=date):
                metadata = {**setup.expected_metadata(filename), "created": date, "updated": date}
                with mock.patch.object(setup, "expected_metadata", return_value=metadata):
                    parsed, body, had_frontmatter = setup.parse_frontmatter(setup.template_for(filename))
                self.assertTrue(had_frontmatter)
                self.assertEqual(parsed["created"], date)
                self.assertIn(f"\n## {date}\n", body)

    def test_bridge_imports_have_matching_preview_and_apply(self):
        imports = (
            ("docs/../AGENTS.md", True, True),
            ("docs/../docs/../AGENTS.md", False, True),
            ("alias/../alias/../AGENTS.md", True, True),
            ("alias/../alias/../AGENTS.md", False, True),
            ("docs/missing/../../AGENTS.md", False, False),
            ("missing/../docs/../AGENTS.md", False, False),
            ("missing/../AGENTS.md", False, False),
        )
        for (target, docs_exists, resolves), nested, duplicate in product(imports, (False, True), (False, True)):
            with self.subTest(target=target, nested=nested, duplicate=duplicate), \
                 tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                if docs_exists:
                    (root / "docs").mkdir()
                if target.startswith("alias/"):
                    (root / "alias").symlink_to("docs")
                bridge = root / (".claude/CLAUDE.md" if nested else "CLAUDE.md")
                bridge.parent.mkdir(exist_ok=True)
                direct = "@../AGENTS.md" if nested else "@AGENTS.md"
                original = "@" + ("../" if nested else "") + target + "\n"
                if duplicate:
                    original += direct + "\n"
                bridge.write_text(original, encoding="utf-8")
                before = snapshot(root)

                if resolves and duplicate:
                    for args in (("--dry-run",), ()):
                        with self.assertRaisesRegex(setup.UnsafeProjectPath, "duplicate imports"):
                            run_setup(root, "--agents=claude-code", *args)
                        self.assertEqual(snapshot(root), before)
                    continue

                preview = run_setup(root, "--agents=claude-code", "--dry-run")
                self.assertEqual(snapshot(root), before)
                self.assertEqual(run_setup(root, "--agents=claude-code"), preview)
                expected = original if resolves or duplicate else original + f"\n{direct}\n"
                self.assertEqual(bridge.read_text(encoding="utf-8"), expected)
                self.assertTrue(any(line.startswith("Unchanged: AGENTS.md, ")
                                    for line in run_setup(root, "--agents=claude-code")))

    def bridge_outcomes(self, original):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            bridge = root / "CLAUDE.md"
            bridge.write_text(original, encoding="utf-8")

            def attempt(*args):
                try:
                    return run_setup(root, "--agents=claude-code", *args), None
                except setup.UnsafeProjectPath as exc:
                    return None, str(exc)

            before = snapshot(root)
            preview, preview_error = attempt("--dry-run")
            self.assertEqual(snapshot(root), before)
            applied, apply_error = attempt()
            after = snapshot(root)
            return {
                "preview": preview, "preview_error": preview_error, "apply": applied,
                "apply_error": apply_error, "created": sorted(str(path) for path in after.keys() - before.keys()),
                "bridge_contents": bridge.read_text(encoding="utf-8"),
            }

    def test_docs_creation_does_not_invalidate_a_successful_bridge_preview(self):
        original = "@docs/../AGENTS.md\n"
        observed = self.bridge_outcomes(original)
        self.assertIsNone(observed["preview_error"], observed)
        self.assertIsNone(observed["apply_error"], observed)
        self.assertEqual(observed["apply"], observed["preview"], observed)
        self.assertEqual(observed["bridge_contents"], original, observed)

    def test_docs_creation_cannot_activate_a_duplicate_bridge_after_preflight(self):
        original = "@AGENTS.md\n@docs/../AGENTS.md\n"
        observed = self.bridge_outcomes(original)
        self.assertIn("duplicate imports", observed["preview_error"] or "", observed)
        self.assertEqual(observed["apply_error"], observed["preview_error"], observed)
        self.assertEqual(observed["created"], [], observed)
        self.assertEqual(observed["bridge_contents"], original, observed)


if __name__ == "__main__":
    unittest.main()
