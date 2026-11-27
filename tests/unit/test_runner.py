import pytest

from enterprise_search.evaluation.golden_set import GoldenQuery
from enterprise_search.evaluation.metrics import evidence_hit_at_k
from enterprise_search.evaluation.runner import aggregate, collapse_to_docs, evaluate
from enterprise_search.retrieval.base import Hit, Retriever


def _hit(doc, text="t", i=0):
    return Hit(
        chunk_id=f"{doc}-{i}",
        doc_id=doc,
        score=1.0,
        text=text,
        section_path=[],
        source="s",
    )


class FakeRetriever(Retriever):
    name = "fake"

    def __init__(self, by_query):
        self.by_query = by_query

    def retrieve(self, query, top_k=50, acl=None):
        return self.by_query[query][:top_k]


def _query(query_id, question, gold, quote="the quote", source="gitlab-handbook"):
    return GoldenQuery(
        query_id=query_id,
        question=question,
        gold_doc_id=gold,
        evidence_quote=quote,
        source=source,
        question_type="factual",
        reference_answer="a",
        is_table=False,
    )


def test_collapse_to_docs_keeps_first_occurrence_order():
    hits = [_hit("A", i=0), _hit("A", i=1), _hit("B"), _hit("A", i=2), _hit("C")]
    assert collapse_to_docs(hits) == ["A", "B", "C"]


def test_evidence_hit_requires_the_gold_document():
    pairs = [("other", "has the quote here"), ("gold", "nothing relevant")]
    assert evidence_hit_at_k(pairs, "gold", "the quote", 2) == 0.0


def test_evidence_hit_ignores_whitespace_and_respects_k():
    pairs = [("x", "n"), ("gold", "xx the   quote\n yy")]
    assert evidence_hit_at_k(pairs, "gold", "the quote", 2) == 1.0
    assert evidence_hit_at_k(pairs, "gold", "the quote", 1) == 0.0


def test_evidence_hit_rejects_empty_quote():
    assert evidence_hit_at_k([("gold", "anything")], "gold", "  ", 1) == 0.0


def test_evaluate_computes_document_and_evidence_metrics():
    retriever = FakeRetriever({"q1": [_hit("B"), _hit("A", text="see the quote here")]})

    [result] = evaluate(retriever, [_query("q1", "q1", "A")])

    assert result.metrics["recall@1"] == 0.0
    assert result.metrics["recall@5"] == 1.0
    assert result.metrics["mrr"] == pytest.approx(0.5)
    assert result.metrics["evidence@5"] == 1.0
    assert result.metrics["ndcg@10"] == pytest.approx(0.6309, abs=1e-3)


def test_aggregate_overall_and_by_source():
    retriever = FakeRetriever({"q1": [_hit("A")], "q2": [_hit("Z")]})
    results = evaluate(
        retriever,
        [
            _query("1", "q1", "A", source="sec"),
            _query("2", "q2", "B", source="python"),
        ],
    )

    scores = aggregate(results)

    assert scores["overall"]["n"] == 2
    assert scores["overall"]["recall@1"] == pytest.approx(0.5)
    assert scores["by_source"]["sec"]["recall@1"] == 1.0
    assert scores["by_source"]["python"]["recall@1"] == 0.0
