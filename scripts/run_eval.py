"""Run the retrieval evaluation harness and print a scorecard."""

import argparse
from collections import Counter

from qdrant_client import QdrantClient

from enterprise_search.config import Settings
from enterprise_search.embeddings.bge_m3 import BgeM3Embedder
from enterprise_search.evaluation.golden_set import GOLDEN_PATH, load_golden
from enterprise_search.evaluation.runner import aggregate, evaluate, format_scorecard, save_run
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.retrieval.base import Retriever
from enterprise_search.retrieval.dense import DenseRetriever
from enterprise_search.retrieval.hybrid import HybridRetriever
from enterprise_search.retrieval.reranker import BgeReranker, RerankedRetriever
from enterprise_search.retrieval.sparse import SparseRetriever


def build_retriever(name: str, candidates: int = 10) -> Retriever:
    if name not in {"dense", "sparse", "hybrid", "hybrid_rerank"}:
        raise SystemExit(f"unknown retriever: {name}")
    settings = Settings()
    embedder = BgeM3Embedder(model_name=settings.embedding_model)
    qdrant = QdrantClient(url=settings.qdrant_url)
    store = QdrantStore(qdrant, settings.qdrant_collection)
    if name == "sparse":
        return SparseRetriever(embedder, store)
    if name == "hybrid":
        return HybridRetriever(embedder, store)
    if name == "hybrid_rerank":
        return RerankedRetriever(
            HybridRetriever(embedder, store), BgeReranker(quantize=True), candidates
        )
    return DenseRetriever(embedder, store)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--retriever", default="dense")
    parser.add_argument("--top-k", type=int, default=50)
    parser.add_argument("--candidates", type=int, default=10, help="reranker candidate depth")
    parser.add_argument("--threads", type=int, default=None, help="torch CPU threads")
    parser.add_argument(
        "--show-misses",
        type=int,
        default=0,
        help="print N queries whose gold document is not in the top 10",
    )
    args = parser.parse_args()
    if args.threads is not None:
        if args.threads < 1:
            parser.error("--threads must be at least 1")
        import torch

        torch.set_num_threads(args.threads)
    if args.top_k < 1:
        parser.error("--top-k must be at least 1")
    if args.candidates < 1:
        parser.error("--candidates must be at least 1")
    if args.show_misses < 0:
        parser.error("--show-misses cannot be negative")

    queries = load_golden()
    if not queries:
        parser.error(f"golden set is empty: {GOLDEN_PATH}")
    print(f"golden queries: {len(queries)} {dict(Counter(query.source for query in queries))}")
    retriever = build_retriever(args.retriever, args.candidates)
    try:
        results = evaluate(retriever, queries, top_k=args.top_k)
    finally:
        retriever.close()
    aggregate_results = aggregate(results)

    print("\n" + format_scorecard(retriever.name, aggregate_results) + "\n")
    path = save_run(retriever.name, aggregate_results, results, GOLDEN_PATH, args.top_k)
    print(f"saved {path}")

    misses = [result for result in results if result.metrics["recall@10"] == 0.0]
    print(f"misses (gold doc not in top 10 docs): {len(misses)} of {len(results)}")
    for result in misses[: args.show_misses]:
        print(f"\n[{result.query_id}] {result.source} | {result.question}")
        print(f"  gold : {result.gold_doc_id}")
        print(f"  got  : {result.top_docs[:3]}")


if __name__ == "__main__":
    main()
