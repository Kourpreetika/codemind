"""Combine semantic and keyword scores for one repository."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FusedScore:
    chunk_id: int
    semantic_score: float
    keyword_score: float
    hybrid_score: float


def normalize_scores(scores: dict[int, float]) -> dict[int, float]:
    """Map a higher-is-better score set onto 0–1. A single score stays 1."""
    if not scores:
        return {}
    low = min(scores.values())
    high = max(scores.values())
    if high == low:
        return {chunk_id: 1.0 for chunk_id in scores}
    span = high - low
    return {chunk_id: (value - low) / span for chunk_id, value in scores.items()}


def fuse_scores(
    semantic: dict[int, float],
    keyword: dict[int, float],
    semantic_weight: float,
    keyword_weight: float,
) -> list[FusedScore]:
    """Missing side of a chunk scores 0. Higher hybrid scores come first."""
    if semantic_weight <= 0 and keyword_weight <= 0:
        semantic_weight = 0.5
        keyword_weight = 0.5
    semantic_norm = normalize_scores(semantic)
    keyword_norm = normalize_scores(keyword)
    fused = [
        FusedScore(
            chunk_id=chunk_id,
            semantic_score=semantic_norm.get(chunk_id, 0.0),
            keyword_score=keyword_norm.get(chunk_id, 0.0),
            hybrid_score=(
                semantic_weight * semantic_norm.get(chunk_id, 0.0)
                + keyword_weight * keyword_norm.get(chunk_id, 0.0)
            ),
        )
        for chunk_id in semantic_norm.keys() | keyword_norm.keys()
    ]
    fused.sort(key=lambda item: (-item.hybrid_score, item.chunk_id))
    return fused
