"""Project Memory frontmatter parser and renderer."""

from __future__ import annotations

import json
import re

from metadata_defaults import REQUIRED_FIELDS


_OPENING = re.compile(r"\n*---[ \t]*(?:\n|$)")
_CLOSING = re.compile(r"^---[ \t]*(?:\n|$)", re.MULTILINE)
_KEY_VALUE = re.compile(r"^(\w[\w-]*)[ \t]*:(?=[ \t]|$)[ \t]*(.*)$")
_LIST_ITEM = re.compile(r"^([ \t]+)- (.+)$")
_COMMENT = re.compile(r"(?:^|[ \t])#")
_RAW_CONTROL = r"\x00-\x08\x0a-\x1f\x7f-\x9f\u2028\u2029\ufffe\uffff"
_CONTROL = re.compile(rf"[{_RAW_CONTROL}]")
_SURROGATE = re.compile(r"[\ud800-\udfff]")
_PLAIN_PUNCTUATION = re.compile(r"^[-?:](?:[ \t]|$)|:(?:[ \t]|$)")
_DOUBLE_QUOTED_SPECIAL = re.compile(rf'\\.?|"|[{_RAW_CONTROL}]')
_SINGLE_QUOTED_SPECIAL = re.compile(rf"''?|[{_RAW_CONTROL}]")
_QUOTE_PUNCTUATION = re.compile(r":(?:\s|$)|\s#")
_RENDER_ESCAPE = re.compile(rf"[\t{_RAW_CONTROL}]")
_IMPLICIT_TYPES = frozenset(
    ("null", "~", "true", "false", "yes", "no", "on", "off", "y", "n", ".inf", ".nan")
)


def parse_frontmatter(
    text: str,
) -> tuple[dict[str, object], str, bool]:
    opening = _OPENING.match(text)
    if opening is None:
        return {}, text, False

    closing = _CLOSING.search(text, opening.end())
    if closing is None:
        raise ValueError("Unterminated YAML frontmatter: missing closing delimiter")

    data = _parse_yaml_block(text[opening.end() : closing.start()])
    return data, text[closing.end() :], True


def _parse_yaml_block(block: str) -> dict[str, object]:
    result: dict[str, object] = {}
    current_key: str | None = None
    list_indent: str | None = None

    for raw_line in block.split("\n"):
        left_stripped = raw_line.lstrip(" \t")
        if not left_stripped or left_stripped.startswith("#"):
            continue

        list_item = _LIST_ITEM.match(raw_line)
        if list_item is not None:
            indent, raw_value = list_item.groups()
            value = _normalize_scalar_value("list item", raw_value.strip(" \t"))
            if value is None:
                raise ValueError("Unsupported empty YAML list item")
            if current_key is None:
                raise ValueError("Unsupported YAML list without a key")
            current_value = result[current_key]
            if current_value is None:
                result[current_key] = [value]
                list_indent = indent
            elif isinstance(current_value, list):
                if indent != list_indent:
                    raise ValueError("Unsupported nested YAML list indentation")
                current_value.append(value)
            else:
                raise ValueError("Unsupported YAML list after a scalar value")
            continue

        parsed_pair = _KEY_VALUE.match(raw_line)
        if parsed_pair is not None:
            current_key, raw_value = parsed_pair.groups()
            if current_key in result:
                raise ValueError(f"Duplicate YAML key: {current_key}")
            result[current_key] = _normalize_scalar_value(
                current_key, raw_value.strip(" \t")
            )
            continue

        if raw_line.startswith(("  ", "\t")) and current_key is not None:
            raise ValueError(f"Unsupported nested YAML under key '{current_key}'")
        raise ValueError("Unsupported YAML syntax: unrecognized top-level line")

    return result


def _normalize_scalar_value(key: str, raw_value: str) -> str | None:
    # Only an opening quote starts quoted syntax; quotes within plain scalars
    # (for example, don't or a"b) are ordinary characters.
    if raw_value.startswith(('"', "'")):
        quoted, suffix = _split_quoted_scalar(raw_value)
        if suffix and not (suffix[0] in " \t" and suffix.lstrip(" \t").startswith("#")):
            raise ValueError(f"Unsupported trailing YAML syntax for key '{key}'")
        if quoted[0] == "'":
            return quoted[1:-1].replace("''", "'")
        try:
            decoded = json.loads(quoted)
        except ValueError as exc:
            raise ValueError("Unsupported double-quoted YAML scalar") from exc
        if _SURROGATE.search(decoded):
            raise ValueError("Unsupported unpaired Unicode surrogate")
        return decoded

    if "#" in raw_value:
        comment = _COMMENT.search(raw_value)
        if comment:
            raw_value = raw_value[: comment.start()].rstrip(" \t")
    if raw_value.startswith(("{", "[")):
        raise ValueError(
            f"Unsupported YAML syntax for key '{key}': "
            "flow mappings/sequences are not supported"
        )
    if not raw_value:
        return None
    if (
        raw_value[0] in "&*!|>%@`]},"
        or (
            (raw_value[0] in "-?" or ":" in raw_value)
            and _PLAIN_PUNCTUATION.search(raw_value)
        )
        or (not (raw_value.isascii() and raw_value.isprintable()) and _CONTROL.search(raw_value))
    ):
        raise ValueError(f"Unsupported YAML scalar syntax for key '{key}'")
    return raw_value


def _split_quoted_scalar(value: str) -> tuple[str, str]:
    quote = value[0]
    special = _DOUBLE_QUOTED_SPECIAL if quote == '"' else _SINGLE_QUOTED_SPECIAL
    for match in special.finditer(value, 1):
        token = match[0]
        if token == quote:
            return value[: match.end()], value[match.end() :]
        if token == "''" or token.startswith("\\"):
            continue
        raise ValueError("Unsupported raw YAML control or line separator")
    raise ValueError("Unterminated quoted YAML scalar")


def _render_scalar(value: object) -> str:
    value = str(value)
    ascii_value = value.isascii()
    if not ascii_value and _SURROGATE.search(value):
        raise ValueError("Unsupported unpaired Unicode surrogate")
    if (
        not value
        or value != value.strip()
        or value[0] in "{}[],'\"#&*!|>%@`-?:"
        or _has_implicit_yaml_type(value)
        or ((":" in value or "#" in value) and _QUOTE_PUNCTUATION.search(value))
        or (not (ascii_value and value.isprintable()) and _RENDER_ESCAPE.search(value))
    ):
        return _RENDER_ESCAPE.sub(
            lambda match: f"\\u{ord(match[0]):04x}", json.dumps(value, ensure_ascii=False)
        )
    return value


def _has_implicit_yaml_type(value: str) -> bool:
    # Metadata scalar values are strings. Cover YAML 1.1 and 1.2 resolvers,
    # including dates and implementation-specific numeric spellings, without
    # needing a YAML dependency or an exhaustive numeric grammar.
    return (
        value[0] in "+0123456789"
        or value.lower() in _IMPLICIT_TYPES
        or (value.startswith(".") and value[1:2].isdecimal())
    )


def render_frontmatter(data: dict[str, object]) -> str:
    lines: list[str] = []

    for key in REQUIRED_FIELDS:
        if key in data:
            _render_field(lines, key, data[key])

    for key, value in data.items():
        if key not in REQUIRED_FIELDS:
            _render_field(lines, key, value)

    return "\n".join(lines) + "\n"


def _render_field(lines: list[str], key: str, value: object) -> None:
    if isinstance(value, list):
        lines.append(f"{key}:")
        for item in value:
            lines.append(f"  - {_render_scalar(item)}")
    elif value is None:
        lines.append(f"{key}:")
    else:
        lines.append(f"{key}: {_render_scalar(value)}")
