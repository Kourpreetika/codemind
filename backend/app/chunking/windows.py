"""Turn extracted symbols into source slices that keep the original line numbers."""

import hashlib

from app.parsing.fallback import line_windows
from app.parsing.symbols import ChunkDraft, Symbol


def build_chunks(
    source: str,
    symbols: list[Symbol],
    *,
    line_limit: int,
    overlap: int,
) -> list[ChunkDraft]:
    lines = source.splitlines()
    chosen: dict[tuple[int, int, str], ChunkDraft] = {}
    for symbol in symbols:
        for draft in _split_symbol(lines, symbol, line_limit, overlap):
            key = (draft.start_line, draft.end_line, draft.content_hash)
            current = chosen.get(key)
            if current is None or _priority(draft.symbol_type) < _priority(current.symbol_type):
                chosen[key] = draft
    return sorted(
        chosen.values(),
        key=lambda item: (item.start_line, item.end_line, item.symbol_type, item.symbol_name or ""),
    )


def _split_symbol(lines: list[str], symbol: Symbol, line_limit: int, overlap: int) -> list[ChunkDraft]:
    if not lines:
        return []
    start = max(1, symbol.start_line)
    end = min(len(lines), symbol.end_line)
    if end < start:
        return []
    windows = line_windows(start, end, line_limit, overlap)
    drafts: list[ChunkDraft] = []
    for index, (part_start, part_end) in enumerate(windows, start=1):
        content = "\n".join(lines[part_start - 1 : part_end])
        if content == "":
            continue
        name = _part_name(symbol.name, index, len(windows))
        drafts.append(
            ChunkDraft(
                symbol_name=name,
                symbol_type=symbol.symbol_type,
                parent_name=_clean(symbol.parent_name),
                start_line=part_start,
                end_line=part_end,
                code_content=content,
                content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
            )
        )
    return drafts


def _priority(symbol_type: str) -> int:
    order = {
        "endpoint": 0,
        "method": 1,
        "function": 2,
        "component": 3,
        "class": 4,
        "query": 5,
        "config": 6,
        "declaration": 7,
        "import": 8,
        "text_chunk": 9,
    }
    return order.get(symbol_type, 10)


def _part_name(name: str | None, index: int, total: int) -> str | None:
    cleaned = _clean(name)
    if total == 1:
        return cleaned
    label = cleaned or "part"
    return f"{label} (part {index})"[:200]


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = " ".join(value.split())
    if not text:
        return None
    return text[:200]
