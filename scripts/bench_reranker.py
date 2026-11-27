"""Measure reranker latency by candidate depth. Usage: python scripts/bench_reranker.py"""

import statistics
import time

from qdrant_client import QdrantClient

from enterprise_search.config import Settings
from enterprise_search.embeddings.bge_m3 import BgeM3Embedder
from enterprise_search.evaluation.golden_set import load_golden
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.retrieval.hybrid import HybridRetriever
from enterprise_search.retrieval.reranker import BgeReranker

DEPTHS = (10, 20, 30, 50)
N_QUERIES = 6


def main() -> None:
    settings = Settings()
    embedder = BgeM3Embedder(model_name=settings.embedding_model)
    store = QdrantStore(QdrantClient(url=settings.qdrant_url), settings.qdrant_collection)
    retriever = HybridRetriever(embedder, store)
    reranker = BgeReranker()

    try:
        golden = load_golden()
        queries = golden[:: max(1, len(golden) // N_QUERIES)][:N_QUERIES]
        candidates = {
            query.query_id: retriever.retrieve(query.question, top_k=50) for query in queries
        }

        first = queries[0]
        reranker.rerank(first.question, candidates[first.query_id][:4], 4)

        for depth in DEPTHS:
            times = []
            for query in queries:
                start = time.perf_counter()
                reranker.rerank(query.question, candidates[query.query_id][:depth], depth)
                times.append((time.perf_counter() - start) * 1000)
            print(
                f"depth {depth:>2}: mean {statistics.fmean(times):>7.0f} ms   "
                f"max {max(times):>7.0f} ms",
                flush=True,
            )
    finally:
        retriever.close()


if __name__ == "__main__":
    main()
