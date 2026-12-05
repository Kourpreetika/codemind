from datetime import datetime

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    repository_id: int = Field(gt=0)
    message: str = Field(min_length=1, max_length=4_000)
    session_id: int | None = Field(default=None, gt=0)


class CitationResponse(BaseModel):
    file_path: str
    symbol_name: str | None
    start_line: int
    end_line: int
    language: str
    code_content: str


class ChatResponse(BaseModel):
    session_id: int
    message_id: int
    task: str
    answer: str
    citations: list[CitationResponse]


class HistoryMessage(BaseModel):
    id: int
    role: str
    content: str
    citations: list[CitationResponse]
    created_at: datetime


class HistorySession(BaseModel):
    id: int
    repository_id: int
    title: str
    created_at: datetime
    messages: list[HistoryMessage]


class HistoryResponse(BaseModel):
    items: list[HistorySession]


class HistoryDeleted(BaseModel):
    deleted: int
