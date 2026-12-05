"""Symbols extracted from one source file, before they are stored."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Symbol:
    name: str | None
    symbol_type: str
    parent_name: str | None
    start_line: int
    end_line: int


@dataclass(frozen=True)
class ChunkDraft:
    symbol_name: str | None
    symbol_type: str
    parent_name: str | None
    start_line: int
    end_line: int
    code_content: str
    content_hash: str


@dataclass(frozen=True)
class ParseResult:
    strategy: str
    chunks: list[ChunkDraft]
