"""Grounded questions over one indexed repository."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.rate_limit import RateLimitExceeded, enforce_rate_limit
from app.database.session import get_session
from app.embeddings.jina import embed_texts
from app.rag.service import AnswerError, Generator, answer_question, clear_history, delete_chat, list_history
from app.retrieval.rerank import rerank_texts
from app.retrieval.service import Embedder, Reranker
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    CitationResponse,
    HistoryDeleted,
    HistoryMessage,
    HistoryResponse,
    HistorySession,
)

router = APIRouter(prefix="/chat")


def get_chat_embedder() -> Embedder:
    return embed_texts


def get_chat_reranker() -> Reranker | None:
    from app.core.config import get_settings

    if not get_settings().rerank_enabled:
        return None
    return rerank_texts


def get_generator() -> Generator | None:
    return None


@router.post("", response_model=ChatResponse)
async def ask(
    body: ChatRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    embedder: Embedder = Depends(get_chat_embedder),
    reranker: Reranker | None = Depends(get_chat_reranker),
    generator: Generator | None = Depends(get_generator),
) -> ChatResponse:
    _limit(request)
    question = body.message.strip()
    if not question:
        raise HTTPException(status_code=422, detail="Enter a question.")
    try:
        result = await answer_question(
            session,
            body.repository_id,
            question,
            session_id=body.session_id,
            embedder=embedder,
            reranker=reranker,
            generator=generator,
        )
    except AnswerError as exc:
        raise HTTPException(status_code=_status_for(exc.message), detail=exc.message) from exc
    return ChatResponse(
        session_id=result.session_id,
        message_id=result.message_id,
        task=result.task,
        answer=result.answer,
        citations=[CitationResponse(**item.as_dict()) for item in result.citations],
    )


@router.get("/history", response_model=HistoryResponse)
async def history(
    repository_id: int | None = Query(default=None, gt=0),
    session: AsyncSession = Depends(get_session),
) -> HistoryResponse:
    chats = await list_history(session, repository_id)
    return HistoryResponse(
        items=[
            HistorySession(
                id=record.id,
                repository_id=record.repository_id,
                title=record.title,
                created_at=record.created_at,
                messages=[
                    HistoryMessage(
                        id=message.id,
                        role=message.role,
                        content=message.content,
                        citations=[
                            CitationResponse.model_validate(item)
                            for item in (message.citations or [])
                            if isinstance(item, dict)
                        ],
                        created_at=message.created_at,
                    )
                    for message in record.messages
                ],
            )
            for record in chats
        ]
    )


@router.delete("/history", response_model=HistoryDeleted)
async def remove_history(
    repository_id: int = Query(gt=0),
    session: AsyncSession = Depends(get_session),
) -> HistoryDeleted:
    deleted = await clear_history(session, repository_id)
    return HistoryDeleted(deleted=deleted)


@router.delete("/history/{session_id}", status_code=204)
async def remove_chat(
    session_id: int,
    session: AsyncSession = Depends(get_session),
) -> None:
    try:
        await delete_chat(session, session_id)
    except AnswerError as exc:
        raise HTTPException(status_code=_status_for(exc.message), detail=exc.message) from exc


def _status_for(message: str) -> int:
    if message in {"Repository not found.", "Chat session not found."}:
        return 404
    if message in {
        "The Gemini request failed.",
        "Gemini API key was rejected.",
        "The query embedding has the wrong dimension.",
    }:
        return 503
    return 409


def _limit(request: Request) -> None:
    host = request.client.host if request.client else "unknown"
    try:
        enforce_rate_limit(f"chat:{host}", limit=20)
    except RateLimitExceeded:
        raise HTTPException(
            status_code=429,
            detail="Too many questions. Wait a minute and try again.",
        ) from None
