from types import SimpleNamespace

import litellm
import pytest

from enterprise_search.generation.llm import BudgetExceededError, LLMClient, LLMResult


def chunk(text):
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text))])


def test_stream_yields_deltas_then_result_and_records_cost(monkeypatch, tmp_path):
    chunks = [chunk("Hel"), chunk("lo"), SimpleNamespace(choices=[])]
    monkeypatch.setattr(litellm, "completion", lambda **kwargs: iter(chunks))
    monkeypatch.setattr(
        litellm,
        "stream_chunk_builder",
        lambda chunks, messages=None: SimpleNamespace(
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=2)
        ),
    )
    monkeypatch.setattr(litellm, "completion_cost", lambda completion_response: 0.0005)
    client = LLMClient("m", "k", 1.0, ledger_path=tmp_path / "ledger.jsonl")

    output = list(client.stream([{"role": "user", "content": "hi"}], purpose="t"))

    assert output[:2] == ["Hel", "lo"]
    assert isinstance(output[2], LLMResult) and output[2].text == "Hello"
    assert client.spent_usd() == 0.0005


def test_stream_respects_the_budget_before_calling_the_api(monkeypatch, tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text('{"cost_usd": 2.0}\n')
    client = LLMClient("m", "k", 1.0, ledger_path=ledger)
    monkeypatch.setattr(
        litellm, "completion", lambda **kwargs: pytest.fail("must not call the API")
    )
    with pytest.raises(BudgetExceededError):
        list(client.stream([], purpose="t"))
