from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.constants import DEFAULT_EMBEDDING_DIMENSIONS

_REPO_ROOT = Path(__file__).resolve().parents[3]
_BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime configuration. Secrets stay in the environment, never in code."""

    model_config = SettingsConfigDict(
        env_file=(
            _REPO_ROOT / ".env",
            _BACKEND_ROOT / ".env",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://codemind:codemind@localhost:5433/codemind"
    backend_host: str = "127.0.0.1"
    backend_port: int = 8010
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    embedding_provider: str = "jina"
    embedding_model: str = "jina-embeddings-v2-base-code"
    embedding_dimensions: int = Field(default=DEFAULT_EMBEDDING_DIMENSIONS, gt=0)
    jina_api_key: str = ""
    embedding_batch_size: int = Field(default=16, gt=0, le=128)
    embedding_max_characters: int = Field(default=16_000, gt=100)

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_max_output_tokens: int = Field(default=2048, gt=64, le=8192)
    gemini_context_characters: int = Field(default=12_000, gt=500)

    clone_workspace_dir: str = "workspace/repos"
    clone_timeout_seconds: int = Field(default=120, gt=0)
    max_file_size_bytes: int = Field(default=1_048_576, gt=0)
    max_indexed_files: int = Field(default=5_000, gt=0)
    chunk_line_limit: int = Field(default=120, gt=10, le=2_000)
    chunk_overlap_lines: int = Field(default=15, ge=0, le=200)
    github_token: str = ""

    retrieval_semantic_weight: float = Field(default=0.7, ge=0, le=1)
    retrieval_keyword_weight: float = Field(default=0.3, ge=0, le=1)
    retrieval_candidate_limit: int = Field(default=20, gt=0, le=100)
    retrieval_result_limit: int = Field(default=8, gt=0, le=20)
    retrieval_min_similarity: float = Field(default=0.35, ge=0, le=1)
    rerank_enabled: bool = True
    rerank_model: str = "jinaai/jina-reranker-v1-tiny-en"
    rerank_candidate_limit: int = Field(default=12, gt=0, le=20)

    @property
    def workspace_root(self) -> Path:
        path = Path(self.clone_workspace_dir)
        if not path.is_absolute():
            path = _REPO_ROOT / path
        return path.resolve()

    @property
    def uses_ssl(self) -> bool:
        url = self.database_url
        return "sslmode=require" in url or "neon.tech" in url

    @property
    def async_database_url(self) -> str:
        """asyncpg URL. Hosted Postgres URLs often use the postgres:// scheme."""
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url.removeprefix("postgres://")
        if url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url.removeprefix("postgresql://")
        return _without_driver_query(url)

    @property
    def database_url_sync(self) -> str:
        """SQLAlchemy URL for Alembic, which uses a synchronous driver."""
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql://" + url.removeprefix("postgres://")
        if url.startswith("postgresql+asyncpg://"):
            return "postgresql+psycopg://" + url.removeprefix("postgresql+asyncpg://")
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url.removeprefix("postgresql://")
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


def _without_driver_query(url: str) -> str:
    if "?" not in url:
        return url
    base, query = url.split("?", 1)
    kept = [
        part
        for part in query.split("&")
        if part and not part.startswith(("sslmode=", "channel_binding="))
    ]
    if not kept:
        return base
    return f"{base}?{'&'.join(kept)}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
