"""Explain reranker rank-1 changes. Usage: python scripts/explain_flips.py QUERY_ID [QUERY_ID ...]"""

import argparse

from qdrant_client import QdrantClient

from enterprise_search.config import Settings
from enterprise_search.embeddings.bge_m3 import BgeM3Embedder
from enterprise_search.evaluation.golden_set import load_golden
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.retrieval.hybrid import HybridRetriever
from enterprise_search.retrieval.reranker import BgeReranker


def flat(text: str) -> str:
    return " ".join(text.split())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query_ids", nargs="+")
    args = parser.parse_args()

    queries = {query.query_id: query for query in load_golden()}
    missing = [query_id for query_id in args.query_ids if query_id not in queries]
    if missing:
        parser.error(f"unknown query ID(s): {', '.join(missing)}")

    settings = Settings()
    store = QdrantStore(QdrantClient(url=settings.qdrant_url), settings.qdrant_collection)
    retriever = HybridRetriever(BgeM3Embedder(model_name=settings.embedding_model), store)
    reranker = BgeReranker(quantize=True)

    try:
        for query_id in args.query_ids:
            query = queries[query_id]
            quote = flat(query.evidence_quote)
            hybrid_hits = retriever.retrieve(query.question, top_k=10)
            reranked = reranker.rerank(query.question, hybrid_hits, 10)
            hybrid_top1 = hybrid_hits[0].doc_id if hybrid_hits else "none"

            print(f"\n[{query_id}] {query.question}")
            print(f"  gold doc: {query.gold_doc_id}")
            print(f"  hybrid top-1 : {hybrid_top1}")
            for rank, hit in enumerate(reranked[:3], 1):
                is_gold = hit.doc_id == query.gold_doc_id
                has_quote = bool(quote) and quote in flat(hit.text)
                print(
                    f"  rerank #{rank}: score={hit.score:.3f} gold_doc={is_gold} "
                    f"quote_in_chunk={has_quote}\n"
                    f"      {hit.doc_id}\n"
                    f"      {flat(hit.text)[:160]}"
                )
    finally:
        retriever.close()


if __name__ == "__main__":
    main()
