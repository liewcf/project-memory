#!/usr/bin/env python3
"""Initialize shared project-level memory files.

Run this script from the root of a project folder or repository.
Preview or apply the setup plan from the same preflight checks.
"""

from __future__ import annotations

import argparse
from enum import Enum, auto
import os
from pathlib import Path
import re
import stat
import sys
from typing import NamedTuple

if __name__ == "__main__":
    # Running help or preview must not create cache files alongside the script.
    sys.dont_write_bytecode = True

from instruction_markdown import markdown_lines
from metadata import (
    DOCS_DIR,
    MEMORY_FILES,
    expected_metadata,
    ensure_frontmatter,
    parse_frontmatter,
    render_frontmatter,
)
from metadata_defaults import today
from path_safety import (
    FileVersion,
    PublishedCleanupError,
    UnsafeProjectPath,
    ensure_safe_project_path,
    file_version,
    open_project_directory,
    open_project_file,
    read_text_with_version_at,
    write_project_text,
    write_text_at,
)


class MemoryLocation(Enum):
    ABSENT = auto()
    LEGACY_ONLY = auto()
    DOCS_ONLY = auto()
    CONFLICT = auto()


def memory_location(legacy_path: Path, docs_path: Path) -> MemoryLocation:
    if legacy_path.exists():
        return MemoryLocation.CONFLICT if docs_path.exists() else MemoryLocation.LEGACY_ONLY
    return MemoryLocation.DOCS_ONLY if docs_path.exists() else MemoryLocation.ABSENT


AGENTS_REQUIREMENT_HEADING = "## Project Memory Requirement"
PRIVACY_REQUIREMENT = (
    "Do not store secrets, credentials, API keys, private tokens, database dumps, "
    "or sensitive personal data in project memory."
)
PRE_METADATA_REQUIREMENT = (
    f"{AGENTS_REQUIREMENT_HEADING}\n\n"
    "Keep these project memory files accurate and concise when work changes durable context "
    "in project folders or repositories:\n\n"
    "- `docs/PROJECT_CONTEXT.md` for stable project facts, structure, workflows, resources, and constraints.\n"
    "- `docs/DECISIONS.md` for dated project, product, technical, process, or content decisions and rationale.\n"
    "- `docs/TASKS.md` for current tasks, blockers, and next actions.\n"
    "- `docs/CHANGELOG_WORK.md` for dated notes on changed files, docs, assets, behavior, "
    "deliverables, process, tooling, checks, and verification.\n\n"
    f"{PRIVACY_REQUIREMENT}"
)
METADATA_REQUIREMENT = (
    f"{PRE_METADATA_REQUIREMENT}\n\n"
    "docs/*.md memory files use Project Memory Metadata v1 frontmatter; "
    "preserve it when editing. AGENTS.md stays plain Markdown."
)
LEGACY_REQUIREMENT_LINES = tuple(METADATA_REQUIREMENT.splitlines())
# Earlier setup versions emitted the same repo-level wording with two path layouts.
REPO_REQUIREMENT = (
    f"{AGENTS_REQUIREMENT_HEADING}\n\n"
    "Keep these repo-level memory files accurate and concise when work changes project context:\n\n"
    "- `docs/PROJECT_CONTEXT.md` for stable project facts, architecture, workflows, and constraints.\n"
    "- `docs/DECISIONS.md` for dated technical or product decisions and rationale.\n"
    "- `docs/TASKS.md` for current tasks, blockers, and next actions.\n"
    "- `docs/CHANGELOG_WORK.md` for dated notes on changed files, behavior, docs, config, "
    "dependencies, tooling, tests, and verification.\n\n"
    f"{PRIVACY_REQUIREMENT}\n"
)
BRIEF_REQUIREMENT = f"""{AGENTS_REQUIREMENT_HEADING}

- `PROJECT_CONTEXT.md` for stable project facts.
- `DECISIONS.md` for dated technical or product decisions.
- `TASKS.md` for current tasks.
- `CHANGELOG_WORK.md` for dated notes.
"""
LEGACY_REQUIREMENTS = (
    METADATA_REQUIREMENT,
    PRE_METADATA_REQUIREMENT,
    REPO_REQUIREMENT,
    REPO_REQUIREMENT.replace("`docs/", "`"),
    BRIEF_REQUIREMENT,
    BRIEF_REQUIREMENT.replace("- `", "- `docs/"),
    REPO_REQUIREMENT.replace("docs, config", "docs,\n  config").replace("dumps, or", "dumps,\nor"),
)
BEGIN_REQUIREMENT = "<!-- project-memory:begin v1 -->"
END_REQUIREMENT = "<!-- project-memory:end -->"
STARTUP_GUIDANCE_TEXT = """Before substantive work in a fresh, switched, or context-compacted session,
read applicable instructions, the active sections of `docs/TASKS.md`, and
the overview and constraints in `docs/PROJECT_CONTEXT.md`. Follow relevant
headings and links into decisions and work history as needed. Recheck
drift-prone facts against current project evidence before relying on them.
In a continuing session, reread changed state before relying on it and
reread target files before editing them. Keep trivial edits lightweight."""
STARTUP_GUIDANCE = ("", *STARTUP_GUIDANCE_TEXT.splitlines())
AGENTS_REQUIREMENT = f"""{BEGIN_REQUIREMENT}
{METADATA_REQUIREMENT}

{STARTUP_GUIDANCE_TEXT}
{END_REQUIREMENT}
"""
REQUIREMENT_BLOCKS = (AGENTS_REQUIREMENT, AGENTS_REQUIREMENT.replace("\n", "\r\n"))
POSSIBLE_REQUIREMENT_HEADING = re.compile(r"project\s+memory\s+requirement")


class TextChange(NamedTuple):
    path: Path
    action: str
    content: str | None = None
    version: FileVersion | None = None


def append_markdown(content: str, addition: str) -> str:
    newline = "\r\n" if "\r\n" in content else "\n"
    separator = ""
    if content and not content.endswith(newline * 2):
        separator = newline if content.endswith(newline) else newline * 2
    return content + separator + addition.replace("\n", newline)


def needs_requirement_scan(content: str) -> bool:
    return (
        any(token in content for token in ("<!--", "```", "~~~"))
        or POSSIBLE_REQUIREMENT_HEADING.search(content.casefold()) is not None
    )


def requirement_change(content: str) -> str | None:
    """Return the safe replacement text, or None for the intact current block."""
    if not needs_requirement_scan(content):
        return append_markdown(content, AGENTS_REQUIREMENT)
    # A byte-exact block at the start of a line needs no Markdown scan when
    # its surroundings cannot hide its markers or add a conflicting heading.
    start = content.find(BEGIN_REQUIREMENT)
    if start == 0 or (start > 0 and content[start - 1] == "\n"):
        for block in REQUIREMENT_BLOCKS:
            if content.startswith(block, start) and not (
                needs_requirement_scan(content[:start])
                or needs_requirement_scan(content[start + len(block):])
            ):
                return None

    lines, unfinished = markdown_lines(content)
    headings = []
    markers = []
    for index, line in enumerate(lines):
        if line.marker is not None:
            markers.append(line)
        atx = re.fullmatch(r" {0,3}(#{1,6})(?:[ \t]+(.*))?", line.text)
        if atx:
            title = atx[2] or ""
            title = re.sub(r"[ \t]+#+[ \t]*$", "", title).strip()
            headings.append((line.start, len(atx[1]), title))
        elif index and re.fullmatch(r" {0,3}(=+|-+)[ \t]*", line.text):
            previous = lines[index - 1]
            if previous.end == line.start and previous.text.strip():
                headings.append((previous.start, 1 if line.text.strip()[0] == "=" else 2,
                                 previous.text.strip()))

    required = [heading for heading in headings
                if " ".join(heading[2].casefold().split()) == "project memory requirement"]

    def conflict(reason: str) -> None:
        raise UnsafeProjectPath(f"AGENTS.md: {reason}. Reconcile the memory guidance manually")

    if len(required) > 1:
        conflict("duplicate Project Memory Requirement headings")
    if markers:
        if len(markers) != 2:
            conflict("duplicate or malformed project-memory markers")
        begin, end = markers
        if begin.marker != BEGIN_REQUIREMENT or end.marker != END_REQUIREMENT:
            conflict("malformed markers or unsupported project-memory version")
        block = content[begin.start:end.end].replace("\r\n", "\n")
        if block.rstrip("\n") != AGENTS_REQUIREMENT.rstrip("\n") or not required:
            conflict("edited or malformed generated project-memory block")
        return None

    newline = "\r\n" if "\r\n" in content else "\n"
    if required:
        start, level, _ = required[0]
        end = next((pos for pos, depth, _ in headings
                    if pos > start and depth <= level), len(content))
        section = content[start:end].rstrip("\r\n")
        if section.replace("\r\n", "\n") not in {item.rstrip("\n") for item in LEGACY_REQUIREMENTS}:
            conflict("custom or unrecognized Project Memory Requirement section")
        replacement = AGENTS_REQUIREMENT.rstrip("\n").replace("\n", newline)
        return content[:start] + replacement + content[start + len(section):] + (
            newline if end == len(content) and content.endswith(section) else ""
        )

    if unfinished:
        conflict("unclosed Markdown fence or comment")
    return append_markdown(content, AGENTS_REQUIREMENT)


def template_for(filename: str) -> str:
    if filename == "AGENTS.md":
        return f"# Agent Instructions\n\n{AGENTS_REQUIREMENT}\n"

    metadata = expected_metadata(filename)
    current_date = metadata["created"]
    bodies = {
        "PROJECT_CONTEXT.md": """# Project Context

## Overview

- Project purpose: Unknown.
- Primary users: Unknown.
- Current status: Unknown.

## Project Structure

- Unknown.

## Key Workflows

- Important commands or checks: Unknown.
- Review method: Unknown.
- Acceptance criteria: Unknown.

## Constraints

- Do not assume framework, deployment, package manager, infrastructure, or domain
  details until verified from project evidence.
""",
        "DECISIONS.md": f"""# Decisions

## {current_date}

- Initialized project memory. No major project, product, technical, process, or content decisions recorded yet.
""",
        "TASKS.md": """# Tasks

## Recommended Next Action

- Confirm project purpose, key workflows, review checks, and active priorities.

## Current

- [ ] Confirm project purpose, key workflows, review checks, and active priorities.

## Verification

- No checks recorded. Record the target, result, evidence, and any remaining gap.

## Blockers

- None recorded.

## Done

- None recorded.
""",
        "CHANGELOG_WORK.md": f"""# Work Changelog

## {current_date}

- Initialized project memory files.
""",
    }

    body = bodies[filename]
    fm = render_frontmatter(metadata)
    return f"---\n{fm}---\n\n{body}"


def plan_agents_requirement(root: Path) -> TextChange:
    path = ensure_safe_project_path(root, Path("AGENTS.md"))
    with open_project_directory(root, Path(".")) as directory_fd:
        try:
            content, version = read_text_with_version_at(
                directory_fd, path.name, path.name, preserve_newlines=True,
            )
        except FileNotFoundError:
            return TextChange(path, "created", template_for(path.name))
    updated = requirement_change(content)
    return TextChange(path, "unchanged" if updated is None else "updated", updated, version)


def resolve_import_parent(
    path: Path, planned_docs: Path | None, active_links: frozenset[Path] = frozenset(),
) -> Path:
    try:
        return path.resolve(strict=True)
    except FileNotFoundError as exc:
        if planned_docs is None or exc.filename != str(planned_docs):
            raise

    # Walk the path as if the planned directory existed. Keep other missing
    # components significant, even when the next component is "..".
    directory = Path(path.anchor)
    for part in path.parts[1:]:
        if part == "..":
            directory = directory.parent
            continue
        child = directory / part
        if child == planned_docs:
            directory = child
            continue
        if child.is_symlink():
            if child in active_links:
                raise UnsafeProjectPath(f"Symlink loop in Claude Code import: {child}")
            child = resolve_import_parent(directory / child.readlink(), planned_docs, active_links | {child})
        if child != planned_docs and not stat.S_ISDIR(child.stat().st_mode):
            raise NotADirectoryError(f"Expected a directory in Claude Code import: {child}")
        directory = child
    return directory


def plan_claude_bridge(root: Path, *, planned_docs: Path | None = None) -> TextChange:
    """Select the repository's one shared Claude instruction entry point."""
    claude_dir = ensure_safe_project_path(root, Path(".claude"))
    if claude_dir.exists() and not claude_dir.is_dir():
        raise UnsafeProjectPath(".claude: expected a directory for Claude Code instructions")
    candidates = [
        ensure_safe_project_path(root, Path("CLAUDE.md")),
        ensure_safe_project_path(root, claude_dir / "CLAUDE.md"),
    ]
    present = [path for path in candidates if path.exists()]
    if len(present) > 1:
        raise UnsafeProjectPath(
            "CLAUDE.md and .claude/CLAUDE.md: ambiguous Claude Code entry points. "
            "Reconcile the shared import manually"
        )

    if not present:
        return TextChange(candidates[0], "created", "@AGENTS.md\n")

    path = present[0]
    relative = path.relative_to(root)
    with open_project_directory(root, relative.parent) as directory_fd:
        content, version = read_text_with_version_at(
            directory_fd, path.name, str(relative), preserve_newlines=True,
        )
    lines, unfinished = markdown_lines(content)
    import_count = 0
    for line in lines:
        for target in re.findall(r"(?<![\w\\])@((?:\\ |[^\s`{}<>\"'])+)", line.text):
            target = target.replace("\\ ", " ")
            if target.startswith("~/"):
                target = str(Path.home() / target[2:])
            imported = path.parent / target
            # Only resolve paths that lexically name the shared project file.
            if Path(os.path.abspath(imported)) != root / "AGENTS.md":
                continue
            try:
                parent = resolve_import_parent(imported.parent, planned_docs)
            except FileNotFoundError:
                continue
            if parent / imported.name != root / "AGENTS.md":
                raise UnsafeProjectPath(f"{relative}: unsafe import of AGENTS.md")
            import_count += 1

    if import_count > 1:
        raise UnsafeProjectPath(f"{relative}: duplicate imports of AGENTS.md. Reconcile them manually")
    if import_count:
        return TextChange(path, "unchanged", version=version)
    if unfinished:
        raise UnsafeProjectPath(f"{relative}: unclosed Markdown fence or comment. Reconcile it manually")

    target = os.path.relpath(root / "AGENTS.md", path.parent)
    return TextChange(path, "updated", append_markdown(content, f"@{target}\n"), version)


def parse_agents(value: str) -> tuple[str, ...]:
    agents = tuple(value.split(","))
    supported = {"codex", "claude-code", "opencode"}
    if any(agent not in supported for agent in agents) or len(set(agents)) != len(agents):
        raise argparse.ArgumentTypeError(
            "use a comma-separated list of codex, claude-code, opencode without duplicates"
        )
    return agents


def publish_text_change(root: Path, change: TextChange) -> None:
    if change.content is not None:
        write_project_text(
            root, change.path, change.content, create=change.action == "created",
            expected_version=change.version,
        )


def verify_unchanged_instructions(root: Path, change: TextChange) -> None:
    relative = change.path.relative_to(root)
    with open_project_directory(root, relative.parent) as directory_fd:
        try:
            with open_project_file(directory_fd, relative.name, str(relative)) as fd:
                if file_version(os.fstat(fd)) == change.version:
                    return
        except FileNotFoundError:
            pass
    raise UnsafeProjectPath(f"Project memory file changed since read: {relative}")


class MemoryChange(NamedTuple):
    filename: str
    location: MemoryLocation
    content: str | None = None
    version: FileVersion | None = None


def plan_memory_files(root: Path) -> list[MemoryChange]:
    docs_dir = ensure_safe_project_path(root, DOCS_DIR)
    if docs_dir.exists() and not docs_dir.is_dir():
        raise UnsafeProjectPath("Project memory docs/ path is not a directory")

    changes = []
    with open_project_directory(root, Path(".")) as root_fd:
        for filename in MEMORY_FILES:
            docs_path = ensure_safe_project_path(root, docs_dir / filename)
            legacy_path = ensure_safe_project_path(root, Path(filename))
            if docs_path.exists() and not docs_path.is_file():
                raise UnsafeProjectPath(f"Project memory path is not a file: docs/{filename}")
            if legacy_path.exists() and not legacy_path.is_file():
                raise UnsafeProjectPath(f"Legacy project memory path is not a file: {filename}")
            location = memory_location(legacy_path, docs_path)
            if location is MemoryLocation.LEGACY_ONLY:
                content, version = read_text_with_version_at(root_fd, filename, filename)
                _meta, _body, had_fm = parse_frontmatter(content)
                if not had_fm:
                    content, _ = ensure_frontmatter(content, filename, touch=False)
                changes.append(MemoryChange(filename, location, content, version))
            else:
                changes.append(MemoryChange(filename, location))
    return changes


def migrate_legacy_files(
    root: Path, changes: list[MemoryChange] | None = None,
) -> tuple[list[str], list[str]]:
    """Publish complete docs copies before removing their versioned sources."""
    if changes is None:
        changes = plan_memory_files(root)
    migrations = [change for change in changes if change.location is MemoryLocation.LEGACY_ONLY]
    conflicts = [change.filename for change in changes if change.location is MemoryLocation.CONFLICT]
    if not migrations:
        return [], conflicts

    migrated = []
    with open_project_directory(root, Path(".")) as root_fd:
        with open_project_directory(root, DOCS_DIR, create=True) as docs_fd:
            for filename, _, content, version in migrations:
                assert content is not None and version is not None
                with open_project_file(root_fd, filename, filename) as source_fd:
                    if file_version(os.fstat(source_fd)) != version:
                        raise UnsafeProjectPath(f"Legacy memory file changed before migration: {filename}")
                    write_text_at(
                        docs_fd, filename, f"docs/{filename}", content,
                        create=True, metadata_fd=source_fd,
                    )
                current = os.stat(filename, dir_fd=root_fd, follow_symlinks=False)
                if file_version(current) != version:
                    raise UnsafeProjectPath(f"Legacy memory file changed during migration: {filename}")
                os.unlink(filename, dir_fd=root_fd)
                migrated.append(filename)
    return migrated, conflicts


def create_missing_docs(root: Path, filenames: list[str]) -> None:
    if not filenames:
        return
    with open_project_directory(root, Path(".")) as root_fd:
        with open_project_directory(root, DOCS_DIR, create=True) as docs_fd:
            for filename in filenames:
                try:
                    os.stat(filename, dir_fd=root_fd, follow_symlinks=False)
                except FileNotFoundError:
                    pass
                else:
                    raise UnsafeProjectPath(f"Legacy memory file appeared during setup: {filename}")
                write_text_at(
                    docs_fd, filename, f"docs/{filename}", template_for(filename), create=True,
                )


def print_summary(
    root: Path,
    migrated: list[str],
    legacy_left_in_place: list[str],
    created: list[str],
    updated: list[str],
    existing: list[str],
    unchanged: list[str],
    *,
    dry_run: bool,
) -> None:
    print("Project memory setup summary (dry run)" if dry_run else "Project memory setup summary")
    print(f"Root: {root}")
    if migrated:
        print(f"Migrated from root: {', '.join(migrated)}")
    if legacy_left_in_place:
        print(f"Legacy root files left in place: {', '.join(legacy_left_in_place)}")
    for label, items in (("Created", created), ("Updated", updated),
                         ("Existing", existing), ("Unchanged", unchanged)):
        print(f"{label}: {', '.join(items) or 'none'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--dry-run", action="store_true", help="preview setup without writing files")
    parser.add_argument(
        "--agents", type=parse_agents, default=(),
        help="select project instructions for codex, claude-code, opencode (comma-separated)",
    )
    args = parser.parse_args(argv)
    root = Path.cwd()
    try:
        if "codex" in args.agents:
            override = ensure_safe_project_path(root, Path("AGENTS.override.md"))
            if override.exists():
                raise UnsafeProjectPath(
                    "AGENTS.override.md shadows the shared AGENTS.md for Codex. "
                    "Reconcile the instruction files manually"
                )
        agents = plan_agents_requirement(root)
        changes = plan_memory_files(root)
        bridge = None
        if "claude-code" in args.agents:
            bridge = plan_claude_bridge(root, planned_docs=root / DOCS_DIR)
        instructions = [agents] if bridge is None else [agents, bridge]
        docs_to_create = [change.filename for change in changes if change.location is MemoryLocation.ABSENT]
        migrated = [change.filename for change in changes if change.location is MemoryLocation.LEGACY_ONLY]
        existing = [change.filename for change in changes
                    if change.location in (MemoryLocation.DOCS_ONLY, MemoryLocation.CONFLICT)]
        conflicts = [change.filename for change in changes if change.location is MemoryLocation.CONFLICT]
        if not args.dry_run:
            migrate_legacy_files(root, changes)
            create_missing_docs(root, docs_to_create)
            publish_text_change(root, agents)
            if bridge is not None and plan_claude_bridge(root) != bridge:
                raise UnsafeProjectPath("Claude Code instruction entry point changed during setup")
            if agents.action == "unchanged":
                verify_unchanged_instructions(root, agents)
            if bridge is not None:
                publish_text_change(root, bridge)
    except PublishedCleanupError as exc:
        print(f"WARNING: {exc}")
        return 1

    created = docs_to_create + [str(change.path.relative_to(root)) for change in instructions
                                if change.action == "created"]
    updated = [str(change.path.relative_to(root)) for change in instructions if change.action == "updated"]
    unchanged = [str(change.path.relative_to(root)) for change in instructions if change.action == "unchanged"]
    print_summary(root, migrated, conflicts, created, updated, existing, unchanged, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, UnsafeProjectPath) as exc:
        raise SystemExit(f"Project memory setup: {exc}")
