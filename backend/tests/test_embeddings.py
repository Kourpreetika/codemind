import json
import uuid

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.embeddings.jina import EmbeddingError, embed_texts, vectors_from_payload
from app.embeddings.service import embed_pending_chunks, embedding_input
from app.main import app
from app.models import CodeChunk, Repository, RepositoryFile

DIMENSIONS = 768


def test_embedding_input_keeps_the_path_and_stops_at_the_character_limit() -> None:
    text = embedding_input("src/app.py", "hello", "return 1", 12)
    assert text.startswith("src/app.py")
    assert len(text) == 12


def test_vectors_are_ordered_by_index_and_checked_for_dimension() -> None:
    payload = {
        "data": [
            {"index": 1, "embedding": [0.2] * DIMENSIONS},
            {"index": 0, "embedding": [0.1] * DIMENSIONS},
        ]
    }
    vectors = vectors_from_payload(payload, 2, DIMENSIONS)
    assert vectors[0][0] == pytest.approx(0.1)
    assert vectors[1][0] == pytest.approx(0.2)
    with pytest.raises(EmbeddingError, match="dimension 2"):
        vectors_from_payload({"data": [{"index": 0, "embedding": [1, 2]}]}, 1, DIMENSIONS)


async def test_missing_api_key_uses_the_local_model_and_skips_jina(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []

    def local(texts: list[str], model_name: str, dimensions: int) -> list[list[float]]:
        seen.append(texts)
        assert model_name == get_settings().embedding_model
        return [[0.5] * dimensions for _ in texts]

    monkeypatch.setattr("app.embeddings.jina.embed_texts_locally", local)

    def explode(request: httpx.Request) -> httpx.Response:
        raise AssertionError(request.url)

    vectors = await embed_texts(["hello"], transport=httpx.MockTransport(explode))
    assert seen == [["hello"]]
    assert len(vectors[0]) == DIMENSIONS
    assert vectors[0][0] == pytest.approx(0.5)


async def test_jina_client_sends_the_code_model_and_rejects_a_bad_key() -> None:
    settings = get_settings()
    settings.jina_api_key = "test-key"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://api.jina.ai/v1/embeddings"
        assert request.headers["authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == settings.embedding_model
        assert body["embedding_type"] == "float"
        assert body["truncate"] is True
        assert body["input"] == ["src/app.py hello\nreturn 1", "second"]
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.4] * DIMENSIONS},
                    {"index": 0, "embedding": [0.3] * DIMENSIONS},
                ]
            },
        )

    try:
        vectors = await embed_texts(
            ["src/app.py hello\nreturn 1", "second"],
            transport=httpx.MockTransport(handler),
        )
        assert vectors[0][0] == pytest.approx(0.3)
        with pytest.raises(EmbeddingError, match="rejected"):
            await embed_texts(["hello"], transport=httpx.MockTransport(lambda request: httpx.Response(401)))
    finally:
        settings.jina_api_key = ""


async def test_pending_chunks_are_stored_once_and_then_skipped() -> None:
    repository_id = await _insert_repository()
    calls: list[list[str]] = []

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        calls.append(texts)
        return [[0.25] * DIMENSIONS for _ in texts]

    try:
        async with SessionLocal() as session:
            stored = RepositoryFile(
                repository_id=repository_id,
                file_path="app.py",
                language="python",
                file_hash="a" * 64,
                file_size=20,
                total_lines=1,
                parse_strategy="python_ast",
            )
            session.add(stored)
            await session.commit()
            await session.refresh(stored)
            session.add(
                CodeChunk(
                    repository_id=repository_id,
                    file_id=stored.id,
                    symbol_name="hello",
                    symbol_type="function",
                    language="python",
                    code_content="def hello():\n    return 1",
                    start_line=1,
                    end_line=2,
                    content_hash="b" * 64,
                )
            )
            await session.commit()

        await embed_pending_chunks(repository_id, fake_embed)
        await embed_pending_chunks(repository_id, fake_embed)

        async with SessionLocal() as session:
            repository = await session.get(Repository, repository_id)
            chunk = await session.scalar(select(CodeChunk).where(CodeChunk.repository_id == repository_id))
            assert repository is not None
            assert repository.indexing_status == "ready"
            assert repository.index_summary is not None
            assert repository.index_summary["embedded_count"] == 1
            assert repository.index_summary["embedding_model"] == get_settings().embedding_model
            assert chunk is not None
            assert chunk.embedding_model == get_settings().embedding_model
            stored_vector = list(chunk.embedding)
            assert len(stored_vector) == DIMENSIONS
            assert stored_vector[0] == pytest.approx(0.25)
            chunk.embedding_model = "old-model"
            await session.commit()

        await embed_pending_chunks(repository_id, fake_embed)

        assert len(calls) == 2
        assert calls[0] == ["app.py hello\ndef hello():\n    return 1"]
        assert calls[1] == calls[0]

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            detail = await client.get(f"/api/repositories/{repository_id}")
            assert detail.status_code == 200
            assert detail.json()["embedded_count"] == 1
            assert detail.json()["indexing_status"] == "ready"
            listed = await client.get(f"/api/repositories/{repository_id}/chunks")
            assert listed.json()["items"][0]["embedded"] is True
            stats = await client.get("/api/stats")
            assert stats.json()["embedded"] >= 1
    finally:
        await _delete_repository(repository_id)


async def _insert_repository() -> int:
    name = f"repo-{uuid.uuid4().hex[:8]}"
    async with SessionLocal() as session:
        repository = Repository(
            name=name,
            owner="codemind-phase4",
            github_url=f"https://github.com/codemind-phase4/{name}",
            branch="main",
            indexing_status="parsed",
        )
        session.add(repository)
        await session.commit()
        await session.refresh(repository)
        return repository.id


async def _delete_repository(repository_id: int) -> None:
    async with SessionLocal() as session:
        await session.execute(delete(Repository).where(Repository.id == repository_id))
        await session.commit()
