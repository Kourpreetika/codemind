"""Embedding providers."""

from app.embeddings.jina import EmbeddingError, embed_texts
from app.embeddings.service import embed_pending_chunks

__all__ = ["EmbeddingError", "embed_pending_chunks", "embed_texts"]
