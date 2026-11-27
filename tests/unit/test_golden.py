from enterprise_search.evaluation.golden import (
    build_messages,
    parse_candidate,
    select_chunks,
    validate_candidate,
)


def _chunk(i, source="gitlab-handbook", doc=None, tokens=200, text="some text"):
    return {
        "chunk_id": f"c{i:03d}",
        "doc_id": doc or f"{source}:d{i}",
        "source": source,
        "token_count": tokens,
        "text": text,
    }


def test_select_skips_short_chunks():
    selected = select_chunks(
        [_chunk(1, tokens=79), _chunk(2, tokens=80)],
        quotas={"gitlab-handbook": 5},
    )
    assert [chunk["chunk_id"] for chunk in selected] == ["c002"]


def test_select_respects_quota_and_one_chunk_per_doc():
    chunks = [_chunk(i, doc="gitlab-handbook:same") for i in range(5)]
    chunks += [_chunk(10 + i) for i in range(5)]

    selected = select_chunks(chunks, quotas={"gitlab-handbook": 4})

    assert len(selected) == 4
    assert sum(chunk["doc_id"] == "gitlab-handbook:same" for chunk in selected) == 1


def test_select_sec_allows_three_per_doc():
    chunks = [_chunk(i, source="sec", doc="sec:AAPL/x") for i in range(10)]
    assert len(select_chunks(chunks, quotas={"sec": 10})) == 3


def test_select_is_deterministic_regardless_of_input_order():
    chunks = [_chunk(i) for i in range(50)]
    first = select_chunks(chunks, quotas={"gitlab-handbook": 10})
    second = select_chunks(list(reversed(chunks)), quotas={"gitlab-handbook": 10})
    assert [chunk["chunk_id"] for chunk in first] == [chunk["chunk_id"] for chunk in second]


def test_product_prompt_adds_shopper_focused_instruction():
    messages = build_messages(
        {"source": "products", "chunk_id": "product-1", "text": "Product details"}
    )
    assert "shopper looking for this kind of product" in messages[0]["content"]
    assert "Product listing:\nProduct details" == messages[1]["content"]
    assert "brand name" in messages[0]["content"]


def test_non_product_prompt_has_no_shopper_instruction():
    messages = build_messages({"source": "python", "text": "Documentation"})
    assert "shopper search queries" not in messages[0]["content"]


def test_product_validation_allows_product_search_type_without_evidence_quote():
    candidate = {
        "question": "compact charger for newer phones",
        "answer": "A compact phone charger.",
        "question_type": "product_search",
    }

    assert validate_candidate(candidate, {"source": "products", "text": "charger"}) == []


def test_product_validation_checks_length_and_copied_wording():
    candidate = {
        "question": "High capacity portable battery pack with USB C fast charging",
        "answer": "A portable battery pack.",
    }
    chunk = {
        "source": "products",
        "text": "High capacity portable battery pack with USB C fast charging",
    }

    problems = validate_candidate(candidate, chunk)

    assert "bad_length" not in problems
    assert "copies_wording" in problems


CHUNK = {"text": "Employees must complete security training within 30 days of joining the company."}


def _good():
    return {
        "question": "How long do new hires have to finish their security course?",
        "answer": "Within 30 days.",
        "evidence_quote": (
            "Employees must complete security training within 30 days of joining the company."
        ),
        "question_type": "factual",
    }


def test_valid_candidate_has_no_problems():
    assert validate_candidate(_good(), CHUNK) == []


def test_quote_must_appear_in_chunk():
    candidate = _good()
    candidate["evidence_quote"] = "A sentence that is not there."
    assert "quote_not_in_chunk" in validate_candidate(candidate, CHUNK)


def test_quote_must_not_exceed_300_characters():
    chunk = {"text": "a" * 301}
    candidate = _good()
    candidate["evidence_quote"] = "a" * 301
    assert "quote_too_long" in validate_candidate(candidate, chunk)


def test_quote_match_ignores_whitespace_differences():
    chunk = {"text": "| a  |  b |\n| 1  |  2 |"}
    candidate = _good()
    candidate["evidence_quote"] = "| a | b | | 1 | 2 |"
    assert "quote_not_in_chunk" not in validate_candidate(candidate, chunk)


def test_question_referring_to_the_passage_is_flagged():
    candidate = _good()
    candidate["question"] = "What does the passage say about security training?"
    assert "refers_to_passage" in validate_candidate(candidate, CHUNK)


def test_copied_wording_is_flagged():
    candidate = _good()
    candidate["question"] = "Employees must complete security training within 30 days of joining?"
    assert "copies_wording" in validate_candidate(candidate, CHUNK)


def test_llm_skip_is_reported():
    assert validate_candidate({"skip": True, "reason": "boilerplate"}, CHUNK) == ["skipped_by_llm"]


def test_parse_candidate_handles_code_fences():
    assert parse_candidate('```json\n{"question": "q"}\n```') == {"question": "q"}


def test_parse_candidate_returns_none_for_garbage():
    assert parse_candidate("not json") is None
