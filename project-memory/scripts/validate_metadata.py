#!/usr/bin/env python3
"""Validate Project Memory Metadata v1 frontmatter on docs/ memory files.

Run from the target project root, or pass ``--root PATH``.
Exits 0 if all files pass, 1 if any fail.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from metadata_defaults import DOCS_DIR, MEMORY_FILES, resolve_root
from metadata_frontmatter import parse_frontmatter
from metadata_validation import validate_metadata


def _validate_file(path: Path) -> list[str]:
    if not path.exists():
        return ["File does not exist"]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        return [f"Cannot read file: {exc}"]
    try:
        data, _, had_frontmatter = parse_frontmatter(text)
    except ValueError as exc:
        return [str(exc)]
    if not had_frontmatter:
        return ["No YAML frontmatter found"]
    return validate_metadata(data, path.name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        default=None,
        help="Target project root (default: current working directory)",
    )
    args = parser.parse_args()

    root = resolve_root(args.root)
    docs_dir = root / DOCS_DIR
    any_fail = False

    for filename in MEMORY_FILES:
        rel = f"docs/{filename}"
        errors = _validate_file(docs_dir / filename)
        if errors:
            print(f"ERROR: {rel}")
            for err in errors:
                print(f"- {err}")
            any_fail = True
        else:
            print(f"OK: {rel}")

    print()
    if any_fail:
        print("Metadata validation failed.")
        return 1

    print("Metadata validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
