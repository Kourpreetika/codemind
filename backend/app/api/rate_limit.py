"""Small in-memory limiter for repository connect and reindex requests."""

import time

class RateLimitExceeded(Exception):
    """The caller sent too many repository requests."""


_hits: dict[str, list[float]] = {}


def enforce_rate_limit(key: str, *, limit: int = 10, window_seconds: float = 60) -> None:
    now = time.monotonic()
    recent = [stamp for stamp in _hits.get(key, []) if now - stamp < window_seconds]
    if len(recent) >= limit:
        _hits[key] = recent
        raise RateLimitExceeded
    recent.append(now)
    _hits[key] = recent
