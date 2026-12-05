import logging
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.api.rate_limit import RateLimitExceeded, enforce_rate_limit
from app.core.config import get_settings
from app.database.session import get_session
from app.ingestion.github_url import GitHubURLError, parse_github_url
from app.ingestion.pipeline import index_repository
from app.ingestion.structure import IndexedPath, analyze_structure
from app.models import CodeChunk, Repository, RepositoryFile
from app.schemas.repository import (
    ChunkListResponse,
    ChunkSummary,
    ConnectRepositoryRequest,
    FileContentResponse,
    FileListResponse,
    FileSummary,
    LanguageCount,
    LanguageListResponse,
    RepositoryDetail,
    RepositoryListResponse,
    RepositoryStatus,
    RepositorySummary,
    StructureReport,
)
from app.services.workspace import WorkspacePathError, fetch_github_file, read_workspace_file

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/repositories")

Indexer = Callable[[int], Awaitable[None]]
ACTIVE_STATUSES = {"pending", "cloning", "filtering", "parsing", "embedding"}
FINISHED_STATUSES = {"analyzed", "parsed", "ready"}


def get_indexer() -> Indexer:
    return index_repository


@router.post("/connect", response_model=RepositorySummary, status_code=202)
async def connect_repository(
    body: ConnectRepositoryRequest,
    request: Request,
    response: Response,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    indexer: Indexer = Depends(get_indexer),
) -> RepositorySummary:
    _limit(request)
    try:
        parsed = parse_github_url(body.github_url)
    except GitHubURLError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    existing = await session.scalar(
        select(Repository).where(Repository.github_url == parsed.canonical_url)
    )
    if existing is not None and existing.indexing_status in ACTIVE_STATUSES | FINISHED_STATUSES:
        response.status_code = 200
        return await _summary(session, existing)

    if existing is None:
        existing = Repository(
            name=parsed.name,
            owner=parsed.owner,
            github_url=parsed.canonical_url,
            branch="main",
            indexing_status="cloning",
        )
        session.add(existing)
        await session.commit()
        await session.refresh(existing)
    else:
        existing.indexing_status = "cloning"
        existing.error_message = None
        await session.commit()

    background.add_task(indexer, existing.id)
    logger.info("queued ingestion for repository %s", existing.id)
    return await _summary(session, existing)


@router.get("", response_model=RepositoryListResponse)
async def list_repositories(
    session: AsyncSession = Depends(get_session),
) -> RepositoryListResponse:
    file_count = _file_count_subquery()
    rows = (
        await session.execute(
            select(Repository, file_count).order_by(Repository.created_at.desc()).limit(100)
        )
    ).all()
    return RepositoryListResponse(
        items=[_summary_from_row(repository, count) for repository, count in rows]
    )


@router.get("/{repo_id}", response_model=RepositoryDetail)
async def get_repository(
    repo_id: int,
    session: AsyncSession = Depends(get_session),
) -> RepositoryDetail:
    repository = await _require_repository(session, repo_id)
    paths = await _indexed_paths(session, repo_id)
    summary = await _summary(session, repository)
    chunk_count = await session.scalar(
        select(func.count()).select_from(CodeChunk).where(CodeChunk.repository_id == repo_id)
    )
    embedded_count = await session.scalar(
        select(func.count())
        .select_from(CodeChunk)
        .where(CodeChunk.repository_id == repo_id, CodeChunk.embedding.is_not(None))
    )
    return RepositoryDetail(
        **summary.model_dump(),
        skipped=_skipped(repository),
        chunk_count=int(chunk_count or 0),
        embedded_count=int(embedded_count or 0),
        structure=StructureReport.model_validate(analyze_structure(paths)),
    )


@router.get("/{repo_id}/status", response_model=RepositoryStatus)
async def get_repository_status(
    repo_id: int,
    session: AsyncSession = Depends(get_session),
) -> RepositoryStatus:
    repository = await _require_repository(session, repo_id)
    summary = await _summary(session, repository)
    return RepositoryStatus(
        id=repository.id,
        indexing_status=repository.indexing_status,
        error_message=repository.error_message,
        branch=repository.branch,
        commit_hash=repository.commit_hash,
        file_count=summary.file_count,
        skipped=_skipped(repository),
        updated_at=repository.updated_at,
        last_indexed_at=repository.last_indexed_at,
    )


@router.post("/{repo_id}/index", response_model=RepositorySummary, status_code=202)
async def index_existing_repository(
    repo_id: int,
    request: Request,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    indexer: Indexer = Depends(get_indexer),
) -> RepositorySummary:
    _limit(request)
    repository = await _require_repository(session, repo_id)
    if repository.indexing_status in ACTIVE_STATUSES:
        raise HTTPException(status_code=409, detail="Indexing is already running.")
    if repository.indexing_status in FINISHED_STATUSES:
        raise HTTPException(status_code=409, detail="This repository is already indexed. Re-index it to refresh.")
    return await _queue(session, repository, background, indexer)


@router.post("/{repo_id}/reindex", response_model=RepositorySummary, status_code=202)
async def reindex_repository(
    repo_id: int,
    request: Request,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    indexer: Indexer = Depends(get_indexer),
) -> RepositorySummary:
    _limit(request)
    repository = await _require_repository(session, repo_id)
    if repository.indexing_status in ACTIVE_STATUSES:
        raise HTTPException(status_code=409, detail="Indexing is already running.")
    return await _queue(session, repository, background, indexer)


@router.get("/{repo_id}/files", response_model=FileListResponse)
async def list_files(
    repo_id: int,
    session: AsyncSession = Depends(get_session),
    search: Annotated[str | None, Query(max_length=200)] = None,
    language: Annotated[str | None, Query(max_length=40)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FileListResponse:
    await _require_repository(session, repo_id)
    filters = [RepositoryFile.repository_id == repo_id]
    if language:
        filters.append(RepositoryFile.language == language.strip().lower())
    if search and search.strip():
        escaped = (
            search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        filters.append(RepositoryFile.file_path.ilike(f"%{escaped}%", escape="\\"))
    total = await session.scalar(select(func.count()).select_from(RepositoryFile).where(*filters))
    rows = (
        await session.scalars(
            select(RepositoryFile)
            .where(*filters)
            .order_by(RepositoryFile.file_path, RepositoryFile.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return FileListResponse(
        items=[
            FileSummary(
                id=row.id,
                file_path=row.file_path,
                language=row.language,
                file_size=row.file_size,
                total_lines=row.total_lines,
                parse_strategy=row.parse_strategy,
            )
            for row in rows
        ],
        total=int(total or 0),
        limit=limit,
        offset=offset,
    )


@router.get("/{repo_id}/file", response_model=FileContentResponse)
async def read_file(
    repo_id: int,
    path: Annotated[str, Query(min_length=1, max_length=1000)],
    session: AsyncSession = Depends(get_session),
) -> FileContentResponse:
    await _require_repository(session, repo_id)
    stored = await session.scalar(
        select(RepositoryFile).where(
            RepositoryFile.repository_id == repo_id,
            RepositoryFile.file_path == path,
        )
    )
    if stored is None:
        raise HTTPException(status_code=404, detail="That file is not in the index.")
    repository = await session.get(Repository, repo_id)
    workspace = get_settings().workspace_root / str(repo_id)
    try:
        content = read_workspace_file(workspace, path)
    except WorkspacePathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError:
        if repository is None:
            raise HTTPException(status_code=404, detail="The indexed file is no longer in the workspace.") from None
        ref = repository.commit_hash or repository.branch
        try:
            content = await fetch_github_file(repository.owner, repository.name, ref, path)
        except (WorkspacePathError, FileNotFoundError):
            raise HTTPException(
                status_code=404,
                detail="The indexed file is no longer in the workspace.",
            ) from None
    return FileContentResponse(
        file_path=stored.file_path,
        language=stored.language,
        total_lines=stored.total_lines,
        parse_strategy=stored.parse_strategy,
        content=content,
    )


@router.get("/{repo_id}/chunks", response_model=ChunkListResponse)
async def list_chunks(
    repo_id: int,
    session: AsyncSession = Depends(get_session),
    file_path: Annotated[str | None, Query(max_length=1000)] = None,
    symbol_type: Annotated[str | None, Query(max_length=40)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ChunkListResponse:
    await _require_repository(session, repo_id)
    filters = [CodeChunk.repository_id == repo_id]
    if file_path and file_path.strip():
        filters.append(RepositoryFile.file_path == file_path.strip())
    if symbol_type and symbol_type.strip():
        filters.append(CodeChunk.symbol_type == symbol_type.strip())
    embedded = CodeChunk.embedding.is_not(None).label("embedded")
    joined = (
        select(CodeChunk, RepositoryFile.file_path, embedded)
        .join(
            RepositoryFile,
            (RepositoryFile.id == CodeChunk.file_id)
            & (RepositoryFile.repository_id == CodeChunk.repository_id),
        )
        .where(*filters)
        .options(defer(CodeChunk.embedding))
    )
    total = await session.scalar(select(func.count()).select_from(joined.subquery()))
    rows = (
        await session.execute(
            joined.order_by(RepositoryFile.file_path, CodeChunk.start_line, CodeChunk.end_line, CodeChunk.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return ChunkListResponse(
        items=[
            ChunkSummary(
                id=chunk.id,
                file_path=path,
                symbol_name=chunk.symbol_name,
                symbol_type=chunk.symbol_type,
                parent_name=chunk.parent_name,
                language=chunk.language,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                embedded=bool(is_embedded),
                code_content=chunk.code_content,
            )
            for chunk, path, is_embedded in rows
        ],
        total=int(total or 0),
    )


@router.get("/{repo_id}/languages", response_model=LanguageListResponse)
async def list_languages(
    repo_id: int,
    session: AsyncSession = Depends(get_session),
) -> LanguageListResponse:
    await _require_repository(session, repo_id)
    rows = (
        await session.execute(
            select(RepositoryFile.language, func.count())
            .where(RepositoryFile.repository_id == repo_id)
            .group_by(RepositoryFile.language)
            .order_by(func.count().desc(), RepositoryFile.language)
        )
    ).all()
    return LanguageListResponse(
        items=[LanguageCount(language=language, file_count=count) for language, count in rows]
    )


async def _queue(
    session: AsyncSession,
    repository: Repository,
    background: BackgroundTasks,
    indexer: Indexer,
) -> RepositorySummary:
    repository.indexing_status = "cloning"
    repository.error_message = None
    await session.commit()
    background.add_task(indexer, repository.id)
    return await _summary(session, repository)


def _limit(request: Request) -> None:
    host = request.client.host if request.client else "unknown"
    try:
        enforce_rate_limit(f"repository:{host}")
    except RateLimitExceeded:
        raise HTTPException(
            status_code=429,
            detail="Too many repository requests. Wait a minute and try again.",
        ) from None


async def _require_repository(session: AsyncSession, repo_id: int) -> Repository:
    repository = await session.get(Repository, repo_id)
    if repository is None:
        raise HTTPException(status_code=404, detail="Repository not found.")
    return repository


async def _summary(session: AsyncSession, repository: Repository) -> RepositorySummary:
    count = await session.scalar(
        select(func.count())
        .select_from(RepositoryFile)
        .where(RepositoryFile.repository_id == repository.id)
    )
    return _summary_from_row(repository, int(count or 0))


def _summary_from_row(repository: Repository, file_count: int) -> RepositorySummary:
    return RepositorySummary(
        id=repository.id,
        name=repository.name,
        owner=repository.owner,
        github_url=repository.github_url,
        branch=repository.branch,
        commit_hash=repository.commit_hash,
        indexing_status=repository.indexing_status,
        error_message=repository.error_message,
        file_count=file_count,
        created_at=repository.created_at,
        updated_at=repository.updated_at,
        last_indexed_at=repository.last_indexed_at,
    )


def _file_count_subquery():
    return (
        select(func.count(RepositoryFile.id))
        .where(RepositoryFile.repository_id == Repository.id)
        .scalar_subquery()
    )


async def _indexed_paths(session: AsyncSession, repo_id: int) -> list[IndexedPath]:
    rows = (
        await session.execute(
            select(RepositoryFile.file_path, RepositoryFile.language)
            .where(RepositoryFile.repository_id == repo_id)
            .order_by(RepositoryFile.file_path)
        )
    ).all()
    return [IndexedPath(path=path, language=language) for path, language in rows]


def _skipped(repository: Repository) -> dict[str, int]:
    summary = repository.index_summary or {}
    skipped = summary.get("skipped", {})
    if not isinstance(skipped, dict):
        return {}
    return {str(key): int(value) for key, value in skipped.items() if isinstance(value, int)}
