"""Local cross-encoder reranking. The model loads once per process."""

import asyncio
import logging

logger = logging.getLogger(__name__)

_reranker = None
_reranker_name: str | None = None


class RerankError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def rerank_locally(query: str, documents: list[str], model_name: str) -> list[float]:
    global _reranker, _reranker_name
    if not documents:
        return []
    try:
        from fastembed.rerank.cross_encoder import TextCrossEncoder
    except ImportError as exc:
        raise RerankError("The local reranker is not installed.") from exc
    if _reranker is None or _reranker_name != model_name:
        logger.info("loading local reranker %s", model_name)
        _reranker = TextCrossEncoder(model_name=model_name)
        _reranker_name = model_name
    scores = [float(score) for score in _reranker.rerank(query, documents)]
    if len(scores) != len(documents):
        raise RerankError("The reranker returned an unexpected response.")
    return scores


async def rerank_texts(query: str, documents: list[str]) -> list[float]:
    from app.core.config import get_settings

    settings = get_settings()
    return await asyncio.to_thread(rerank_locally, query, documents, settings.rerank_model)
