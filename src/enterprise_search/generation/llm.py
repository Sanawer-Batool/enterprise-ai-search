"""LLM access through LiteLLM, with a persistent cost ledger and a hard budget cap."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import litellm

from enterprise_search.config import Settings, load_yaml_config

litellm.drop_params = True

DEFAULT_LEDGER = Path("data/llm_cost_ledger.jsonl")


class BudgetExceededError(RuntimeError):
    """Raised before a call when the recorded spend has reached the cap."""


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_s: float


class LLMClient:
    def __init__(
        self,
        model: str,
        api_key: str,
        max_budget_usd: float,
        temperature: float = 0.0,
        ledger_path: Path = DEFAULT_LEDGER,
    ) -> None:
        if not model or not api_key:
            raise ValueError("LLM_MODEL and LLM_API_KEY must be set in .env")
        self.model = model
        self._api_key = api_key
        self.max_budget_usd = max_budget_usd
        self.temperature = temperature
        self.ledger_path = Path(ledger_path)

    @classmethod
    def from_settings(cls) -> LLMClient:
        settings = Settings()
        cfg = load_yaml_config().get("llm", {})
        return cls(
            model=settings.llm_model,
            api_key=settings.llm_api_key,
            max_budget_usd=float(cfg.get("max_budget_usd", 2.0)),
            temperature=float(cfg.get("temperature", 0.0)),
        )

    def spent_usd(self) -> float:
        if not self.ledger_path.exists():
            return 0.0
        total = 0.0
        with self.ledger_path.open() as ledger:
            for line in ledger:
                if line.strip():
                    total += float(json.loads(line).get("cost_usd", 0.0))
        return total

    def complete(
        self,
        messages: list[dict],
        *,
        purpose: str,
        max_tokens: int = 800,
        json_mode: bool = False,
    ) -> LLMResult:
        spent = self.spent_usd()
        if spent >= self.max_budget_usd:
            raise BudgetExceededError(
                f"spent ${spent:.4f} of ${self.max_budget_usd:.2f}; "
                "raise llm.max_budget_usd to continue"
            )

        kwargs: dict = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        start = time.perf_counter()
        response = litellm.completion(
            model=self.model,
            messages=messages,
            api_key=self._api_key,
            temperature=self.temperature,
            max_tokens=max_tokens,
            num_retries=3,
            **kwargs,
        )
        latency = time.perf_counter() - start

        cost = float(litellm.completion_cost(completion_response=response))
        usage = response.usage
        result = LLMResult(
            text=response.choices[0].message.content or "",
            model=self.model,
            prompt_tokens=int(usage.prompt_tokens),
            completion_tokens=int(usage.completion_tokens),
            cost_usd=cost,
            latency_s=latency,
        )
        self._record(purpose, result)
        return result

    def stream(
        self, messages: list[dict], *, purpose: str, max_tokens: int = 800
    ) -> Iterator[str | LLMResult]:
        """Yield text deltas as they arrive, then one final result with cost and latency."""
        spent = self.spent_usd()
        if spent >= self.max_budget_usd:
            raise BudgetExceededError(
                f"spent ${spent:.4f} of ${self.max_budget_usd:.2f}; "
                "raise llm.max_budget_usd to continue"
            )

        start = time.perf_counter()
        response = litellm.completion(
            model=self.model,
            messages=messages,
            api_key=self._api_key,
            temperature=self.temperature,
            max_tokens=max_tokens,
            num_retries=3,
            stream=True,
            stream_options={"include_usage": True},
        )
        chunks = []
        parts: list[str] = []
        for chunk in response:
            chunks.append(chunk)
            choices = getattr(chunk, "choices", None) or []
            delta = choices[0].delta.content if choices else None
            if delta:
                parts.append(delta)
                yield delta
        latency = time.perf_counter() - start

        rebuilt = litellm.stream_chunk_builder(chunks, messages=messages)
        usage = rebuilt.usage
        result = LLMResult(
            text="".join(parts),
            model=self.model,
            prompt_tokens=int(usage.prompt_tokens),
            completion_tokens=int(usage.completion_tokens),
            cost_usd=float(litellm.completion_cost(completion_response=rebuilt)),
            latency_s=latency,
        )
        self._record(purpose, result)
        yield result

    def _record(self, purpose: str, result: LLMResult) -> None:
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "ts": time.time(),
            "purpose": purpose,
            "model": result.model,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
            "cost_usd": result.cost_usd,
            "latency_s": round(result.latency_s, 3),
        }
        with self.ledger_path.open("a") as ledger:
            ledger.write(json.dumps(row) + "\n")
