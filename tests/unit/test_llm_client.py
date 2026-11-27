from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from enterprise_search.generation import llm as llm_mod
from enterprise_search.generation.llm import BudgetExceededError, LLMClient


def _fake_response(text="hello"):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5),
    )


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_mod.litellm, "completion", Mock(return_value=_fake_response()))
    monkeypatch.setattr(llm_mod.litellm, "completion_cost", Mock(return_value=0.25))
    return LLMClient(
        "fake-model",
        "key",
        max_budget_usd=0.5,
        ledger_path=tmp_path / "ledger.jsonl",
    )


def test_complete_returns_text_and_records_cost(client):
    result = client.complete([{"role": "user", "content": "hi"}], purpose="test")

    assert result.text == "hello"
    assert result.cost_usd == 0.25
    assert client.spent_usd() == pytest.approx(0.25)


def test_budget_blocks_calls_once_cap_is_reached(client, monkeypatch):
    calls = []
    monkeypatch.setattr(
        llm_mod.litellm,
        "completion",
        lambda **kwargs: calls.append(kwargs) or _fake_response(),
    )
    messages = [{"role": "user", "content": "hi"}]
    client.complete(messages, purpose="test")
    client.complete(messages, purpose="test")

    with pytest.raises(BudgetExceededError):
        client.complete(messages, purpose="test")

    assert len(calls) == 2


def test_spend_persists_across_client_instances(client, tmp_path):
    client.complete([{"role": "user", "content": "hi"}], purpose="test")
    again = LLMClient(
        "fake-model",
        "key",
        max_budget_usd=0.5,
        ledger_path=tmp_path / "ledger.jsonl",
    )

    assert again.spent_usd() == pytest.approx(0.25)


def test_missing_key_is_rejected():
    with pytest.raises(ValueError):
        LLMClient("model", "", max_budget_usd=1.0)
