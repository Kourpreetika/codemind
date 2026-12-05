"""Hybrid retrieval over stored chunks. This does not generate an answer."""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from app.core.config import get_settings
from app.embeddings.jina import EmbeddingError, embed_texts
from app.embeddings.service import embedding_input
from app.models import CodeChunk, RepositoryFile
from app.retrieval.rank import FusedScore, fuse_scores
from app.retrieval.rerank import RerankError

logger = logging.getLogger(__name__)

Embedder = Callable[[list[str]], Awaitable[list[list[float]]]]
Reranker = Callable[[str, list[str]], Awaitable[list[float]]]


class SearchError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class SearchHit:
    chunk_id: int
    file_path: str
    symbol_name: str | None
    symbol_type: str
    parent_name: str | None
    language: str
    start_line: int
    end_line: int
    code_content: str
    semantic_score: float
    keyword_score: float
    hybrid_score: float
    semantic_similarity: float
    rerank_score: float | None

    @property
    def score(self) -> float:
        return self.hybrid_score if self.rerank_score is None else self.rerank_score


async def search_repository(
    session: AsyncSession,
    repository_id: int,
    query: str,
    *,
    limit: int | None = None,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
) -> list[SearchHit]:
    settings = get_settings()
    result_limit = limit or settings.retrieval_result_limit
    embed = embedder or embed_texts
    try:
        vectors = await embed([query])
    except EmbeddingError as exc:
        raise SearchError(exc.message) from exc
    if len(vectors) != 1 or len(vectors[0]) != settings.embedding_dimensions:
        raise SearchError("The query embedding has the wrong dimension.")

    semantic = await _semantic_scores(
        session, repository_id, vectors[0], settings.embedding_model, settings.retrieval_candidate_limit
    )
    keyword = await _keyword_scores(session, repository_id, query, settings.retrieval_candidate_limit)
    fused = fuse_scores(
        semantic,
        keyword,
        settings.retrieval_semantic_weight,
        settings.retrieval_keyword_weight,
    )
    if not fused:
        return []

    shortlist_size = max(result_limit, settings.rerank_candidate_limit) if reranker else result_limit
    shortlist = fused[:shortlist_size]
    rows = await _load_chunks(session, repository_id, [item.chunk_id for item in shortlist])
    hits = [
        _hit(item, rows[item.chunk_id], semantic.get(item.chunk_id, 0.0))
        for item in shortlist
        if item.chunk_id in rows
    ]
    if reranker is not None and hits:
        hits = await _apply_rerank(reranker, query, hits)
    logger.info("search repository %s hits=%s", repository_id, len(hits[:result_limit]))
    return hits[:result_limit]


async def _semantic_scores(
    session: AsyncSession,
    repository_id: int,
    vector: list[float],
    model: str,
    limit: int,
) -> dict[int, float]:
    similarity = (1 - CodeChunk.embedding.cosine_distance(vector)).label("similarity")
    rows = (
        await session.execute(
            select(CodeChunk.id, similarity)
            .where(
                CodeChunk.repository_id == repository_id,
                CodeChunk.embedding.is_not(None),
                CodeChunk.embedding_model == model,
            )
            .order_by(similarity.desc())
            .limit(limit)
        )
    ).all()
    return {chunk_id: float(score) for chunk_id, score in rows}


async def _keyword_scores(
    session: AsyncSession,
    repository_id: int,
    query: str,
    limit: int,
) -> dict[int, float]:
    tsquery = func.plainto_tsquery("simple", query)
    rank = func.ts_rank_cd(CodeChunk.content_tsv, tsquery).label("rank")
    rows = (
        await session.execute(
            select(CodeChunk.id, rank)
            .where(
                CodeChunk.repository_id == repository_id,
                CodeChunk.content_tsv.op("@@")(tsquery),
            )
            .order_by(rank.desc())
            .limit(limit)
        )
    ).all()
    return {chunk_id: float(score) for chunk_id, score in rows}


async def _load_chunks(
    session: AsyncSession,
    repository_id: int,
    chunk_ids: list[int],
) -> dict[int, tuple]:
    if not chunk_ids:
        return {}
    rows = (
        await session.execute(
            select(
                CodeChunk.id,
                CodeChunk.symbol_name,
                CodeChunk.symbol_type,
                CodeChunk.parent_name,
                CodeChunk.language,
                CodeChunk.start_line,
                CodeChunk.end_line,
                CodeChunk.code_content,
                RepositoryFile.file_path,
            )
            .join(
                RepositoryFile,
                (RepositoryFile.id == CodeChunk.file_id)
                & (RepositoryFile.repository_id == CodeChunk.repository_id),
            )
            .where(CodeChunk.repository_id == repository_id, CodeChunk.id.in_(chunk_ids))
        )
    ).all()
    return {row.id: row for row in rows}


def _hit(score: FusedScore, row: tuple, semantic_similarity: float) -> SearchHit:
    return SearchHit(
        chunk_id=row.id,
        file_path=row.file_path,
        symbol_name=row.symbol_name,
        symbol_type=row.symbol_type,
        parent_name=row.parent_name,
        language=row.language,
        start_line=row.start_line,
        end_line=row.end_line,
        code_content=row.code_content,
        semantic_score=score.semantic_score,
        keyword_score=score.keyword_score,
        hybrid_score=score.hybrid_score,
        semantic_similarity=semantic_similarity,
        rerank_score=None,
    )


async def _apply_rerank(reranker: Reranker, query: str, hits: list[SearchHit]) -> list[SearchHit]:
    settings = get_settings()
    documents = [
        embedding_input(hit.file_path, hit.symbol_name, hit.code_content, settings.embedding_max_characters)
        for hit in hits
    ]
    try:
        scores = await reranker(query, documents)
    except RerankError as exc:
        raise SearchError(exc.message) from exc
    if len(scores) != len(hits):
        raise SearchError("The reranker returned an unexpected response.")
    reranked = [
        SearchHit(
            chunk_id=hit.chunk_id,
            file_path=hit.file_path,
            symbol_name=hit.symbol_name,
            symbol_type=hit.symbol_type,
            parent_name=hit.parent_name,
            language=hit.language,
            start_line=hit.start_line,
            end_line=hit.end_line,
            code_content=hit.code_content,
            semantic_score=hit.semantic_score,
            keyword_score=hit.keyword_score,
            hybrid_score=hit.hybrid_score,
            semantic_similarity=hit.semantic_similarity,
            rerank_score=score,
        )
        for hit, score in zip(hits, scores, strict=True)
    ]
    reranked.sort(key=lambda item: (-(item.rerank_score or 0.0), -item.hybrid_score, item.chunk_id))
    return reranked
