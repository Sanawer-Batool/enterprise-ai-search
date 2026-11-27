"""Dense + sparse search with the ACL filter on both legs, fused with RRF."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from enterprise_search.embeddings.base import Embedder
from enterprise_search.indexing.qdrant_store import QdrantStore, ScoredChunk
from enterprise_search.retrieval.base import Hit, Retriever, hit_from_payload
from enterprise_search.retrieval.fusion import reciprocal_rank_fusion


class HybridRetriever(Retriever):
    name = "hybrid"

    def __init__(
        self, embedder: Embedder, store: QdrantStore, candidates: int = 50, rrf_k: int = 60
    ) -> None:
        self._embedder = embedder
        self._store = store
        self._candidates = candidates
        self._rrf_k = rrf_k

    def close(self) -> None:
        self._store.close()

    def retrieve(self, query: str, top_k: int = 50, acl: dict | None = None) -> list[Hit]:
        embeddings = self._embedder.embed([query])
        if len(embeddings) != 1:
            raise RuntimeError(f"expected one query embedding, got {len(embeddings)}")
        embedding = embeddings[0]
        limit = max(self._candidates, top_k)

        with ThreadPoolExecutor(max_workers=2) as pool:
            dense_future = pool.submit(self._store.search_dense, embedding.dense, limit, acl)
            sparse_future = (
                pool.submit(
                    self._store.search_sparse,
                    embedding.sparse.indices,
                    embedding.sparse.values,
                    limit,
                    acl,
                )
                if embedding.sparse.indices
                else None
            )
            dense: list[ScoredChunk] = dense_future.result()
            sparse: list[ScoredChunk] = sparse_future.result() if sparse_future else []

        by_id = {}
        for chunk in [*sparse, *dense]:
            by_id[chunk.chunk_id] = chunk
        dense_scores = {chunk.chunk_id: chunk.score for chunk in dense}
        fused = reciprocal_rank_fusion(
            [[chunk.chunk_id for chunk in dense], [chunk.chunk_id for chunk in sparse]],
            k=self._rrf_k,
        )
        return [
            replace(
                hit_from_payload(chunk_id, by_id[chunk_id].score, by_id[chunk_id].payload),
                score=score,
                dense_score=dense_scores.get(chunk_id),
            )
            for chunk_id, score in fused[:top_k]
        ]
