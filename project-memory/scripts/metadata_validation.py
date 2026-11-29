"""Validation helpers for Project Memory metadata."""

from __future__ import annotations

from datetime import date
import re

from metadata_defaults import (
    ALLOWED_AUDIENCES,
    ALLOWED_DOC_TYPES,
    ALLOWED_STATUSES,
    EXPECTED_DOC_TYPES,
    LIST_FIELDS,
    REQUIRED_FIELDS,
)


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_iso_date(value: object) -> bool:
    if not isinstance(value, str) or DATE_RE.fullmatch(value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def validate_metadata(
    data: dict[str, object], filename: str | None = None
) -> list[str]:
    errors = [
        f"Missing required field: {field}"
        for field in REQUIRED_FIELDS
        if data.get(field) is None
    ]
    if errors:
        return errors

    doc_type = data["doc_type"]
    expected_type = EXPECTED_DOC_TYPES.get(filename) if filename is not None else None
    if doc_type not in ALLOWED_DOC_TYPES:
        errors.append(f"Invalid doc_type: {doc_type}")
    elif expected_type is not None and doc_type != expected_type:
        errors.append(
            f"Invalid doc_type for {filename}: expected {expected_type}, got {doc_type}"
        )
    if data["status"] not in ALLOWED_STATUSES:
        errors.append(f"Invalid status: {data['status']}")

    audience = data["audience"]
    if isinstance(audience, list):
        errors.extend(
            f"Invalid audience value: {value}"
            for value in audience
            if value not in ALLOWED_AUDIENCES
        )

    for field in ("created", "updated"):
        value = data[field]
        if not is_iso_date(value):
            errors.append(f"Invalid date format for {field}: {value}")

    errors.extend(
        f"{field} must be a list"
        for field in LIST_FIELDS
        if not isinstance(data[field], list)
    )
    return errors
