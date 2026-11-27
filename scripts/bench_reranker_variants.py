"""Compare reranker speed variants at depth 10. Usage: python scripts/bench_reranker_variants.py"""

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

DEPTH, N_QUERIES = 10, 6
VARIANTS = [
    ("fp32  len512", {"max_length": 512, "quantize": False}),
    ("fp32  len256", {"max_length": 256, "quantize": False}),
    ("int8  len512", {"max_length": 512, "quantize": True}),
    ("int8  len256", {"max_length": 256, "quantize": True}),
]


def main() -> None:
    print(f"torch threads: {torch.get_num_threads()}")
    settings = Settings()
    embedder = BgeM3Embedder(model_name=settings.embedding_model)
    store = QdrantStore(QdrantClient(url=settings.qdrant_url), settings.qdrant_collection)
    retriever = HybridRetriever(embedder, store)

    try:
        golden = load_golden()
        queries = golden[:: max(1, len(golden) // N_QUERIES)][:N_QUERIES]
        candidates = {
            query.query_id: retriever.retrieve(query.question, top_k=DEPTH) for query in queries
        }

        baseline_top1: dict[str, str] = {}
        for label, options in VARIANTS:
            reranker = BgeReranker(**options)
            first = queries[0]
            reranker.rerank(first.question, candidates[first.query_id][:2], 2)
            times = []
            top1 = {}
            for query in queries:
                start = time.perf_counter()
                ranked = reranker.rerank(query.question, candidates[query.query_id], DEPTH)
                times.append((time.perf_counter() - start) * 1000)
                top1[query.query_id] = ranked[0].chunk_id
            if not baseline_top1:
                baseline_top1 = top1
            same = sum(top1[key] == baseline_top1[key] for key in top1)
            print(
                f"{label}: mean {statistics.fmean(times):>6.0f} ms   "
                f"same top-1 as fp32/512: {same}/{len(top1)}",
                flush=True,
            )
    finally:
        retriever.close()


if __name__ == "__main__":
    main()
