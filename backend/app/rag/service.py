"""Retrieve context, then ask Gemini or quote the source locally."""

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import ChatMessage, ChatSession, CodeChunk, Repository, RepositoryFile
from app.rag.gemini import Draft, GeminiError, generate_with_gemini
from app.rag.local import _overlap, asks_about_saving, generate_locally
from app.rag.prompt import Task, classify_question
from app.retrieval.service import Embedder, Reranker, SearchError, SearchHit, search_repository

logger = logging.getLogger(__name__)

Generator = Callable[[Task, str, list[SearchHit]], Awaitable[Draft]]


class AnswerError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class Citation:
    file_path: str
    symbol_name: str | None
    start_line: int
    end_line: int
    language: str
    code_content: str

    def as_dict(self) -> dict:
        return {
            "file_path": self.file_path,
            "symbol_name": self.symbol_name,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "language": self.language,
            "code_content": self.code_content,
        }


@dataclass(frozen=True)
class Answer:
    session_id: int
    message_id: int
    task: Task
    answer: str
    citations: list[Citation]


async def answer_question(
    session: AsyncSession,
    repository_id: int,
    question: str,
    *,
    session_id: int | None = None,
    embedder: Embedder | None = None,
    reranker: Reranker | None = None,
    generator: Generator | None = None,
) -> Answer:
    repository = await session.get(Repository, repository_id)
    if repository is None:
        raise AnswerError("Repository not found.")
    if repository.indexing_status != "ready":
        raise AnswerError("Index this repository before asking a question.")
    chat = await _session_for(session, repository_id, question, session_id)
    session.add(ChatMessage(session_id=chat.id, role="user", content=question, citations=None))
    task = classify_question(question)
    try:
        hits = await search_repository(
            session,
            repository_id,
            question,
            limit=get_settings().retrieval_candidate_limit,
            embedder=embedder,
            reranker=reranker,
        )
    except SearchError as exc:
        raise AnswerError(exc.message) from exc
    useful = [hit for hit in hits if is_useful_hit(hit)]
    chosen = await _with_related_chunks(session, repository_id, question, useful or hits[:1])
    if not chosen:
        draft = Draft(answer="Nothing in this repository answers that.", cited=[])
    else:
        draft = await _draft(task, question, chosen, generator)
    citations = _citations(chosen, draft)
    stored = ChatMessage(
        session_id=chat.id,
        role="assistant",
        content=draft.answer,
        citations=[item.as_dict() for item in citations],
    )
    session.add(stored)
    await session.commit()
    await session.refresh(stored)
    logger.info("answered repository %s task=%s citations=%s", repository_id, task, len(citations))
    return Answer(
        session_id=chat.id,
        message_id=stored.id,
        task=task,
        answer=draft.answer,
        citations=citations,
    )


def is_useful_hit(hit: SearchHit) -> bool:
    settings = get_settings()
    return hit.keyword_score > 0 or hit.semantic_similarity >= settings.retrieval_min_similarity


async def _with_related_chunks(
    session: AsyncSession,
    repository_id: int,
    question: str,
    hits: list[SearchHit],
) -> list[SearchHit]:
    """Pull other overlapping pieces from the same files so the answer can cover the whole topic."""
    if not hits or not any(is_useful_hit(hit) for hit in hits):
        return hits
    paths = {hit.file_path for hit in hits}
    rows = (
        await session.execute(
            select(CodeChunk, RepositoryFile.file_path)
            .join(
                RepositoryFile,
                (RepositoryFile.id == CodeChunk.file_id)
                & (RepositoryFile.repository_id == CodeChunk.repository_id),
            )
            .where(CodeChunk.repository_id == repository_id, RepositoryFile.file_path.in_(paths))
        )
    ).all()
    known = {hit.chunk_id for hit in hits}
    extras: list[tuple[int, SearchHit]] = []
    for chunk, path in rows:
        if chunk.id in known:
            continue
        text = f"{chunk.code_content} {path} {chunk.symbol_name or ''}"
        overlap = _overlap(question, text)
        if overlap <= 0:
            continue
        extras.append(
            (
                overlap,
                SearchHit(
                    chunk_id=chunk.id,
                    file_path=path,
                    symbol_name=chunk.symbol_name,
                    symbol_type=chunk.symbol_type,
                    parent_name=chunk.parent_name,
                    language=chunk.language,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    code_content=chunk.code_content,
                    semantic_score=0.0,
                    keyword_score=1.0,
                    hybrid_score=0.5,
                    semantic_similarity=1.0,
                    rerank_score=None,
                ),
            )
        )
    write_hits: list[SearchHit] = []
    if asks_about_saving(question):
        write_rows = (
            await session.execute(
                select(CodeChunk, RepositoryFile.file_path)
                .join(
                    RepositoryFile,
                    (RepositoryFile.id == CodeChunk.file_id)
                    & (RepositoryFile.repository_id == CodeChunk.repository_id),
                )
                .where(
                    CodeChunk.repository_id == repository_id,
                    CodeChunk.code_content.op("~")(
                        r"prisma\.[A-Za-z0-9_]+\.(create|createMany|update|updateMany)\("
                    ),
                )
                .limit(40)
            )
        ).all()
        seen_files: set[str] = set()
        ranked = sorted(write_rows, key=lambda item: (".create" in item[0].code_content, item[1]), reverse=True)
        for chunk, path in ranked:
            if chunk.id in known or path in seen_files:
                continue
            seen_files.add(path)
            known.add(chunk.id)
            write_hits.append(_hit_from_chunk(chunk, path))
            if len(write_hits) == 5:
                break
        page_rows = (
            await session.execute(
                select(CodeChunk, RepositoryFile.file_path)
                .join(
                    RepositoryFile,
                    (RepositoryFile.id == CodeChunk.file_id)
                    & (RepositoryFile.repository_id == CodeChunk.repository_id),
                )
                .where(
                    CodeChunk.repository_id == repository_id,
                    CodeChunk.code_content.op("~")(r"const body = \{"),
                    CodeChunk.code_content.op("~")(r'method:\s*"(POST|PATCH|PUT)"'),
                )
                .limit(20)
            )
        ).all()
        for chunk, path in page_rows:
            if chunk.id in known or path in seen_files:
                continue
            seen_files.add(path)
            known.add(chunk.id)
            write_hits.append(_hit_from_chunk(chunk, path))
            if len(write_hits) == 7:
                break
    extras.sort(key=lambda item: item[0], reverse=True)
    return [*write_hits, *hits, *[hit for _overlap_count, hit in extras[:8]]]


def _hit_from_chunk(chunk: CodeChunk, path: str) -> SearchHit:
    return SearchHit(
        chunk_id=chunk.id,
        file_path=path,
        symbol_name=chunk.symbol_name,
        symbol_type=chunk.symbol_type,
        parent_name=chunk.parent_name,
        language=chunk.language,
        start_line=chunk.start_line,
        end_line=chunk.end_line,
        code_content=chunk.code_content,
        semantic_score=0.0,
        keyword_score=1.0,
        hybrid_score=0.5,
        semantic_similarity=1.0,
        rerank_score=None,
    )


async def _draft(
    task: Task,
    question: str,
    hits: list[SearchHit],
    generator: Generator | None,
) -> Draft:
    if generator is not None:
        return await generator(task, question, hits)
    settings = get_settings()
    if settings.gemini_api_key.strip():
        try:
            return await generate_with_gemini(task, question, hits)
        except GeminiError as exc:
            raise AnswerError(exc.message) from exc
    return generate_locally(task, question, hits)


def _citations(hits: list[SearchHit], draft: Draft) -> list[Citation]:
    if not draft.cited:
        return []
    chosen = draft.cited
    citations = []
    for number in chosen:
        if number < 1 or number > len(hits):
            continue
        hit = hits[number - 1]
        citations.append(
            Citation(
                file_path=hit.file_path,
                symbol_name=hit.symbol_name,
                start_line=hit.start_line,
                end_line=hit.end_line,
                language=hit.language,
                code_content=hit.code_content,
            )
        )
    return citations


async def _session_for(
    session: AsyncSession,
    repository_id: int,
    question: str,
    session_id: int | None,
) -> ChatSession:
    if session_id is not None:
        chat = await session.get(ChatSession, session_id)
        if chat is None or chat.repository_id != repository_id:
            raise AnswerError("Chat session not found.")
        return chat
    title = question.strip().replace("\n", " ")
    if len(title) > 80:
        title = title[:77] + "..."
    chat = ChatSession(repository_id=repository_id, title=title)
    session.add(chat)
    await session.flush()
    return chat


@dataclass(frozen=True)
class HistoryRecord:
    id: int
    repository_id: int
    title: str
    created_at: datetime
    messages: list[ChatMessage]


async def list_history(session: AsyncSession, repository_id: int | None) -> list[HistoryRecord]:
    statement = select(ChatSession).order_by(ChatSession.created_at.desc()).limit(20)
    if repository_id is not None:
        statement = statement.where(ChatSession.repository_id == repository_id)
    chats = list((await session.scalars(statement)).all())
    if not chats:
        return []
    ids = [chat.id for chat in chats]
    messages = (
        await session.scalars(
            select(ChatMessage).where(ChatMessage.session_id.in_(ids)).order_by(ChatMessage.created_at)
        )
    ).all()
    grouped: dict[int, list[ChatMessage]] = {chat.id: [] for chat in chats}
    for message in messages:
        grouped.setdefault(message.session_id, []).append(message)
    return [
        HistoryRecord(
            id=chat.id,
            repository_id=chat.repository_id,
            title=chat.title,
            created_at=chat.created_at,
            messages=grouped.get(chat.id, []),
        )
        for chat in chats
    ]


async def clear_history(session: AsyncSession, repository_id: int) -> int:
    result = await session.execute(delete(ChatSession).where(ChatSession.repository_id == repository_id))
    await session.commit()
    return int(result.rowcount or 0)


async def delete_chat(session: AsyncSession, session_id: int) -> None:
    chat = await session.get(ChatSession, session_id)
    if chat is None:
        raise AnswerError("Chat session not found.")
    await session.delete(chat)
    await session.commit()
