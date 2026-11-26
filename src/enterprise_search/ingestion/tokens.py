from __future__ import annotations

from collections.abc import Callable

TokenCounter = Callable[[str], int]


def approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def hf_counter(model: str = "BAAI/bge-m3") -> TokenCounter:
    from transformers import AutoTokenizer  # downloads the tokenizer once

    tok = AutoTokenizer.from_pretrained(model)
    return lambda text: len(tok.encode(text, add_special_tokens=False))
