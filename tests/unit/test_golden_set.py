import json

from enterprise_search.evaluation.golden_set import file_fingerprint, load_golden


def test_load_golden_reads_queries_and_fingerprints_file(tmp_path):
    path = tmp_path / "golden.jsonl"
    row = {
        "query_id": "q1",
        "question": "What is the answer?",
        "gold_doc_id": "docs:1",
        "evidence_quote": "The answer is 42.",
        "source": "docs",
        "question_type": "factual",
        "reference_answer": "42",
        "is_table": False,
    }
    path.write_text(json.dumps(row) + "\n")

    [query] = load_golden(path)

    assert query.query_id == "q1"
    assert query.gold_doc_id == "docs:1"
    assert query.is_table is False
    assert len(file_fingerprint(path)) == 12
