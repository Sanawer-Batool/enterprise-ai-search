"""Measure the dense-cosine refusal signal: answerable golden queries vs out-of-corpus ones."""

from __future__ import annotations

import json
import math
from pathlib import Path

from qdrant_client import QdrantClient

from enterprise_search.config import Settings
from enterprise_search.embeddings.bge_m3 import BgeM3Embedder
from enterprise_search.evaluation.golden_set import load_golden
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.retrieval.hybrid import HybridRetriever
from enterprise_search.security.users import UserDirectory

OOC_PATH = Path("data/eval/out_of_corpus.jsonl")
OUT_PATH = Path("data/eval/refusal_scores.json")
MAX_FALSE_REFUSALS = 2


def signal(hits) -> float:
    scores = [hit.dense_score for hit in hits if hit.dense_score is not None]
    return max(scores) if scores else 0.0


def describe(name: str, values: list[float]) -> None:
    values = sorted(values)

    def pick(quantile: float) -> float:
        return values[min(len(values) - 1, int(quantile * len(values)))]

    print(
        f"{name:<14} n={len(values):<3} min={values[0]:.3f} p10={pick(0.1):.3f} "
        f"median={pick(0.5):.3f} p90={pick(0.9):.3f} max={values[-1]:.3f}"
    )


def main() -> None:
    settings = Settings()
    store = QdrantStore(QdrantClient(url=settings.qdrant_url), settings.qdrant_collection)
    retriever = HybridRetriever(
        BgeM3Embedder(model_name=settings.embedding_model),
        store,
    )
    admin = UserDirectory.from_policy().get("admin-all")

    try:
        positives = []
        for golden in load_golden():
            hits = retriever.retrieve(golden.question, top_k=10, acl=admin.acl)
            positives.append(
                {
                    "id": golden.query_id,
                    "query": golden.question,
                    "source": golden.source,
                    "signal": signal(hits),
                    "gold_in_top10": any(hit.doc_id == golden.gold_doc_id for hit in hits),
                }
            )
        out_of_corpus = []
        for line in OOC_PATH.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                hits = retriever.retrieve(row["query"], top_k=10, acl=admin.acl)
                out_of_corpus.append(
                    {
                        **row,
                        "signal": signal(hits),
                        "top_doc": hits[0].doc_id if hits else None,
                    }
                )
    finally:
        retriever.close()

    OUT_PATH.write_text(
        json.dumps({"positives": positives, "out_of_corpus": out_of_corpus}, indent=1)
    )

    positive_signals = sorted(item["signal"] for item in positives)
    negative_signals = sorted(item["signal"] for item in out_of_corpus)
    print()
    describe("answerable", positive_signals)
    describe("out-of-corpus", negative_signals)

    print("\nthreshold sweep (refuse if signal < t)")
    print(f"{'t':>6} {'false_refusals':>15} {'false_answers':>14}")
    threshold = 0.30
    while threshold <= 0.801:
        false_refusals = sum(score < threshold for score in positive_signals)
        false_answers = sum(score >= threshold for score in negative_signals)
        print(
            f"{threshold:6.3f} {false_refusals:>10}/{len(positive_signals)} "
            f"{false_answers:>9}/{len(negative_signals)}"
        )
        threshold += 0.025

    chosen = math.floor(positive_signals[MAX_FALSE_REFUSALS] * 1000) / 1000
    false_refusals = sum(score < chosen for score in positive_signals)
    false_answers = sum(score >= chosen for score in negative_signals)
    print(
        f"\nPRE-REGISTERED PICK: t={chosen:.3f} -> false refusals "
        f"{false_refusals}/{len(positive_signals)}, "
        f"false answers {false_answers}/{len(negative_signals)}"
    )

    print("\nout-of-corpus, highest signal first:")
    for item in sorted(out_of_corpus, key=lambda row: -row["signal"]):
        print(f"  {item['signal']:.3f}  {item['id']}  {item['query'][:60]}  -> {item['top_doc']}")
    print("\nlowest 8 answerable:")
    for item in sorted(positives, key=lambda row: row["signal"])[:8]:
        print(f"  {item['signal']:.3f}  {item['id']}  {item['source']:<15} {item['query'][:60]}")


if __name__ == "__main__":
    main()
