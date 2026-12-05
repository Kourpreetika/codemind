"""Score retrieval against the fixed gold set. This does not call Gemini."""

import uuid
from dataclasses import dataclass

from sqlalchemy import delete

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.evaluation.gold import CORPUS, GOLD_CASES, GoldCase
from app.models import CodeChunk, Repository, RepositoryFile
from app.rag.service import is_useful_hit
from app.retrieval.service import search_repository

DIMENSIONS = 768


@dataclass(frozen=True)
class CaseResult:
    question: str
    expected_symbol: str | None
    actual_symbol: str | None
    correct: bool


@dataclass(frozen=True)
class EvaluationReport:
    results: tuple[CaseResult, ...]

    @property
    def correct(self) -> int:
        return sum(1 for item in self.results if item.correct)

    @property
    def total(self) -> int:
        return len(self.results)

    @property
    def passed(self) -> bool:
        return self.total > 0 and self.correct == self.total

    def render(self) -> str:
        lines = [f"retrieval evaluation {self.correct}/{self.total}"]
        for item in self.results:
            mark = "ok" if item.correct else "miss"
            expected = item.expected_symbol or "insufficient"
            actual = item.actual_symbol or "insufficient"
            lines.append(f"{mark}  {item.question}  expected {expected}  got {actual}")
        return "\n".join(lines)


def axis_vector(index: int) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[index] = 1.0
    return vector


async def run_gold_evaluation() -> EvaluationReport:
    repository_id = await _insert_corpus()
    try:
        results = []
        for case in GOLD_CASES:
            results.append(await _score_case(repository_id, case))
        return EvaluationReport(tuple(results))
    finally:
        await _delete_repository(repository_id)


async def _score_case(repository_id: int, case: GoldCase) -> CaseResult:
    async def embed(texts: list[str]) -> list[list[float]]:
        return [axis_vector(case.query_axis) for _ in texts]

    async with SessionLocal() as session:
        hits = await search_repository(
            session,
            repository_id,
            case.question,
            embedder=embed,
            reranker=None,
        )
    useful = [hit for hit in hits if is_useful_hit(hit)]
    actual = useful[0].symbol_name if useful else None
    return CaseResult(
        question=case.question,
        expected_symbol=case.expected_symbol,
        actual_symbol=actual,
        correct=actual == case.expected_symbol,
    )


async def _insert_corpus() -> int:
    name = f"eval-{uuid.uuid4().hex[:8]}"
    async with SessionLocal() as session:
        repository = Repository(
            name=name,
            owner="codemind-eval",
            github_url=f"https://github.com/codemind-eval/{name}",
            branch="main",
            indexing_status="ready",
        )
        session.add(repository)
        await session.commit()
        await session.refresh(repository)
        for item in CORPUS:
            stored = RepositoryFile(
                repository_id=repository.id,
                file_path=item.file_path,
                language="python",
                file_hash=f"{item.axis:064x}",
                file_size=len(item.code),
                total_lines=2,
                parse_strategy="python_ast",
            )
            session.add(stored)
            await session.commit()
            await session.refresh(stored)
            session.add(
                CodeChunk(
                    repository_id=repository.id,
                    file_id=stored.id,
                    symbol_name=item.symbol_name,
                    symbol_type="function",
                    language="python",
                    code_content=item.code,
                    start_line=1,
                    end_line=2,
                    content_hash=f"{item.symbol_name:0<64}"[:64],
                    embedding=axis_vector(item.axis),
                    embedding_model=get_settings().embedding_model,
                )
            )
        await session.commit()
        return repository.id


async def _delete_repository(repository_id: int) -> None:
    async with SessionLocal() as session:
        await session.execute(delete(Repository).where(Repository.id == repository_id))
        await session.commit()
