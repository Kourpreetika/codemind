"""Parse pending files and store their chunks."""

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, func, select

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.models import CodeChunk, Repository, RepositoryFile
from app.parsing.service import parse_source
from app.services.workspace import WorkspacePathError, read_workspace_file

logger = logging.getLogger(__name__)


async def parse_pending_files(repository_id: int, workspace: Path) -> None:
    settings = get_settings()
    async with SessionLocal() as session:
        repository = await session.get(Repository, repository_id)
        if repository is None:
            return
        repository.indexing_status = "parsing"
        repository.error_message = None
        await session.commit()
        rows = (
            await session.scalars(
                select(RepositoryFile).where(
                    RepositoryFile.repository_id == repository_id,
                    RepositoryFile.parse_strategy == "pending",
                )
            )
        ).all()
        pending = [(row.id, row.file_path, row.language) for row in rows]

    parsed = 0
    for file_id, file_path, language in pending:
        try:
            content = read_workspace_file(workspace, file_path)
        except (WorkspacePathError, FileNotFoundError, OSError):
            logger.info("skipping unreadable indexed file %s", file_path)
            await _store_file(file_id, repository_id, language, "skipped", [])
            continue
        try:
            result = await asyncio.to_thread(
                parse_source,
                file_path,
                language,
                content,
                line_limit=settings.chunk_line_limit,
                overlap=settings.chunk_overlap_lines,
            )
        except Exception:
            logger.exception("parsing failed for %s", file_path)
            result = await asyncio.to_thread(
                parse_source,
                file_path,
                "other",
                content,
                line_limit=settings.chunk_line_limit,
                overlap=settings.chunk_overlap_lines,
            )
        await _store_file(file_id, repository_id, language, result.strategy, result.chunks)
        parsed += 1

    async with SessionLocal() as session:
        repository = await session.get(Repository, repository_id)
        if repository is None:
            return
        chunk_count = await session.scalar(
            select(func.count()).select_from(CodeChunk).where(CodeChunk.repository_id == repository_id)
        )
        summary = dict(repository.index_summary or {})
        summary["chunk_count"] = int(chunk_count or 0)
        repository.index_summary = summary
        repository.indexing_status = "parsed"
        repository.error_message = None
        repository.last_indexed_at = datetime.now(timezone.utc)
        await session.commit()
    logger.info("parsed repository %s files=%s", repository_id, parsed)


async def _store_file(file_id: int, repository_id: int, language: str, strategy: str, chunks: list) -> None:
    async with SessionLocal() as session:
        stored = await session.get(RepositoryFile, file_id)
        if stored is None or stored.repository_id != repository_id:
            return
        await session.execute(delete(CodeChunk).where(CodeChunk.file_id == file_id))
        for chunk in chunks:
            session.add(
                CodeChunk(
                    repository_id=repository_id,
                    file_id=file_id,
                    symbol_name=chunk.symbol_name,
                    symbol_type=chunk.symbol_type,
                    parent_name=chunk.parent_name,
                    language=language,
                    code_content=chunk.code_content,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    content_hash=chunk.content_hash,
                )
            )
        stored.parse_strategy = strategy
        await session.commit()
