from types import SimpleNamespace

from enterprise_search.evaluation.runner import aggregate, evaluate, format_scorecard
from enterprise_search.retrieval.base import Hit


class FakeRetriever:
    name = "fake"

    def __init__(self, hits):
        self.hits = hits

    def retrieve(self, query, top_k=50, acl=None):
        return self.hits[:top_k]


def _hit(doc_id, text):
    return Hit(
        chunk_id=f"{doc_id}-c",
        doc_id=doc_id,
        score=1.0,
        text=text,
        section_path=[],
        source="s",
    )


def _query(qid, source, quote):
    return SimpleNamespace(
        query_id=qid,
        source=source,
        question_type="t",
        question="q",
        gold_doc_id="d1",
        evidence_quote=quote,
    )


def _run(query, hits):
    return evaluate(FakeRetriever(hits), [query], top_k=10)[0]


def test_empty_quote_gives_none_but_retrieval_metrics_still_work():
    result = _run(_query("p1", "products", ""), [_hit("d1", "anything")])
    assert result.metrics["evidence@5"] is None
    assert result.metrics["evidence@10"] is None
    assert result.metrics["recall@1"] == 1.0


def test_overall_evidence_ignores_queries_without_quote():
    hits = [_hit("d1", "the cat sat")]
    results = [
        _run(_query("p1", "products", ""), hits),
        _run(_query("a1", "kubernetes", "the cat sat"), hits),
        _run(_query("a2", "kubernetes", "not present"), hits),
    ]
    agg = aggregate(results)
    assert agg["overall"]["evidence@5"] == 0.5
    assert agg["by_source"]["products"]["evidence@5"] is None
    assert agg["by_source"]["kubernetes"]["evidence@5"] == 0.5


def test_scorecard_shows_na_for_products():
    results = [_run(_query("p1", "products", ""), [_hit("d1", "x")])]
    card = format_scorecard("fake", aggregate(results))
    product_line = next(line for line in card.splitlines() if line.startswith("products"))
    assert "n/a" in product_line
