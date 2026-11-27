from types import SimpleNamespace

from enterprise_search.generation.answer import (
    REFUSAL,
    answer_question,
    build_messages,
    parse_citations,
)
from enterprise_search.generation.context import assemble_context
from enterprise_search.retrieval.base import Hit


def hit(i: int, dense: float | None = 0.7) -> Hit:
    return Hit(
        f"c{i}",
        f"x:d{i}",
        0.03,
        f"unique passage number {i} " * 6 + f"z{i}q",
        ["S"],
        "x",
        dense,
    )


class FakeLLM:
    def __init__(self, text: str) -> None:
        self.text, self.calls = text, 0

    def complete(self, messages, *, purpose, max_tokens=800, json_mode=False):
        self.calls += 1
        return SimpleNamespace(
            text=self.text,
            cost_usd=0.001,
            latency_s=0.5,
            prompt_tokens=100,
            completion_tokens=20,
        )


def run(text, hits, refuse_below=0.616):
    llm = FakeLLM(text)
    return answer_question("q?", hits, llm, refuse_below=refuse_below), llm


def test_low_score_refuses_without_calling_the_llm():
    answer, llm = run("anything", [hit(1, dense=0.5)])
    assert answer.refused and answer.refusal_reason == "low_retrieval_score" and llm.calls == 0
    assert answer.text == REFUSAL


def test_sparse_only_hits_refuse():
    answer, llm = run("anything", [hit(1, dense=None)])
    assert answer.refused and llm.calls == 0


def test_no_hits_refuses():
    answer, llm = run("anything", [])
    assert answer.refusal_reason == "no_context" and llm.calls == 0


def test_cited_answer_passes_and_lists_citations():
    answer, _ = run("The answer is X [2] and Y [1][2].", [hit(1), hit(2)])
    assert not answer.refused and answer.citations == [2, 1] and not answer.invalid_citations
    assert not answer.uncited and answer.cost_usd == 0.001


def test_invalid_citation_is_reported():
    answer, _ = run("Claim [1] and another [9].", [hit(1), hit(2)])
    assert answer.citations == [1] and answer.invalid_citations == [9]


def test_answer_without_citations_is_flagged_uncited():
    answer, _ = run("A confident answer with no sources.", [hit(1)])
    assert answer.uncited and not answer.refused


def test_model_refusal_is_recognised():
    answer, llm = run(REFUSAL, [hit(1)])
    assert answer.refused and answer.refusal_reason == "model_refused" and llm.calls == 1


def test_prompt_contains_numbered_passages_and_question():
    messages = build_messages("What?", assemble_context([hit(1), hit(2)]))
    assert 'id="1"' in messages[1]["content"] and 'id="2"' in messages[1]["content"]
    assert messages[1]["content"].endswith("Question: What?")
    assert "untrusted" in messages[0]["content"]


def test_parse_citations_ignores_non_citation_brackets():
    context = assemble_context([hit(1)])
    assert parse_citations("array[0] and [1]", context) == ([1], [])
