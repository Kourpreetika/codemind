from typing import Literal

from pydantic import BaseModel, Field


class HealthCheck(BaseModel):
    name: str
    ok: bool
    detail: str


class DatabaseHealth(BaseModel):
    connected: bool
    postgres_version: str | None = None
    pgvector: bool
    pgvector_version: str | None = None
    embedding_dimensions: int | None = None
    embedding_dimensions_match: bool
    tables: dict[str, bool]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    phase: int
    checks: list[HealthCheck]
    database: DatabaseHealth


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody = Field(
        examples=[{"code": "internal_error", "message": "An unexpected error occurred."}]
    )
