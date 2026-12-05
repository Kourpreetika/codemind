"""Store embeddings for chunks that do not already have one for the current model."""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, or_, select

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.embeddings.jina import EmbeddingError, embed_texts
from app.models import CodeChunk, Repository, RepositoryFile

logger = logging.getLogger(__name__)

Embedder = Callable[[list[str]], Awaitable[list[list[float]]]]


@dataclass(frozen=True)
class PendingChunk:
    id: int
    text: str


async def embed_pending_chunks(repository_id: int, embedder: Embedder | None = None) -> None:
    settings = get_settings()
    embed = embedder or embed_texts
    model = settings.embedding_model
    embedded = 0
    started = False
    # Local ONNX encodes one chunk at a time. Save a small batch so a restart
    # keeps the vectors already written.
    batch_limit = settings.embedding_batch_size
    if not settings.jina_api_key.strip():
        batch_limit = min(batch_limit, 4)

    while True:
        batch = await _next_batch(repository_id, model, batch_limit)
        if not batch:
            break
        if not started:
            await _set_embedding_status(repository_id)
            started = True
        vectors = await embed([item.text for item in batch])
        if len(vectors) != len(batch):
            raise EmbeddingError("Jina returned an unexpected response.")
        await _save_batch(batch, vectors, model, settings.embedding_dimensions)
        embedded += len(batch)
        logger.info(
            "embedded repository %s progress=%s batch=%s",
            repository_id,
            embedded,
            len(batch),
        )

    await _mark_ready(repository_id, model)
    logger.info("embedded repository %s new_chunks=%s", repository_id, embedded)


def embedding_input(file_path: str, symbol_name: str | None, code: str, max_characters: int) -> str:
    title = file_path if not symbol_name else f"{file_path} {symbol_name}"
    text = f"{title}\n{code}"
    if len(text) <= max_characters:
        return text
    return text[:max_characters]


async def _next_batch(repository_id: int, model: str, limit: int) -> list[PendingChunk]:
    settings = get_settings()
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(
                    CodeChunk.id,
                    CodeChunk.symbol_name,
                    CodeChunk.code_content,
                    RepositoryFile.file_path,
                )
                .join(
                    RepositoryFile,
                    (RepositoryFile.id == CodeChunk.file_id)
                    & (RepositoryFile.repository_id == CodeChunk.repository_id),
                )
                .where(
                    CodeChunk.repository_id == repository_id,
                    or_(
                        CodeChunk.embedding.is_(None),
                        CodeChunk.embedding_model.is_distinct_from(model),
                    ),
                )
                .order_by(CodeChunk.id)
                .limit(limit)
            )
        ).all()
    return [
        PendingChunk(
            id=chunk_id,
            text=embedding_input(file_path, symbol_name, code, settings.embedding_max_characters),
        )
        for chunk_id, symbol_name, code, file_path in rows
    ]


async def _save_batch(
    batch: list[PendingChunk],
    vectors: list[list[float]],
    model: str,
    dimensions: int,
) -> None:
    async with SessionLocal() as session:
        for item, vector in zip(batch, vectors, strict=True):
            if len(vector) != dimensions:
                raise EmbeddingError(
                    f"Jina returned vectors of dimension {len(vector)}. The database expects {dimensions}."
                )
            chunk = await session.get(CodeChunk, item.id)
            if chunk is None:
                continue
            chunk.embedding = vector
            chunk.embedding_model = model
        await session.commit()


async def _set_embedding_status(repository_id: int) -> None:
    async with SessionLocal() as session:
        repository = await session.get(Repository, repository_id)
        if repository is None:
            return
        repository.indexing_status = "embedding"
        repository.error_message = None
        await session.commit()


async def _mark_ready(repository_id: int, model: str) -> None:
    async with SessionLocal() as session:
        repository = await session.get(Repository, repository_id)
        if repository is None:
            return
        embedded_count = await session.scalar(
            select(func.count())
            .select_from(CodeChunk)
            .where(
                CodeChunk.repository_id == repository_id,
                CodeChunk.embedding.is_not(None),
            )
        )
        summary = dict(repository.index_summary or {})
        summary["embedded_count"] = int(embedded_count or 0)
        summary["embedding_model"] = model
        repository.index_summary = summary
        repository.indexing_status = "ready"
        repository.error_message = None
        repository.last_indexed_at = datetime.now(timezone.utc)
        await session.commit()
