"""Default Project Memory metadata values."""

from __future__ import annotations

from datetime import date
from pathlib import Path


DOCS_DIR = Path("docs")

REQUIRED_FIELDS: tuple[str, ...] = (
    "title",
    "description",
    "doc_type",
    "status",
    "created",
    "updated",
    "tags",
    "audience",
    "related",
)

ALLOWED_STATUSES: tuple[str, ...] = (
    "active",
    "stable",
    "archived",
    "draft",
)

ALLOWED_AUDIENCES: tuple[str, ...] = (
    "agent",
    "maintainer",
    "developer",
)

LIST_FIELDS: tuple[str, ...] = ("tags", "audience", "related")

_DOCUMENTS = {
    "PROJECT_CONTEXT.md": (
        "context",
        "Project Context",
        "Stable project facts, structure, workflows, resources, and constraints.",
        "stable",
        ("context", "durable-knowledge"),
        "No durable context recorded yet.",
    ),
    "DECISIONS.md": (
        "decision_log",
        "Decisions",
        "Important project, product, technical, process, or content decisions "
        "with rationale and consequences.",
        "active",
        ("decisions", "rationale"),
        "No decisions recorded yet.",
    ),
    "TASKS.md": (
        "task_state",
        "Current Tasks",
        "Current tasks, blockers, verification state, and recommended next actions.",
        "active",
        ("tasks", "current-state"),
        "No current tasks recorded yet.",
    ),
    "CHANGELOG_WORK.md": (
        "work_log",
        "Work Changelog",
        "Dated notes on changed files, deliverables, tooling, checks, and verification.",
        "active",
        ("changelog", "work-log", "verification"),
        "No work log entries recorded yet.",
    ),
}

MEMORY_FILES = tuple(_DOCUMENTS)
EXPECTED_DOC_TYPES = {filename: fields[0] for filename, fields in _DOCUMENTS.items()}
ALLOWED_DOC_TYPES = tuple(EXPECTED_DOC_TYPES.values())


def today() -> str:
    return date.today().isoformat()


def expected_metadata(filename: str) -> dict[str, object]:
    """Return fresh default metadata for *filename*."""
    current_date = today()
    _, title, description, status, tags, _placeholder = _DOCUMENTS[filename]
    return {
        "title": title,
        "description": description,
        "doc_type": EXPECTED_DOC_TYPES[filename],
        "status": status,
        "created": current_date,
        "updated": current_date,
        "tags": ["project-memory", *tags],
        "audience": ["agent", "maintainer"],
        "related": [other for other in MEMORY_FILES if other != filename],
    }


MINIMAL_BODIES: dict[str, str] = {
    filename: f"# {title}\n\n{placeholder}\n"
    for filename, (_, title, _description, _status, _tags, placeholder) in _DOCUMENTS.items()
}


def default_body(filename: str) -> str:
    return MINIMAL_BODIES[filename]


def resolve_root(root_arg: str | None = None) -> Path:
    if root_arg is not None:
        return Path(root_arg)
    return Path.cwd()
