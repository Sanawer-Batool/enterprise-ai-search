from enterprise_search.generation.context import assemble_context
from enterprise_search.retrieval.base import Hit


def hit(cid: str, doc: str, text: str) -> Hit:
    return Hit(cid, doc, 0.03, text, ["A", "B"], "s")


A = "the quick brown fox jumps over the lazy dog near the river bank today"
B = "kubernetes pods are the smallest deployable units of computing you can create"


def test_identical_text_in_two_docs_collapses_and_records_the_other_doc():
    out = assemble_context([hit("1", "x:a", A), hit("2", "x:b", A), hit("3", "x:c", B)])
    assert [chunk.chunk_id for chunk in out] == ["1", "3"]
    assert out[0].duplicate_doc_ids == ("x:b",)


def test_different_numbers_are_not_duplicates():
    y1 = "revenue for fiscal year 2024 was 100 million dollars across all segments combined"
    y2 = "revenue for fiscal year 2025 was 250 million dollars across all segments combined"
    assert len(assemble_context([hit("1", "sec:a", y1), hit("2", "sec:b", y2)])) == 2


def test_citation_ids_are_sequential_after_dedupe_and_order_is_kept():
    out = assemble_context([hit("1", "x:a", A), hit("2", "x:b", A), hit("3", "x:c", B)])
    assert [chunk.cid for chunk in out] == [1, 2]
    assert out[0].chunk_id == "1"


def test_max_chunks_respected():
    hits = [hit(str(i), f"x:{i}", f"unique text number {i} " * 5 + f"zz{i}qq") for i in range(10)]
    assert len(assemble_context(hits, max_chunks=3)) == 3


def test_token_budget_respected_but_first_chunk_always_kept():
    hits = [hit("1", "x:a", "alpha " * 50), hit("2", "x:b", "beta " * 50)]
    assert [chunk.chunk_id for chunk in assemble_context(hits, max_tokens=80)] == ["1"]
    assert len(assemble_context(hits, max_tokens=1)) == 1


def test_empty_input():
    assert assemble_context([]) == []
