"""Per-stage timing without touching the retrievers: wrap the embedder and the reranker."""

from __future__ import annotations

import time
from contextvars import ContextVar

_stages: ContextVar[dict[str, float] | None] = ContextVar("stages", default=None)


def start_stages() -> dict[str, float]:
    """Begin collecting stage times for the current request; returns the dict being filled."""
    stages: dict[str, float] = {}
    _stages.set(stages)
    return stages


def _add(name: str, seconds: float) -> None:
    stages = _stages.get()
    if stages is not None:
        stages[name] = stages.get(name, 0.0) + seconds


class TimedEmbedder:
    def __init__(self, inner) -> None:
        self._inner = inner

    def embed(self, texts):
        start = time.perf_counter()
        try:
            return self._inner.embed(texts)
        finally:
            _add("embed_s", time.perf_counter() - start)

    def __getattr__(self, name):
        return getattr(self._inner, name)


class TimedReranker:
    def __init__(self, inner) -> None:
        self._inner = inner

    def rerank(self, query, hits, top_k):
        start = time.perf_counter()
        try:
            return self._inner.rerank(query, hits, top_k)
        finally:
            _add("rerank_s", time.perf_counter() - start)

    def __getattr__(self, name):
        return getattr(self._inner, name)
