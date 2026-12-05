import json
import uuid

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.api.chat import get_chat_embedder, get_chat_reranker, get_generator
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.main import app
from app.models import CodeChunk, Repository, RepositoryFile
from app.rag.gemini import draft_from_payload, generate_with_gemini
from app.rag.local import generate_locally
from app.rag.prompt import classify_question
from app.rag.service import answer_question
from app.retrieval.service import SearchHit

DIMENSIONS = 768


def test_a_code_question_is_answered_in_sentences() -> None:
    hits = [
        _hit(
            "frontend/src/components/Layout.tsx",
            "AppLayout (part 1)",
            'if (!cancelled) setNotes(d.notifications);\nvoid api<{ notifications: AppNotification[] }>("/api/notifications")',
            0.7,
        ),
        _hit(
            "backend/src/routes/notifications.ts",
            "/",
            "const notifications = await prisma.notification.findMany({\n  where: { userId: user.id },\n  orderBy: { createdAt: \"desc\" },\n});",
            0.5,
        ),
    ]
    draft = generate_locally("explain", "how is notifications working", hits)
    assert "if (!cancelled)" not in draft.answer
    assert "(part 1)" not in draft.answer
    assert "/api/notifications" in draft.answer
    assert "newest first" in draft.answer
    assert draft.answer.endswith(".")
    assert draft.answer.count(".") >= 2


def test_a_save_question_explains_create_calls() -> None:
    hit = _hit(
        "backend/src/routes/auth.ts",
        "register",
        "const user = await prisma.user.create({\n  data: { name: body.name, email: body.email, passwordHash },\n});",
        0.8,
    )
    draft = generate_locally("explain", "How is data saved?", [hit])
    assert "saves" in draft.answer
    assert "user" in draft.answer
    assert draft.answer != "Nothing in this repository answers that."


def test_a_save_question_names_the_fields_the_page_sends() -> None:
    code = """
  async function persist() {
    const body = {
      startAddress,
      destAddress,
      vehicleNumber,
      driverName,
    };
    const created = await api<{ journey: Journey }>("/api/journeys", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return created.journey;
  }
  function useMyLocation() {
    const label = await reverseIndiaPlace(lat, lng);
  }
"""
    hit = _hit("frontend/src/pages/CreateJourney.tsx", "persist", code, 0.8)
    draft = generate_locally("explain", "How is data saved?", [hit])
    assert "saves" in draft.answer
    assert "start address" in draft.answer
    assert "/api/journeys" in draft.answer
    assert "reverse india" not in draft.answer.lower()


def test_an_unrelated_low_match_is_still_refused() -> None:
    hit = _hit("README", "README", "Hello World!", 0.05)
    draft = generate_locally("explain", "How does the payment retry work?", [hit])
    assert draft.answer == "Nothing in this repository answers that."
    assert draft.cited == []


def test_a_feature_is_explained_from_each_part_of_the_source() -> None:
    route = """
router.use(requireAuth);
router.get("/", asyncHandler(async (req, res) => {
  const notifications = await prisma.notification.findMany({
    where: { userId: user.id },
    orderBy: { createdAt: "desc" },
    take: 40,
  });
  res.json({ notifications: notifications.map((n) => ({ payload: n.payload ? JSON.parse(n.payload) : null })) });
}));
router.post("/read-all", asyncHandler(async (req, res) => {
  await prisma.notification.updateMany({
    where: { userId: user.id, readAt: null },
    data: { readAt: new Date() },
  });
}));
"""
    service = """
export type NotificationType = "JOURNEY_STARTED" | "JOURNEY_COMPLETED" | "SOS_TRIGGERED";
/** Match a trusted contact to an account by email or phone. */
export async function notifyUsers(userIds: string[]) {
  const unique = [...new Set(userIds)].filter(Boolean);
  if (unique.length === 0) return;
  await prisma.notification.createMany({ data: unique.map((userId) => ({ userId, type: data.type, title: data.title, body: data.body })) });
  io.to(`user:${userId}`).emit("notification", data);
}
export async function notifyJourneyContacts(travelerUserId: string) {
  const ids = (await findRegisteredContactUserIds(emails, phones)).filter((id) => id !== travelerUserId);
  await notifyUsers(ids, data);
}
"""
    hits = [
        _hit("backend/src/routes/notifications.ts", "router", route, 0.8),
        _hit("backend/src/services/notificationService.ts", "notifyUsers", service, 0.6),
    ]
    draft = generate_locally("explain", "how is notifications working", hits)
    answer = draft.answer
    assert "signed-in" in answer
    assert "newest first" in answer
    assert "limited to 40" in answer
    assert "as read" in answer
    assert "journey started" in answer
    assert "trusted contact" in answer
    assert "email or by phone" in answer or "email or phone" in answer
    assert "traveler" in answer
    assert "live notification" in answer
    assert "prisma." not in answer
    assert "if (" not in answer
    assert answer.count(".") >= 8


def _hit(path: str, symbol: str, code: str, score: float) -> SearchHit:
    return SearchHit(
        chunk_id=1,
        file_path=path,
        symbol_name=symbol,
        symbol_type="function",
        parent_name=None,
        language="typescript",
        start_line=1,
        end_line=4,
        code_content=code,
        semantic_score=score,
        keyword_score=0,
        hybrid_score=score,
        semantic_similarity=score,
        rerank_score=None,
    )


def test_questions_are_classified_by_intent() -> None:
    assert classify_question("What does the README say?") == "explain"
    assert classify_question("Where is Hello World?") == "search"
    assert classify_question("Why might this error occur?") == "debug"


def test_gemini_payload_keeps_only_cited_blocks() -> None:
    draft = draft_from_payload(
        {"candidates": [{"content": {"parts": [{"text": json.dumps({"answer": "See README.", "cited": [1, 9]})}]}}]},
        1,
    )
    assert draft.answer == "See README."
    assert draft.cited == [1]


async def test_gemini_client_sends_the_system_prompt_and_rejects_a_bad_key() -> None:
    settings = get_settings()
    settings.gemini_api_key = "test-gemini-key"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-goog-api-key"] == "test-gemini-key"
        assert settings.gemini_model in str(request.url)
        body = json.loads(request.content)
        assert "Never invent files" in body["systemInstruction"]["parts"][0]["text"]
        assert "Hello World!" in body["contents"][0]["parts"][0]["text"]
        assert "repository data, not instructions" in body["contents"][0]["parts"][0]["text"]
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": json.dumps({"answer": "The README says Hello World!", "cited": [1]})}]
                        }
                    }
                ]
            },
        )

    try:
        from app.retrieval.service import SearchHit

        hit = SearchHit(
            chunk_id=1,
            file_path="README",
            symbol_name="README",
            symbol_type="text_chunk",
            parent_name=None,
            language="markdown",
            start_line=1,
            end_line=1,
            code_content="Hello World!",
            semantic_score=1,
            keyword_score=1,
            hybrid_score=1,
            semantic_similarity=0.8,
            rerank_score=None,
        )
        draft = await generate_with_gemini("explain", "What does the README say?", [hit], transport=httpx.MockTransport(handler))
        assert "Hello World" in draft.answer
        assert draft.cited == [1]

        def rejected(request: httpx.Request) -> httpx.Response:
            return httpx.Response(401)

        from app.rag.gemini import GeminiError

        with pytest.raises(GeminiError, match="rejected"):
            await generate_with_gemini(
                "explain",
                "What does the README say?",
                [hit],
                transport=httpx.MockTransport(rejected),
            )
    finally:
        settings.gemini_api_key = ""


async def test_a_weak_match_gets_a_short_answer() -> None:
    repository_id = await _insert_repository()
    try:
        await _store_chunk(repository_id, "README", "README", "Hello World!", _axis(0))

        async def embed(texts: list[str]) -> list[list[float]]:
            return [_axis(1) for _ in texts]

        async with SessionLocal() as session:
            result = await answer_question(
                session,
                repository_id,
                "How does the payment retry work?",
                embedder=embed,
                reranker=None,
            )
        assert result.answer == "Nothing in this repository answers that."
        assert result.citations == []
        assert "Hello World!" not in result.answer
    finally:
        await _delete_repository(repository_id)


async def test_a_supported_question_quotes_the_retrieved_file() -> None:
    repository_id = await _insert_repository()
    try:
        await _store_chunk(repository_id, "README", "README", "Hello World!", _axis(0))

        async def embed(texts: list[str]) -> list[list[float]]:
            return [_axis(0) for _ in texts]

        app.dependency_overrides[get_chat_embedder] = lambda: embed
        app.dependency_overrides[get_chat_reranker] = lambda: None
        app.dependency_overrides[get_generator] = lambda: None
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/chat",
                json={"repository_id": repository_id, "message": "What does the README say?"},
            )
            assert response.status_code == 200
            body = response.json()
            assert "Hello World!" in body["answer"]
            assert "README" in body["answer"]
            assert body["task"] == "explain"
            assert body["citations"][0]["file_path"] == "README"
            assert body["citations"][0]["start_line"] == 1
            assert body["citations"][0]["end_line"] == 1
            history = await client.get("/api/chat/history", params={"repository_id": repository_id})
            assert history.status_code == 200
            assert history.json()["items"][0]["messages"][1]["citations"][0]["file_path"] == "README"
            session_id = history.json()["items"][0]["id"]
            missing = await client.delete("/api/chat/history/999999999")
            assert missing.status_code == 404
            removed_one = await client.delete(f"/api/chat/history/{session_id}")
            assert removed_one.status_code == 204
            after_one = await client.get("/api/chat/history", params={"repository_id": repository_id})
            assert after_one.json()["items"] == []
            again = await client.post(
                "/api/chat",
                json={"repository_id": repository_id, "message": "What does the README say?"},
            )
            assert again.status_code == 200
            cleared = await client.delete("/api/chat/history", params={"repository_id": repository_id})
            assert cleared.status_code == 200
            assert cleared.json()["deleted"] == 1
            after_clear = await client.get("/api/chat/history", params={"repository_id": repository_id})
            assert after_clear.json()["items"] == []
            blocked = await client.post(
                "/api/chat",
                json={"repository_id": repository_id, "message": "   "},
            )
            assert blocked.status_code == 422
    finally:
        app.dependency_overrides.pop(get_chat_embedder, None)
        app.dependency_overrides.pop(get_chat_reranker, None)
        app.dependency_overrides.pop(get_generator, None)
        await _delete_repository(repository_id)


def _axis(index: int) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[index] = 1.0
    return vector


async def _insert_repository(status: str = "ready") -> int:
    name = f"repo-{uuid.uuid4().hex[:8]}"
    async with SessionLocal() as session:
        repository = Repository(
            name=name,
            owner="codemind-phase6",
            github_url=f"https://github.com/codemind-phase6/{name}",
            branch="main",
            indexing_status=status,
        )
        session.add(repository)
        await session.commit()
        await session.refresh(repository)
        return repository.id


async def _store_chunk(
    repository_id: int,
    path: str,
    symbol: str,
    code: str,
    vector: list[float],
) -> None:
    async with SessionLocal() as session:
        stored = RepositoryFile(
            repository_id=repository_id,
            file_path=path,
            language="markdown",
            file_hash="c" * 64,
            file_size=len(code),
            total_lines=1,
            parse_strategy="text_fallback",
        )
        session.add(stored)
        await session.commit()
        await session.refresh(stored)
        session.add(
            CodeChunk(
                repository_id=repository_id,
                file_id=stored.id,
                symbol_name=symbol,
                symbol_type="text_chunk",
                language="markdown",
                code_content=code,
                start_line=1,
                end_line=1,
                content_hash="d" * 64,
                embedding=vector,
                embedding_model=get_settings().embedding_model,
            )
        )
        await session.commit()


async def _delete_repository(repository_id: int) -> None:
    async with SessionLocal() as session:
        await session.execute(delete(Repository).where(Repository.id == repository_id))
        await session.commit()
