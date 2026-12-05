from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.orm import configure_mappers

from app.api.health import parse_vector_dimensions
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.main import app
from app.models import CodeChunk, Repository

EXPECTED_INDEXES = {
    "repositories_github_url_key",
    "repositories_created_at_idx",
    "repository_files_repo_path_key",
    "repository_files_id_repository_key",
    "repository_files_repository_language_idx",
    "code_chunks_identity_key",
    "code_chunks_repository_id_idx",
    "code_chunks_symbol_name_idx",
    "code_chunks_content_tsv_idx",
    "code_chunks_embedding_hnsw_idx",
    "chat_sessions_repository_id_idx",
    "chat_messages_session_created_idx",
}


def test_models_map_application_tables() -> None:
    configure_mappers()
    assert Repository.__tablename__ == "repositories"
    assert CodeChunk.__tablename__ == "code_chunks"


def test_parse_vector_dimensions() -> None:
    assert parse_vector_dimensions("vector(768)") == 768
    assert parse_vector_dimensions("public.vector(768)") == 768
    assert parse_vector_dimensions(None) is None
    assert parse_vector_dimensions("text") is None


def test_sync_database_url_uses_psycopg() -> None:
    url = get_settings().database_url_sync
    assert url.startswith("postgresql+psycopg://")
    assert "asyncpg" not in url


async def test_health_reports_ready_database() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "codemind-ai"
    assert body["phase"] == 8
    assert body["database"]["connected"] is True
    assert body["database"]["pgvector"] is True
    assert body["database"]["embedding_dimensions"] == 768
    assert body["database"]["embedding_dimensions_match"] is True
    assert all(body["database"]["tables"].values())


async def test_schema_indexes_and_extension() -> None:
    async with SessionLocal() as session:
        indexes = (
            await session.execute(
                text("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'")
            )
        ).scalars().all()
        extension = (
            await session.execute(
                text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
            )
        ).scalar_one_or_none()

    missing = EXPECTED_INDEXES - set(indexes)
    assert missing == set()
    assert extension == "vector"


async def test_unknown_route_returns_404() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/does-not-exist")
    assert response.status_code == 404
