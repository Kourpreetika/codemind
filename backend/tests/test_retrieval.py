import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.api.search import get_embedder, get_reranker
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.main import app
from app.models import CodeChunk, Repository, RepositoryFile
from app.retrieval.rank import fuse_scores
from app.retrieval.service import search_repository

DIMENSIONS = 768


def test_fusion_uses_configured_weights_and_fills_a_missing_side_with_zero() -> None:
    fused = fuse_scores({1: 0.2, 2: 0.9}, {1: 4.0}, 0.7, 0.3)
    by_id = {item.chunk_id: item for item in fused}
    assert by_id[2].semantic_score == pytest.approx(1)
    assert by_id[2].keyword_score == pytest.approx(0)
    assert by_id[2].hybrid_score == pytest.approx(0.7)
    assert by_id[1].semantic_score == pytest.approx(0)
    assert by_id[1].keyword_score == pytest.approx(1)
    assert by_id[1].hybrid_score == pytest.approx(0.3)
    assert fused[0].chunk_id == 2


def test_equal_scores_normalize_to_one() -> None:
    fused = fuse_scores({7: 0.4, 8: 0.4}, {}, 0.7, 0.3)
    assert {item.semantic_score for item in fused} == {1.0}


async def test_function_name_and_paraphrase_return_the_matching_chunk() -> None:
    repository_id = await _insert_ready_repository()
    try:
        load_vector = _axis(0)
        save_vector = _axis(1)
        async with SessionLocal() as session:
            load_file = await _add_file(session, repository_id, "src/users.py", "users-hash")
            save_file = await _add_file(session, repository_id, "src/orders.py", "orders-hash")
            await session.commit()
            await session.refresh(load_file)
            await session.refresh(save_file)
            session.add_all(
                [
                    _chunk(
                        repository_id,
                        load_file.id,
                        "load_users",
                        "def load_users():\n    return fetch_accounts()",
                        "load-hash",
                        load_vector,
                    ),
                    _chunk(
                        repository_id,
                        save_file.id,
                        "save_order",
                        "def save_order():\n    persist_checkout()",
                        "save-hash",
                        save_vector,
                    ),
                ]
            )
            await session.commit()

        async def embed(texts: list[str]) -> list[list[float]]:
            assert len(texts) == 1
            return [load_vector]

        async with SessionLocal() as session:
            by_name = await search_repository(
                session,
                repository_id,
                "load_users",
                embedder=embed,
                reranker=None,
            )
            by_meaning = await search_repository(
                session,
                repository_id,
                "retrieve account records",
                embedder=embed,
                reranker=None,
            )

        assert by_name[0].symbol_name == "load_users"
        assert by_name[0].file_path == "src/users.py"
        assert by_name[0].start_line == 1
        assert by_meaning[0].symbol_name == "load_users"
        assert by_meaning[0].keyword_score == pytest.approx(0)
        assert by_meaning[0].semantic_score == pytest.approx(1)
    finally:
        await _delete_repository(repository_id)


async def test_rerank_can_change_the_hybrid_order() -> None:
    repository_id = await _insert_ready_repository()
    try:
        vector = _axis(0)
        async with SessionLocal() as session:
            file_row = await _add_file(session, repository_id, "src/users.py", "users-hash")
            await session.commit()
            await session.refresh(file_row)
            session.add_all(
                [
                    _chunk(repository_id, file_row.id, "load_users", "def load_users():\n    return 1", "load-hash", vector),
                    _chunk(
                        repository_id,
                        file_row.id,
                        "save_order",
                        "def save_order():\n    return 2",
                        "save-hash",
                        vector,
                        start_line=4,
                    ),
                ]
            )
            await session.commit()

        async def embed(texts: list[str]) -> list[list[float]]:
            return [vector for _ in texts]

        async def rerank(query: str, documents: list[str]) -> list[float]:
            assert query == "load_users"
            return [0.1 if "load_users" in document else 0.9 for document in documents]

        async with SessionLocal() as session:
            hits = await search_repository(
                session,
                repository_id,
                "load_users",
                embedder=embed,
                reranker=rerank,
            )
        assert hits[0].symbol_name == "save_order"
        assert hits[0].rerank_score == pytest.approx(0.9)
        assert hits[1].symbol_name == "load_users"
    finally:
        await _delete_repository(repository_id)


async def test_search_route_rejects_a_repository_that_is_not_ready() -> None:
    repository_id = await _insert_ready_repository(status="parsed")
    app.dependency_overrides[get_embedder] = lambda: _unused_embedder
    app.dependency_overrides[get_reranker] = lambda: None
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            missing = await client.post("/api/repositories/999999/search", json={"query": "load_users"})
            early = await client.post(
                f"/api/repositories/{repository_id}/search",
                json={"query": "   "},
            )
            blocked = await client.post(
                f"/api/repositories/{repository_id}/search",
                json={"query": "load_users"},
            )
        assert missing.status_code == 404
        assert early.status_code == 422
        assert blocked.status_code == 409
    finally:
        app.dependency_overrides.pop(get_embedder, None)
        app.dependency_overrides.pop(get_reranker, None)
        await _delete_repository(repository_id)


async def test_search_route_returns_the_named_function() -> None:
    repository_id = await _insert_ready_repository()
    load_vector = _axis(0)
    try:
        async with SessionLocal() as session:
            file_row = await _add_file(session, repository_id, "src/users.py", "users-hash")
            await session.commit()
            await session.refresh(file_row)
            session.add(
                _chunk(
                    repository_id,
                    file_row.id,
                    "load_users",
                    "def load_users():\n    return fetch_accounts()",
                    "load-hash",
                    load_vector,
                )
            )
            session.add(
                _chunk(
                    repository_id,
                    file_row.id,
                    "save_order",
                    "def save_order():\n    persist_checkout()",
                    "save-hash",
                    _axis(1),
                    start_line=4,
                )
            )
            await session.commit()

        async def embed(texts: list[str]) -> list[list[float]]:
            return [load_vector for _ in texts]

        app.dependency_overrides[get_embedder] = lambda: embed
        app.dependency_overrides[get_reranker] = lambda: None
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                f"/api/repositories/{repository_id}/search",
                json={"query": "load_users"},
            )
        assert response.status_code == 200
        body = response.json()
        assert body["items"][0]["symbol_name"] == "load_users"
        assert body["items"][0]["file_path"] == "src/users.py"
        assert body["items"][0]["start_line"] == 1
        assert "embedding" not in body["items"][0]
    finally:
        app.dependency_overrides.pop(get_embedder, None)
        app.dependency_overrides.pop(get_reranker, None)
        await _delete_repository(repository_id)


def _axis(index: int) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[index] = 1.0
    return vector


def _chunk(
    repository_id: int,
    file_id: int,
    name: str,
    code: str,
    content_hash: str,
    vector: list[float],
    start_line: int = 1,
) -> CodeChunk:
    return CodeChunk(
        repository_id=repository_id,
        file_id=file_id,
        symbol_name=name,
        symbol_type="function",
        language="python",
        code_content=code,
        start_line=start_line,
        end_line=start_line + 1,
        content_hash=content_hash,
        embedding=vector,
        embedding_model=get_settings().embedding_model,
    )


async def _add_file(
    session,
    repository_id: int,
    path: str,
    file_hash: str,
) -> RepositoryFile:
    stored = RepositoryFile(
        repository_id=repository_id,
        file_path=path,
        language="python",
        file_hash=file_hash,
        file_size=40,
        total_lines=2,
        parse_strategy="python_ast",
    )
    session.add(stored)
    return stored


async def _insert_ready_repository(status: str = "ready") -> int:
    name = f"repo-{uuid.uuid4().hex[:8]}"
    async with SessionLocal() as session:
        repository = Repository(
            name=name,
            owner="codemind-phase5",
            github_url=f"https://github.com/codemind-phase5/{name}",
            branch="main",
            indexing_status=status,
        )
        session.add(repository)
        await session.commit()
        await session.refresh(repository)
        return repository.id


async def _delete_repository(repository_id: int) -> None:
    async with SessionLocal() as session:
        await session.execute(delete(Repository).where(Repository.id == repository_id))
        await session.commit()


async def _unused_embedder(texts: list[str]) -> list[list[float]]:
    raise AssertionError(texts)
