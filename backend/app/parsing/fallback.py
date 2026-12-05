"""Heading and window chunks for files that have no grammar symbols."""

import re
from pathlib import Path

from app.parsing.symbols import Symbol

_HEADING = re.compile(r"^#{1,6}\s+(\S.*?)\s*$")


def markdown_symbols(path: str, source: str) -> list[Symbol]:
    lines = source.splitlines()
    headings = [(index, match.group(1).strip()) for index, line in enumerate(lines, start=1) if (match := _HEADING.match(line))]
    if not headings:
        return []
    symbols: list[Symbol] = []
    first_heading = headings[0][0]
    if first_heading > 1 and "\n".join(lines[: first_heading - 1]).strip():
        symbols.append(Symbol(Path(path).name, "text_chunk", None, 1, first_heading - 1))
    for index, (start, title) in enumerate(headings):
        end = headings[index + 1][0] - 1 if index + 1 < len(headings) else len(lines)
        if end >= start and title:
            symbols.append(Symbol(title[:200], "text_chunk", None, start, end))
    return symbols


def window_symbols(path: str, source: str, *, line_limit: int, overlap: int) -> list[Symbol]:
    lines = source.splitlines()
    if not lines:
        return []
    windows = line_windows(1, len(lines), line_limit, overlap)
    label = Path(path).name or "text"
    symbols: list[Symbol] = []
    for index, (start, end) in enumerate(windows, start=1):
        name = label if len(windows) == 1 else f"{label} (part {index})"
        symbols.append(Symbol(name, "text_chunk", None, start, end))
    return symbols


def semicolon_symbols(source: str) -> list[Symbol]:
    """Split SQL on semicolons when the SQL grammar returns nothing."""
    lines = source.splitlines()
    symbols: list[Symbol] = []
    start: int | None = None
    collected: list[str] = []
    for index, line in enumerate(lines, start=1):
        if start is None and not line.strip():
            continue
        if start is None:
            start = index
        collected.append(line)
        if ";" not in line:
            continue
        text = "\n".join(collected).strip()
        if text and text != ";":
            symbols.append(Symbol(text.split(maxsplit=1)[0][:200], "query", None, start, index))
        start = None
        collected = []
    if start is not None:
        text = "\n".join(collected).strip()
        if text:
            symbols.append(Symbol(text.split(maxsplit=1)[0][:200], "query", None, start, len(lines)))
    return symbols


def line_windows(start: int, end: int, limit: int, overlap: int) -> list[tuple[int, int]]:
    if end < start:
        return []
    if end - start + 1 <= limit:
        return [(start, end)]
    step_overlap = overlap if overlap < limit else 0
    windows: list[tuple[int, int]] = []
    cursor = start
    while cursor <= end:
        part_end = min(end, cursor + limit - 1)
        windows.append((cursor, part_end))
        if part_end >= end:
            break
        next_cursor = part_end - step_overlap + 1
        cursor = next_cursor if next_cursor > cursor else cursor + 1
    return windows
