from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Hit:
    chunk_id: str
    doc_id: str
    score: float
    text: str
    section_path: list[str]
    source: str
    dense_score: float | None = None


def hit_from_payload(
    chunk_id: str, score: float, payload: dict[str, Any], dense_score: float | None = None
) -> Hit:
    return Hit(
        chunk_id=chunk_id,
        doc_id=payload["doc_id"],
        score=score,
        text=payload["text"],
        section_path=list(payload.get("section_path") or []),
        source=payload.get("source", ""),
        dense_score=dense_score,
    )


class Retriever(ABC):
    name: str

    @abstractmethod
    def retrieve(self, query: str, top_k: int = 50, acl: dict | None = None) -> list[Hit]:
        """Return chunks best-first; acl is from security.acl.acl_filter()."""
