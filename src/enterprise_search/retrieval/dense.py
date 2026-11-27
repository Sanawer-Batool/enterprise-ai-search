from __future__ import annotations

from enterprise_search.embeddings.base import Embedder
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.retrieval.base import Hit, Retriever, hit_from_payload


class DenseRetriever(Retriever):
    name = "dense"

    def __init__(self, embedder: Embedder, store: QdrantStore) -> None:
        self._embedder = embedder
        self._store = store

    def close(self) -> None:
        self._store.close()

    def retrieve(self, query: str, top_k: int = 50, acl: dict | None = None) -> list[Hit]:
        embeddings = self._embedder.embed([query])
        if len(embeddings) != 1:
            raise RuntimeError(f"expected one query embedding, got {len(embeddings)}")
        return [
            hit_from_payload(hit.chunk_id, hit.score, hit.payload, dense_score=hit.score)
            for hit in self._store.search_dense(embeddings[0].dense, top_k, acl)
        ]
