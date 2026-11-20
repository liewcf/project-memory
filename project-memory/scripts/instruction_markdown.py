"""Locate instruction prose and managed markers without modifying source offsets."""

from __future__ import annotations

import re
from typing import NamedTuple


class MarkdownLine(NamedTuple):
    start: int
    end: int
    text: str
    marker: str | None


FENCE = re.compile(r" {0,3}(`{3,}(?!`)[^`]*$|~{3,})")
ATX = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
MARKER = re.compile(r" {0,3}<!--\s*project-memory\b", re.IGNORECASE)
INLINE = re.compile(r"\\[\\`<]|<!--|`+")


def code_span_closers(lines: list[str], offset: int) -> dict[int, int]:
    """Index the next run of exactly as many backticks within a paragraph."""
    closers = {}
    following = {}
    next_quote_depth = 0
    for raw in reversed(lines):
        offset -= len(raw)
        line = raw.rstrip("\r\n")
        quote = re.match(r"(?: {0,3}>[ \t]?)*", line)[0]
        quote_depth = quote.count(">")
        body = line[len(quote):]
        separate = not body.strip() or FENCE.match(body) or ATX.match(body)
        if separate or quote_depth != next_quote_depth:
            following.clear()
        next_quote_depth = quote_depth
        for run in reversed(list(re.finditer(r"`+", line))):
            width = len(run[0])
            if width in following:
                closers[offset + run.start()] = following[width]
            following[width] = offset + run.end()
        if separate or re.match(r" {0,3}(?:<!--|(?:[-+*]|[0-9]{1,9}[.)])[ \t])", body):
            following.clear()
    return closers


def markdown_lines(content: str) -> tuple[list[MarkdownLine], bool]:
    raw_lines = content.splitlines(keepends=True)
    closers = code_span_closers(raw_lines, len(content))
    lines = []
    offset = code_end = 0
    fence = ""
    comment = False
    for raw in raw_lines:
        start, offset = offset, offset + len(raw)
        line = raw.rstrip("\r\n")
        if fence:
            if re.fullmatch(r" {0,3}" + fence + fence[0] + r"*[ \t]*", line):
                fence = ""
            continue
        if not comment and start >= code_end:
            match = FENCE.match(line)
            if match:
                fence = re.match(r"[`~]+", match[1])[0]
                continue
            if line.startswith(("    ", "\t")):
                continue

        marker = None
        prose = []
        pos = max(0, code_end - start)
        while pos < len(line):
            if comment:
                close = line.find("-->", pos)
                if close < 0:
                    break
                pos = close + 3
                comment = False
                continue
            token = INLINE.search(line, pos)
            if token is None:
                prose.append(line[pos:])
                break
            prose.append(line[pos:token.start()])
            pos = token.end()
            if token[0] == "<!--":
                if MARKER.match(line) and not line[:token.start()].strip():
                    marker = line
                prose.append(" ")
                comment = True
            elif token[0].startswith("`") and start + token.start() in closers:
                # A delimiter keeps text on either side from becoming one import.
                prose.append("`")
                code_end = closers[start + token.start()]
                pos = code_end - start
            else:
                prose.append(token[0])
        lines.append(MarkdownLine(start, offset, "".join(prose), marker))
    return lines, bool(fence or comment)
