from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.repositories import _file_count_subquery, _summary_from_row
from app.database.session import get_session
from app.models import ChatMessage, CodeChunk, Repository, RepositoryFile
from app.schemas.repository import StatsResponse

router = APIRouter(prefix="/stats")


@router.get("", response_model=StatsResponse)
async def get_stats(session: AsyncSession = Depends(get_session)) -> StatsResponse:
    repositories = await session.scalar(select(func.count()).select_from(Repository))
    files = await session.scalar(select(func.count()).select_from(RepositoryFile))
    chunks = await session.scalar(select(func.count()).select_from(CodeChunk))
    embedded = await session.scalar(
        select(func.count()).select_from(CodeChunk).where(CodeChunk.embedding.is_not(None))
    )
    questions = await session.scalar(
        select(func.count()).select_from(ChatMessage).where(ChatMessage.role == "user")
    )
    languages = (
        await session.scalars(
            select(RepositoryFile.language).distinct().order_by(RepositoryFile.language)
        )
    ).all()
    recent_rows = (
        await session.execute(
            select(Repository, _file_count_subquery())
            .order_by(Repository.created_at.desc())
            .limit(5)
        )
    ).all()
    return StatsResponse(
        repositories=int(repositories or 0),
        files=int(files or 0),
        chunks=int(chunks or 0),
        embedded=int(embedded or 0),
        questions=int(questions or 0),
        languages=list(languages),
        recent_repositories=[
            _summary_from_row(repository, int(count or 0)) for repository, count in recent_rows
        ],
    )
