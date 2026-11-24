"""Embedder interface so models can be swapped and compared."""

from abc import ABC, abstractmethod


class Embedder(ABC):
    @abstractmethod
    def embed_dense(self, texts: list[str]) -> list[list[float]]: ...

    @abstractmethod
    def embed_sparse(self, texts: list[str]) -> list[dict[int, float]]: ...
