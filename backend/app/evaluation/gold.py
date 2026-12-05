"""Fixed retrieval questions. Query axes are orthogonal unit vectors."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CorpusChunk:
    symbol_name: str
    file_path: str
    code: str
    axis: int


@dataclass(frozen=True)
class GoldCase:
    question: str
    expected_symbol: str | None
    query_axis: int


CORPUS = (
    CorpusChunk(
        symbol_name="load_users",
        file_path="src/users.py",
        code="def load_users():\n    return fetch_accounts()",
        axis=0,
    ),
    CorpusChunk(
        symbol_name="save_order",
        file_path="src/orders.py",
        code="def save_order():\n    persist_checkout()",
        axis=1,
    ),
)

GOLD_CASES = (
    GoldCase("load_users", "load_users", 0),
    GoldCase("save_order", "save_order", 1),
    GoldCase("retrieve account records", "load_users", 0),
    GoldCase("How does the payment retry work?", None, 2),
)
