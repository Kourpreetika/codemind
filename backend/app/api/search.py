"""Search stored chunks. This route does not call an answer model."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.rate_limit import RateLimitExceeded, enforce_rate_limit
from app.database.session import get_session
from app.embeddings.jina import embed_texts
from app.models import Repository
from app.retrieval.rerank import rerank_texts
from app.retrieval.service import Embedder, Reranker, SearchError, search_repository
from app.schemas.search import SearchHitResponse, SearchRequest, SearchResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/repositories")


def get_embedder() -> Embedder:
    return embed_texts


def get_reranker() -> Reranker | None:
    from app.core.config import get_settings

    if not get_settings().rerank_enabled:
        return None
    return rerank_texts


@router.post("/{repo_id}/search", response_model=SearchResponse)
async def search_repository_chunks(
    repo_id: int,
    body: SearchRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    embedder: Embedder = Depends(get_embedder),
    reranker: Reranker | None = Depends(get_reranker),
) -> SearchResponse:
    _limit(request)
    query = body.query.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Enter a search query.")
    repository = await session.get(Repository, repo_id)
    if repository is None:
        raise HTTPException(status_code=404, detail="Repository not found.")
    if repository.indexing_status != "ready":
        raise HTTPException(status_code=409, detail="Index this repository before searching it.")
    try:
        hits = await search_repository(
            session,
            repo_id,
            query,
            limit=body.limit,
            embedder=embedder,
            reranker=reranker,
        )
    except SearchError as exc:
        raise HTTPException(status_code=503, detail=exc.message) from exc
    return SearchResponse(
        repository_id=repo_id,
        query=query,
        items=[
            SearchHitResponse(
                chunk_id=hit.chunk_id,
                file_path=hit.file_path,
                symbol_name=hit.symbol_name,
                symbol_type=hit.symbol_type,
                parent_name=hit.parent_name,
                language=hit.language,
                start_line=hit.start_line,
                end_line=hit.end_line,
                code_content=hit.code_content,
                score=hit.score,
                semantic_score=hit.semantic_score,
                keyword_score=hit.keyword_score,
                hybrid_score=hit.hybrid_score,
                semantic_similarity=hit.semantic_similarity,
                rerank_score=hit.rerank_score,
            )
            for hit in hits
        ],
    )


def _limit(request: Request) -> None:
    host = request.client.host if request.client else "unknown"
    try:
        enforce_rate_limit(f"search:{host}", limit=30)
    except RateLimitExceeded:
        raise HTTPException(
            status_code=429,
            detail="Too many searches. Wait a minute and try again.",
        ) from None
