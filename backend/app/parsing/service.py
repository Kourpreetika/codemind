"""Choose Python AST, Tree-sitter, or a labeled text fallback for one file."""

from app.chunking.windows import build_chunks
from app.parsing.fallback import markdown_symbols, semicolon_symbols, window_symbols
from app.parsing.python_ast import extract_python
from app.parsing.symbols import ParseResult, Symbol
from app.parsing.tree_sitter import extract_tree_sitter

_TREE_LANGUAGES = {
    "python",
    "javascript",
    "jsx",
    "typescript",
    "tsx",
    "java",
    "c",
    "cpp",
    "go",
    "rust",
    "sql",
    "html",
    "css",
    "json",
    "yaml",
}


def parse_source(
    path: str,
    language: str,
    source: str,
    *,
    line_limit: int = 120,
    overlap: int = 15,
) -> ParseResult:
    if not source.strip():
        return ParseResult("skipped", [])
    language = language.lower()
    symbols, strategy = _symbols_for(path, language, source, line_limit)
    if not symbols:
        symbols = window_symbols(path, source, line_limit=line_limit, overlap=overlap)
        strategy = "text_fallback"
    if not symbols:
        return ParseResult("skipped", [])
    return ParseResult(
        strategy,
        build_chunks(source, symbols, line_limit=line_limit, overlap=overlap),
    )


def _symbols_for(path: str, language: str, source: str, line_limit: int) -> tuple[list[Symbol], str]:
    if language == "python":
        try:
            symbols = extract_python(source)
        except SyntaxError:
            symbols = _safe_tree(language, source, line_limit)
            return symbols, "tree_sitter"
        if symbols:
            return symbols, "python_ast"
        return [], "text_fallback"
    if language == "markdown":
        return markdown_symbols(path, source), "text_fallback"
    if language == "sql":
        symbols = _safe_tree(language, source, line_limit)
        if symbols:
            return symbols, "tree_sitter"
        return semicolon_symbols(source), "text_fallback"
    if language in _TREE_LANGUAGES:
        return _safe_tree(language, source, line_limit), "tree_sitter"
    return [], "text_fallback"


def _safe_tree(language: str, source: str, line_limit: int) -> list[Symbol]:
    try:
        return extract_tree_sitter(language, source, line_limit=line_limit)
    except Exception:
        return []
