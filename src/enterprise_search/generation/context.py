"""Context assembly: dedupe near-identical chunks, keep rank order, respect a budget."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from enterprise_search.retrieval.base import Hit


def estimate_tokens(text: str) -> int:
    """Rough guard, not a tokenizer: about 4 characters per token for English."""
    return max(1, len(text) // 4)


def _words(text: str) -> frozenset[str]:
    return frozenset(re.findall(r"\w+", text.lower()))


def _similar(a: frozenset[str], b: frozenset[str], threshold: float) -> bool:
    if not a or not b:
        return False
    return len(a & b) / len(a | b) >= threshold


@dataclass(frozen=True)
class ContextChunk:
    cid: int
    chunk_id: str
    doc_id: str
    section_path: tuple[str, ...]
    text: str
    score: float
    duplicate_doc_ids: tuple[str, ...] = ()


def assemble_context(
    hits: list[Hit],
    max_chunks: int = 6,
    max_tokens: int = 6000,
    count_tokens: Callable[[str], int] = estimate_tokens,
    dup_threshold: float = 0.9,
) -> list[ContextChunk]:
    kept: list[Hit] = []
    kept_words: list[frozenset[str]] = []
    duplicates: list[list[str]] = []
    used = 0
    full = False

    for hit in hits:
        words = _words(hit.text)
        match = next(
            (
                index
                for index, kept_word_set in enumerate(kept_words)
                if _similar(words, kept_word_set, dup_threshold)
            ),
            None,
        )
        if match is not None:
            if hit.doc_id != kept[match].doc_id and hit.doc_id not in duplicates[match]:
                duplicates[match].append(hit.doc_id)
            continue
        if full:
            continue
        tokens = count_tokens(hit.text)
        if kept and (len(kept) >= max_chunks or used + tokens > max_tokens):
            full = True
            continue
        kept.append(hit)
        kept_words.append(words)
        duplicates.append([])
        used += tokens

    return [
        ContextChunk(
            cid=index,
            chunk_id=hit.chunk_id,
            doc_id=hit.doc_id,
            section_path=tuple(hit.section_path),
            text=hit.text,
            score=hit.score,
            duplicate_doc_ids=tuple(duplicate_doc_ids),
        )
        for index, (hit, duplicate_doc_ids) in enumerate(
            zip(kept, duplicates, strict=True), start=1
        )
    ]
