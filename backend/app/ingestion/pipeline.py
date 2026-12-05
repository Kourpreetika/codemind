"""Clone a repository, parse its files, and embed chunks that have no vector."""

import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.ingestion.clone import CloneError, clone_repository
from app.ingestion.filter import ScanResult, scan_repository
from app.embeddings.jina import EmbeddingError
from app.embeddings.service import embed_pending_chunks
from app.models import Repository, RepositoryFile
from app.parsing.store import parse_pending_files

logger = logging.getLogger(__name__)

_locks: dict[int, asyncio.Lock] = {}


def _lock_for(repository_id: int) -> asyncio.Lock:
    lock = _locks.get(repository_id)
    if lock is None:
        lock = asyncio.Lock()
        _locks[repository_id] = lock
    return lock


async def index_repository(repository_id: int) -> None:
    lock = _lock_for(repository_id)
    if lock.locked():
        logger.info("ingestion already running for repository %s", repository_id)
        return
    async with lock:
        await _index_repository(repository_id)


async def _index_repository(repository_id: int) -> None:
    settings = get_settings()
    async with SessionLocal() as session:
        repository = await session.get(Repository, repository_id)
        if repository is None:
            return
        github_url = repository.github_url
        repository.indexing_status = "cloning"
        repository.error_message = None
        await session.commit()

    destination = settings.workspace_root / str(repository_id)
    try:
        cloned = await asyncio.to_thread(
            clone_repository,
            github_url,
            destination,
            settings.clone_timeout_seconds,
            settings.workspace_root,
        )
        await _set_status(repository_id, "filtering", branch=cloned.branch, commit_hash=cloned.commit_hash)
        scan = await asyncio.to_thread(
            scan_repository,
            destination,
            max_file_size_bytes=settings.max_file_size_bytes,
            max_files=settings.max_indexed_files,
        )
        await persist_snapshot(
            repository_id,
            branch=cloned.branch,
            commit_hash=cloned.commit_hash,
            scan=scan,
        )
    except CloneError as exc:
        await mark_failed(repository_id, exc.message)
        return
    except Exception:
        logger.exception("ingestion failed for repository %s", repository_id)
        await mark_failed(repository_id, "Indexing failed before the file list could be saved.")
        return

    try:
        await parse_pending_files(repository_id, destination)
    except Exception:
        logger.exception("parsing failed for repository %s", repository_id)
        await mark_failed(repository_id, "Parsing failed after the file list was saved.")
        return

    try:
        await embed_pending_chunks(repository_id)
    except EmbeddingError as exc:
        await mark_failed(repository_id, exc.message)
    except Exception:
        logger.exception("embedding failed for repository %s", repository_id)
        await mark_failed(repository_id, "Embedding failed after the chunks were saved.")


async def persist_snapshot(
    repository_id: int,
    *,
    branch: str,
    commit_hash: str,
    scan: ScanResult,
) -> None:
    async with SessionLocal() as session:
        repository = await session.get(Repository, repository_id)
        if repository is None:
            return
        await _sync_files(session, repository_id, scan)
        repository.branch = branch
        repository.commit_hash = commit_hash
        repository.indexing_status = "analyzed"
        repository.error_message = None
        repository.last_indexed_at = datetime.now(timezone.utc)
        repository.index_summary = {
            "skipped": {reason: count for reason, count in scan.skipped.items() if count},
            "indexed_file_count": len(scan.files),
        }
        await session.commit()


async def _sync_files(session: AsyncSession, repository_id: int, scan: ScanResult) -> None:
    existing = (
        await session.scalars(
            select(RepositoryFile).where(RepositoryFile.repository_id == repository_id)
        )
    ).all()
    by_path = {row.file_path: row for row in existing}
    seen: set[str] = set()
    for item in scan.files:
        seen.add(item.relative_path)
        current = by_path.get(item.relative_path)
        if current is None:
            session.add(
                RepositoryFile(
                    repository_id=repository_id,
                    file_path=item.relative_path,
                    language=item.language,
                    file_hash=item.file_hash,
                    file_size=item.file_size,
                    total_lines=item.total_lines,
                    parse_strategy="pending",
                )
            )
            continue
        unchanged = (
            current.file_hash == item.file_hash
            and current.language == item.language
            and current.file_size == item.file_size
            and current.total_lines == item.total_lines
        )
        if unchanged:
            continue
        current.file_hash = item.file_hash
        current.language = item.language
        current.file_size = item.file_size
        current.total_lines = item.total_lines
        current.parse_strategy = "pending"
    for path, row in by_path.items():
        if path not in seen:
            await session.delete(row)


async def _set_status(
    repository_id: int,
    status: str,
    *,
    branch: str | None = None,
    commit_hash: str | None = None,
) -> None:
    async with SessionLocal() as session:
        repository = await session.get(Repository, repository_id)
        if repository is None:
            return
        repository.indexing_status = status
        if branch is not None:
            repository.branch = branch
        if commit_hash is not None:
            repository.commit_hash = commit_hash
        await session.commit()


async def mark_failed(repository_id: int, message: str) -> None:
    async with SessionLocal() as session:
        repository = await session.get(Repository, repository_id)
        if repository is None:
            return
        repository.indexing_status = "failed"
        repository.error_message = message[:500]
        await session.commit()
