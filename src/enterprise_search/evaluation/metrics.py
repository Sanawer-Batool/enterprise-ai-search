"""Retrieval metrics. Build these in week 3, before tuning anything."""

import math


def recall_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    return len(set(retrieved[:k]) & relevant) / len(relevant)


def mrr(retrieved: list[str], relevant: set[str]) -> float:
    for rank, item in enumerate(retrieved, start=1):
        if item in relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(retrieved: list[str], relevant: set[str], k: int) -> float:
    dcg = sum(1.0 / math.log2(i + 2) for i, d in enumerate(retrieved[:k]) if d in relevant)
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(len(relevant), k)))
    return dcg / ideal if ideal else 0.0


def evidence_hit_at_k(
    retrieved: list[tuple[str, str]], gold_doc_id: str, quote: str, k: int
) -> float:
    """Return 1 if a top-k chunk from the gold document contains its evidence quote."""
    normalized_quote = " ".join(quote.split())
    if not normalized_quote:
        return 0.0
    for doc_id, text in retrieved[:k]:
        if doc_id == gold_doc_id and normalized_quote in " ".join(text.split()):
            return 1.0
    return 0.0
