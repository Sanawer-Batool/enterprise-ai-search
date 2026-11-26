from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class SparseVec:
    indices: list[int]
    values: list[float]


@dataclass(frozen=True)
class Embedding:
    dense: list[float]
    sparse: SparseVec


class Embedder(ABC):
    dense_dim: int

    @abstractmethod
    def embed(self, texts: list[str]) -> list[Embedding]:
        """Embed documents or queries (BGE-M3 needs no instruction prefix)."""
