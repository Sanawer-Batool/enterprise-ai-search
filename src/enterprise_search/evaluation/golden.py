"""Golden-set helpers: stratified chunk selection, LLM prompt, candidate validation."""

from __future__ import annotations

import hashlib
import json
import random
import re
from collections import defaultdict
from typing import Any

QUOTAS = {
    "gitlab-handbook": 20,
    "kubernetes": 16,
    "python": 16,
    "products": 12,
    "compliance": 14,
    "sec": 28,
}
MAX_PER_DOC = {"compliance": 7, "sec": 3}
DEFAULT_MAX_PER_DOC = 1
MIN_TOKENS = 80
QUESTION_TYPES = {"factual", "procedural", "conceptual", "numeric"}
MAX_COPY_RATIO = 0.5

_REFERS_TO_PASSAGE = re.compile(
    r"\b(the|this)\s+(passage|document|text|excerpt)\b|\bsection above\b", re.IGNORECASE
)

SYSTEM_PROMPT = """You write evaluation questions for a search system over an enterprise knowledge base (company handbook, engineering docs, regulations, SEC filings, product catalogue).
Given one passage, write ONE question that this passage answers.

Rules:
1. Self-contained: a reader who has never seen the passage must understand the question. Never write "the passage", "this document" or "the text".
2. Natural: phrase it like an employee typing into a search box. Paraphrase; do not copy runs of three or more words from the passage.
3. Specific enough to have ONE right source: for a company filing name the company and the fiscal period; for a regulation or standard name it; for a product include the brand or distinctive specs.
4. The answer is 1-3 sentences and uses only facts from the passage.
5. evidence_quote is the shortest single sentence or table row that contains the answer, copied EXACTLY, character for character, from the passage. It must be no more than 300 characters. Never quote multiple sentences.
6. question_type is one of: factual, procedural, conceptual, numeric.
7. If the passage has no substantive content (boilerplate, navigation, legal notice, empty table), return {"skip": true, "reason": "..."}.

Return only JSON: {"question": "...", "answer": "...", "evidence_quote": "...", "question_type": "..."}"""

PRODUCT_SYSTEM_PROMPT = """You write realistic shopper search queries for an electronics product catalogue.
Given one product listing, write ONE search query a shopper looking for this kind of product would type.

Rules:
1. Describe the product by what it is and what it does: product type plus two or three distinctive attributes (for example size, compatibility, capacity, connector type, colour, use case). Every attribute you mention must be true for this listing.
2. Do NOT copy the product title.
3. {brand_rule}
4. 4 to 14 words. It does not need to be a full sentence.
5. If the listing has too little information to describe, return {{"skip": true, "reason": "..."}}.

Return only JSON: {{"question": "...", "answer": "<what this product is, one sentence>", "question_type": "product_search"}}"""

_BRAND_ON = "Include the brand name in the query."
_BRAND_OFF = "Do NOT use the brand name or the model number."


def normalize_ws(text: str) -> str:
    return " ".join(text.split())


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def copy_ratio(question: str, text: str) -> float:
    """Share of the question's 3-word runs that appear verbatim in the text."""
    question_words = _words(question)
    padded_text = f" {' '.join(_words(text))} "
    trigrams = [" ".join(question_words[i : i + 3]) for i in range(len(question_words) - 2)]
    if not trigrams:
        return 0.0
    return sum(f" {trigram} " in padded_text for trigram in trigrams) / len(trigrams)


def _product_messages(chunk: dict[str, Any]) -> list[dict[str, str]]:
    use_brand = int(hashlib.md5(chunk["chunk_id"].encode()).hexdigest(), 16) % 2 == 0
    system = PRODUCT_SYSTEM_PROMPT.format(brand_rule=_BRAND_ON if use_brand else _BRAND_OFF)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": f"Product listing:\n{chunk['text']}"},
    ]


def _validate_product(candidate: dict[str, Any], chunk: dict[str, Any]) -> list[str]:
    question = candidate.get("question")
    if not isinstance(question, str) or not question.strip():
        return ["missing_field"]
    problems = []
    if not 3 <= len(question.split()) <= 20:
        problems.append("bad_length")
    if copy_ratio(question, chunk["text"]) > MAX_COPY_RATIO:
        problems.append("copies_wording")
    return problems


def select_chunks(
    chunks: list[dict[str, Any]],
    quotas: dict[str, int] = QUOTAS,
    seed: int = 42,
    min_tokens: int = MIN_TOKENS,
) -> list[dict[str, Any]]:
    """Deterministic stratified sample: per-source quota, per-document cap."""
    by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for chunk in chunks:
        if chunk["token_count"] >= min_tokens:
            by_source[chunk["source"]].append(chunk)

    selected = []
    for source, quota in quotas.items():
        pool = sorted(by_source.get(source, []), key=lambda chunk: chunk["chunk_id"])
        random.Random(f"{seed}:{source}").shuffle(pool)
        cap = MAX_PER_DOC.get(source, DEFAULT_MAX_PER_DOC)
        per_doc: dict[str, int] = defaultdict(int)
        picked = 0
        for chunk in pool:
            if picked >= quota:
                break
            if per_doc[chunk["doc_id"]] >= cap:
                continue
            per_doc[chunk["doc_id"]] += 1
            selected.append(chunk)
            picked += 1
    return selected


def build_messages(chunk: dict[str, Any]) -> list[dict[str, str]]:
    if chunk.get("source") == "products":
        return _product_messages(chunk)
    section = " > ".join(chunk.get("section_path") or [])
    user = (
        f"Document title: {chunk.get('title', '')}\n"
        f"Document type: {chunk.get('doc_type', '')}\n"
        f"Section: {section}\n\nPassage:\n{chunk['text']}"
    )
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


def parse_candidate(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        candidate = json.loads(text)
    except json.JSONDecodeError:
        return None
    return candidate if isinstance(candidate, dict) else None


def validate_candidate(candidate: dict[str, Any], chunk: dict[str, Any]) -> list[str]:
    """Automatic checks. An empty list means the candidate goes to human review."""
    if candidate.get("skip"):
        return ["skipped_by_llm"]
    if chunk.get("source") == "products":
        return _validate_product(candidate, chunk)
    question = candidate.get("question")
    answer = candidate.get("answer")
    quote = candidate.get("evidence_quote")
    if not all(isinstance(value, str) and value.strip() for value in (question, answer, quote)):
        return ["missing_field"]

    problems = []
    if candidate.get("question_type") not in QUESTION_TYPES:
        problems.append("bad_question_type")
    if len(question.split()) < 4:
        problems.append("question_too_short")
    if _REFERS_TO_PASSAGE.search(question):
        problems.append("refers_to_passage")
    if normalize_ws(quote) not in normalize_ws(chunk["text"]):
        problems.append("quote_not_in_chunk")
    if len(quote) > 300:
        problems.append("quote_too_long")
    if copy_ratio(question, chunk["text"]) > MAX_COPY_RATIO:
        problems.append("copies_wording")
    return problems
