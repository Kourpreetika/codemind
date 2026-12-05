import asyncio
import uuid
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.api.rate_limit import RateLimitExceeded, enforce_rate_limit
from app.api.repositories import get_indexer
from app.database.session import SessionLocal
from app.ingestion.filter import ScanResult, ScannedFile
from app.ingestion.pipeline import persist_snapshot
from app.main import app
from app.models import Repository, RepositoryFile


def test_rate_limit_blocks_after_the_threshold() -> None:
    key = f"test-{uuid.uuid4().hex}"
    for _ in range(2):
        enforce_rate_limit(key, limit=2, window_seconds=60)
    with pytest.raises(RateLimitExceeded):
        enforce_rate_limit(key, limit=2, window_seconds=60)


async def test_invalid_github_url_is_rejected() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/repositories/connect",
            json={"github_url": "https://example.com/not/github"},
        )
    assert response.status_code == 422


async def test_connect_indexes_with_the_injected_worker() -> None:
    async def fake_index(repository_id: int) -> None:
        async with SessionLocal() as session:
            repository = await session.get(Repository, repository_id)
            assert repository is not None
            repository.branch = "main"
            repository.commit_hash = "abc1234"
            repository.indexing_status = "analyzed"
            repository.last_indexed_at = datetime.now(timezone.utc)
            repository.index_summary = {"skipped": {"secret": 1}, "indexed_file_count": 1}
            session.add(
                RepositoryFile(
                    repository_id=repository_id,
                    file_path="README.md",
                    language="markdown",
                    file_hash="a" * 64,
                    file_size=11,
                    total_lines=1,
                    parse_strategy="pending",
                )
            )
            await session.commit()

    app.dependency_overrides[get_indexer] = lambda: fake_index
    name = f"repo-{uuid.uuid4().hex[:8]}"
    repository_id: int | None = None
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            created = await client.post(
                "/api/repositories/connect",
                json={"github_url": f"https://github.com/codemind-phase2/{name}"},
            )
            assert created.status_code == 202
            repository_id = created.json()["id"]
            status = await _wait_for_status(client, repository_id, "analyzed")
            assert status["commit_hash"] == "abc1234"
            assert status["skipped"]["secret"] == 1

            again = await client.post(
                "/api/repositories/connect",
                json={"github_url": f"https://github.com/codemind-phase2/{name}"},
            )
            assert again.status_code == 200
            assert again.json()["id"] == repository_id

            files = await client.get(f"/api/repositories/{repository_id}/files")
            assert files.status_code == 200
            assert files.json()["total"] == 1
            assert files.json()["items"][0]["file_path"] == "README.md"

            languages = await client.get(f"/api/repositories/{repository_id}/languages")
            assert languages.json()["items"] == [{"language": "markdown", "file_count": 1}]

            detail = await client.get(f"/api/repositories/{repository_id}")
            assert detail.json()["structure"]["file_count"] == 1
            assert detail.json()["structure"]["folder_tree"][0]["name"] == "README.md"

            missing = await client.get(
                f"/api/repositories/{repository_id}/file",
                params={"path": ".env"},
            )
            assert missing.status_code == 404

            traversal = await client.get(
                f"/api/repositories/{repository_id}/file",
                params={"path": "../.env"},
            )
            assert traversal.status_code == 404

            stats = await client.get("/api/stats")
            assert stats.status_code == 200
            assert stats.json()["repositories"] >= 1
    finally:
        app.dependency_overrides.pop(get_indexer, None)
        if repository_id is not None:
            await _delete_repository(repository_id)


async def test_persist_snapshot_updates_and_removes_files() -> None:
    repository_id = await _insert_repository()
    try:
        first = ScanResult(
            files=[
                ScannedFile("src/app.py", "python", "b" * 64, 12, 2),
                ScannedFile("README.md", "markdown", "c" * 64, 8, 1),
            ]
        )
        await persist_snapshot(repository_id, branch="main", commit_hash="d" * 40, scan=first)
        changed = ScanResult(
            files=[ScannedFile("src/app.py", "python", "e" * 64, 20, 4)],
            skipped={"size": 2},
        )
        await persist_snapshot(repository_id, branch="dev", commit_hash="f" * 40, scan=changed)

        async with SessionLocal() as session:
            repository = await session.get(Repository, repository_id)
            assert repository is not None
            assert repository.indexing_status == "analyzed"
            assert repository.branch == "dev"
            assert repository.index_summary is not None
            assert repository.index_summary["skipped"] == {"size": 2}
            rows = (
                await session.scalars(
                    select(RepositoryFile)
                    .where(RepositoryFile.repository_id == repository_id)
                    .order_by(RepositoryFile.file_path)
                )
            ).all()
            assert [row.file_path for row in rows] == ["src/app.py"]
            assert rows[0].file_hash == "e" * 64
            assert rows[0].parse_strategy == "pending"
            assert rows[0].total_lines == 4
    finally:
        await _delete_repository(repository_id)


async def _wait_for_status(client: AsyncClient, repository_id: int, status: str) -> dict:
    last: dict = {}
    for _ in range(30):
        response = await client.get(f"/api/repositories/{repository_id}/status")
        assert response.status_code == 200
        last = response.json()
        if last["indexing_status"] == status:
            return last
        await asyncio.sleep(0.05)
    raise AssertionError(last)


async def _insert_repository() -> int:
    name = f"repo-{uuid.uuid4().hex[:8]}"
    async with SessionLocal() as session:
        repository = Repository(
            name=name,
            owner="codemind-phase2",
            github_url=f"https://github.com/codemind-phase2/{name}",
            branch="main",
            indexing_status="cloning",
        )
        session.add(repository)
        await session.commit()
        await session.refresh(repository)
        return repository.id


async def _delete_repository(repository_id: int) -> None:
    async with SessionLocal() as session:
        await session.execute(delete(Repository).where(Repository.id == repository_id))
        await session.commit()
