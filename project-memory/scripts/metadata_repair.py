"""Repair helpers for Project Memory metadata."""

from __future__ import annotations

from metadata_defaults import (
    ALLOWED_AUDIENCES,
    ALLOWED_STATUSES,
    LIST_FIELDS,
    expected_metadata,
    today,
)
from metadata_frontmatter import parse_frontmatter, render_frontmatter
from metadata_validation import is_iso_date


def repair_metadata(
    data: dict[str, object],
    filename: str,
    touch: bool = False,
) -> tuple[dict[str, object], bool]:
    defaults = expected_metadata(filename)
    today_str = today()

    fixes = {field: defaults[field] for field in ("title", "description") if data.get(field) is None}
    if data.get("doc_type") != defaults["doc_type"]:
        fixes["doc_type"] = defaults["doc_type"]
    if data.get("status") not in ALLOWED_STATUSES:
        fixes["status"] = defaults["status"]
    if not is_iso_date(data.get("created")):
        fixes["created"] = today_str
    if not is_iso_date(data.get("updated")):
        fixes["updated"] = today_str

    audience = data.get("audience")
    for field in LIST_FIELDS:
        if not isinstance(data.get(field), list):
            fixes[field] = defaults[field]
    if isinstance(audience, list) and any(value not in ALLOWED_AUDIENCES for value in audience):
        fixes["audience"] = defaults["audience"]

    if (fixes or touch) and data.get("updated") != today_str:
        fixes["updated"] = today_str
    return {**data, **fixes}, bool(fixes)


def ensure_frontmatter(
    text: str,
    filename: str,
    touch: bool = False,
) -> tuple[str, str]:
    metadata, body, had_fm = parse_frontmatter(text)
    repaired, changed = repair_metadata(metadata, filename, touch=touch)

    if had_fm and not changed:
        return text, "unchanged"

    new_text = f"---\n{render_frontmatter(repaired)}---\n"
    if body:
        if not body.startswith("\n"):
            new_text += "\n"
        new_text += body

    try:
        generated, _, had_generated = parse_frontmatter(new_text)
    except ValueError as exc:
        raise ValueError("Generated metadata could not be parsed") from exc
    if not had_generated or generated != repaired:
        raise ValueError("Generated metadata does not match repaired metadata")

    status = "updated" if had_fm else "added"
    return new_text, status
