"""Jina embeddings HTTP client. Vectors are returned as plain floats."""

import asyncio
import logging
import os

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

JINA_EMBEDDINGS_URL = "https://api.jina.ai/v1/embeddings"
_RETRY_DELAYS_SECONDS = (1.0, 2.0)
_local_model = None
_local_model_name: str | None = None


class EmbeddingError(Exception):
    """A safe message that can be stored on the repository."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


async def embed_texts(
    texts: list[str],
    *,
    transport: httpx.BaseTransport | None = None,
) -> list[list[float]]:
    settings = get_settings()
    if settings.embedding_provider.strip().lower() != "jina":
        raise EmbeddingError("Only the Jina embedding provider is configured.")
    if not texts:
        return []
    api_key = settings.jina_api_key.strip()
    if not api_key:
        return await asyncio.to_thread(
            embed_texts_locally,
            texts,
            settings.embedding_model,
            settings.embedding_dimensions,
        )

    payload = {
        "model": settings.embedding_model,
        "input": texts,
        "embedding_type": "float",
        "normalized": True,
        "truncate": True,
    }
    timeout = httpx.Timeout(60.0)
    async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
        response = await _post_with_retries(client, api_key, payload)
    return vectors_from_payload(response.json(), len(texts), settings.embedding_dimensions)


async def _post_with_retries(client: httpx.AsyncClient, api_key: str, payload: dict) -> httpx.Response:
    last_error = "Jina did not return embeddings."
    for delay in (0.0, *_RETRY_DELAYS_SECONDS):
        if delay:
            await asyncio.sleep(delay)
        try:
            response = await client.post(
                JINA_EMBEDDINGS_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Accept": "application/json",
                },
                json=payload,
            )
        except httpx.HTTPError:
            logger.warning("Jina embedding request failed before a response")
            last_error = "The Jina embedding request failed."
            continue
        if response.status_code == 200:
            return response
        if response.status_code in {401, 403}:
            raise EmbeddingError("Jina API key was rejected.")
        if response.status_code == 429 or response.status_code >= 500:
            logger.warning("Jina embedding request returned status %s", response.status_code)
            last_error = "Jina is unavailable. Wait a moment and re-index."
            continue
        logger.warning("Jina embedding request returned status %s", response.status_code)
        raise EmbeddingError("Jina rejected the embedding request.")
    raise EmbeddingError(last_error)


def embed_texts_locally(texts: list[str], model_name: str, dimensions: int) -> list[list[float]]:
    """Run the same Jina model on this machine when no API key is configured.

    Encode one chunk at a time on a single thread. This model accepts up to
    8192 tokens, and a larger batch pads every row to the longest chunk.
    """
    global _local_model, _local_model_name
    try:
        from fastembed import TextEmbedding
    except ImportError as exc:
        raise EmbeddingError("The local Jina embedding model is not installed.") from exc
    local_name = model_name if "/" in model_name else f"jinaai/{model_name}"
    if _local_model is None or _local_model_name != local_name:
        logger.info("loading local embedding model %s", local_name)
        cache_dir = os.environ.get("FASTEMBED_CACHE_PATH") or None
        _local_model = TextEmbedding(model_name=local_name, threads=1, cache_dir=cache_dir)
        _local_model_name = local_name
    vectors = [
        list(map(float, vector))
        for vector in _local_model.embed(texts, batch_size=1)
    ]
    if len(vectors) != len(texts):
        raise EmbeddingError("The local embedding model returned an unexpected response.")
    for vector in vectors:
        if len(vector) != dimensions:
            raise EmbeddingError(
                f"The local model returned vectors of dimension {len(vector)}. The database expects {dimensions}."
            )
    return vectors


def vectors_from_payload(payload: object, count: int, dimensions: int) -> list[list[float]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise EmbeddingError("Jina returned an unexpected response.")
    rows = payload["data"]
    if len(rows) != count:
        raise EmbeddingError("Jina returned an unexpected response.")
    ordered = sorted(
        rows,
        key=lambda row: row.get("index", 0) if isinstance(row, dict) else 0,
    )
    vectors: list[list[float]] = []
    for row in ordered:
        if not isinstance(row, dict) or not isinstance(row.get("embedding"), list):
            raise EmbeddingError("Jina returned an unexpected response.")
        raw = row["embedding"]
        if len(raw) != dimensions or any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in raw):
            found = len(raw) if isinstance(raw, list) else 0
            raise EmbeddingError(
                f"Jina returned vectors of dimension {found}. The database expects {dimensions}."
            )
        vectors.append([float(value) for value in raw])
    return vectors
