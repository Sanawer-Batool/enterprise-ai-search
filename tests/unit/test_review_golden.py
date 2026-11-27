from scripts.review_golden import show


def _candidate(question_type):
    return {
        "source": "products" if question_type == "product_search" else "python",
        "title": "Sample",
        "section_path": [],
        "is_table": False,
        "question_type": question_type,
        "copy_ratio": 0.1,
        "chunk_text": "Sample text",
        "question": "Example question?",
        "answer": "Example answer.",
        "evidence_quote": "",
    }


def test_product_review_screen_explains_empty_evidence(capsys):
    show(_candidate("product_search"), 1, 1)

    assert "evidence is empty by design" in capsys.readouterr().out


def test_regular_review_screen_uses_evidence_check(capsys):
    show(_candidate("factual"), 1, 1)

    output = capsys.readouterr().out
    assert "answer really in the text" in output
    assert "evidence is empty by design" not in output
