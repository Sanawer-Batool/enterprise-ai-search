from enterprise_search.generation.llm import LLMClient

client = LLMClient.from_settings()
result = client.complete(
    [{"role": "user", "content": "Reply with exactly: ok"}],
    purpose="smoke",
    max_tokens=10,
)
print(
    f"text={result.text!r} model={result.model} "
    f"tokens={result.prompt_tokens}+{result.completion_tokens} "
    f"cost=${result.cost_usd:.6f} latency={result.latency_s:.2f}s"
)
print(f"total spent: ${client.spent_usd():.6f} of ${client.max_budget_usd:.2f}")
