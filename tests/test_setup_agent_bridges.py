"""Public CLI coverage for optional project-local agent instructions."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "project-memory/scripts/setup_project_memory.py"


class SetupAgentBridgesTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def run_setup(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], cwd=self.root, capture_output=True, text=True,
        )

    def test_creates_bridge_only_on_apply_and_keeps_it_on_repeat(self):
        options = ("--agents", "codex,claude-code,opencode")
        preview = self.run_setup("--dry-run", *options)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn("CLAUDE.md", preview.stdout)
        self.assertEqual(list(self.root.iterdir()), [])

        apply = self.run_setup(*options)
        self.assertEqual(apply.returncode, 0, apply.stderr)
        self.assertEqual(preview.stdout.splitlines()[2:], apply.stdout.splitlines()[2:])
        bridge = self.root / "CLAUDE.md"
        self.assertEqual(bridge.read_text(), "@AGENTS.md\n")
        self.assertTrue((bridge.parent / bridge.read_text().strip()[1:]).is_file())

        before = bridge.stat().st_mtime_ns
        repeat = self.run_setup(*options)
        self.assertEqual(repeat.returncode, 0, repeat.stderr)
        self.assertIn("Unchanged: AGENTS.md, CLAUDE.md", repeat.stdout)
        self.assertEqual(bridge.stat().st_mtime_ns, before)

    def test_existing_root_and_nested_entry_points_keep_custom_bytes(self):
        for relative, expected_import in (
            ("CLAUDE.md", "@AGENTS.md"),
            (".claude/CLAUDE.md", "@../AGENTS.md"),
        ):
            with self.subTest(relative=relative):
                bridge = self.root / relative
                bridge.parent.mkdir(exist_ok=True)
                original = b"# Custom guidance  \r\n\r\n```md\r\n" + expected_import.encode() + b"\r\n```\r\n"
                bridge.write_bytes(original)
                result = self.run_setup("--agents=claude-code")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"Updated: {relative}", result.stdout)
                self.assertEqual(bridge.read_bytes(), original + b"\r\n" + expected_import.encode() + b"\r\n")
                self.assertEqual((bridge.parent / expected_import[1:]).resolve(), self.root.resolve() / "AGENTS.md")
                bridge.unlink()

    def test_reuses_valid_import_but_not_code_spans_or_comments(self):
        bridge = self.root / "CLAUDE.md"
        original = (
            '# Notes\n\n``example @AGENTS.md``\n<!-- @AGENTS.md -->\n'
            'Use @./AGENTS.md for shared guidance.\n'
        )
        bridge.write_text(original)
        result = self.run_setup("--agents=claude-code")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Unchanged: CLAUDE.md", result.stdout)
        self.assertEqual(bridge.read_text(), original)

    def test_multiline_code_examples_do_not_count_as_imports(self):
        bridge = self.root / "CLAUDE.md"
        original = (
            b"Example: ``type a single ` here\r\n@AGENTS.md\r\nthen close``.\r\n"
            b"\r\n> A quoted `example\r\n> @AGENTS.md\r\n> ends here`.\r\n"
        )
        bridge.write_bytes(original)
        preview = self.run_setup("--dry-run", "--agents=claude-code")
        self.assertIn("Updated: CLAUDE.md", preview.stdout)
        self.assertEqual(bridge.read_bytes(), original)
        result = self.run_setup("--agents=claude-code")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(bridge.read_bytes(), original + b"\r\n@AGENTS.md\r\n")
        self.assertIn("Unchanged: AGENTS.md, CLAUDE.md", self.run_setup("--agents=claude-code").stdout)

    def test_unmatched_ticks_and_real_comments_do_not_hide_imports(self):
        bridge = self.root / "CLAUDE.md"
        original = "A stray `tick\n@AGENTS.md\n\nAnother paragraph with a `tick\n<!-- ` -->\n"
        bridge.write_text(original)
        result = self.run_setup("--agents=claude-code")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(bridge.read_text(), original)

    def test_ambiguous_entry_points_and_overrides_stop_before_writes(self):
        root_bridge = self.root / "CLAUDE.md"
        root_bridge.write_text("Root custom rules\n")
        nested = self.root / ".claude/CLAUDE.md"
        nested.parent.mkdir()
        nested.write_text("Nested custom rules\n")
        for args, message in (
            (("--agents=claude-code",), "ambiguous Claude Code entry points"),
            (("--agents=codex",), "AGENTS.override.md shadows"),
        ):
            with self.subTest(args=args):
                (self.root / "AGENTS.override.md").write_text("Codex override\n")
                for flags in (args, (*args, "--dry-run")):
                    result = self.run_setup(*flags)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(message, result.stderr)
                    self.assertFalse((self.root / "docs").exists())
                    self.assertFalse((self.root / "AGENTS.md").exists())
                    self.assertEqual(root_bridge.read_text(), "Root custom rules\n")
                    self.assertEqual(nested.read_text(), "Nested custom rules\n")

    def test_import_with_a_missing_parent_does_not_hide_the_bridge(self):
        bridge = self.root / "CLAUDE.md"
        original = "@missing/../AGENTS.md\n"
        bridge.write_text(original)
        result = self.run_setup("--agents=claude-code")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(bridge.read_text(), original + "\n@AGENTS.md\n")

    def test_unsafe_claude_paths_are_rejected_before_writes(self):
        for relative in ("CLAUDE.md", ".claude"):
            with self.subTest(relative=relative):
                path = self.root / relative
                path.symlink_to("missing")
                result = self.run_setup("--agents=claude-code", "--dry-run")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(relative, result.stderr)
                self.assertFalse((self.root / "docs").exists())
                path.unlink()

    def test_unselected_claude_leaves_its_paths_alone(self):
        bridge = self.root / "CLAUDE.md"
        bridge.symlink_to("missing")
        for args in ((), ("--agents=codex,opencode",)):
            with self.subTest(args=args):
                result = self.run_setup(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("CLAUDE.md", result.stdout)
                self.assertEqual(os.readlink(bridge), "missing")

    def test_invalid_agent_selection_is_rejected_before_writes(self):
        for selection in ("other", "codex,", "codex,codex"):
            with self.subTest(selection=selection):
                result = self.run_setup(f"--agents={selection}")
                self.assertEqual(result.returncode, 2)
                self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
