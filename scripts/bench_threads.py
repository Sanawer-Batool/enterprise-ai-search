"""int8 reranker speed by torch thread count. Usage: python scripts/bench_threads.py"""

import statistics
import time

import torch
from qdrant_client import QdrantClient

from enterprise_search.config import Settings
from enterprise_search.embeddings.bge_m3 import BgeM3Embedder
from enterprise_search.evaluation.golden_set import load_golden
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.retrieval.hybrid import HybridRetriever
from enterprise_search.retrieval.reranker import BgeReranker


def main() -> None:
    settings = Settings()
    store = QdrantStore(QdrantClient(url=settings.qdrant_url), settings.qdrant_collection)
    retriever = HybridRetriever(BgeM3Embedder(model_name=settings.embedding_model), store)

    try:
        golden = load_golden()
        queries = golden[:: max(1, len(golden) // 6)][:6]
        candidates = {
            query.query_id: retriever.retrieve(query.question, top_k=10) for query in queries
        }
        reranker = BgeReranker(quantize=True)
        reranker.rerank(queries[0].question, candidates[queries[0].query_id][:2], 2)

        for threads in (4, 6, 8):
            torch.set_num_threads(threads)
            times = []
            for query in queries:
                start = time.perf_counter()
                reranker.rerank(query.question, candidates[query.query_id], 10)
                times.append((time.perf_counter() - start) * 1000)
            print(
                f"threads {threads}: mean {statistics.fmean(times):>6.0f} ms",
                flush=True,
            )
    finally:
        retriever.close()


if __name__ == "__main__":
    main()
