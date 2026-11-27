"""Cross-encoder reranker interface, bge-reranker-v2-m3 implementation, and a wrapper."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import replace
from typing import Any

from enterprise_search.retrieval.base import Hit, Retriever


class Reranker(ABC):
    name: str

    @abstractmethod
    def rerank(self, query: str, hits: list[Hit], top_k: int) -> list[Hit]:
        """Return up to top_k of the given hits, best first. Never adds new hits."""


class BgeReranker(Reranker):
    name = "bge-reranker-v2-m3"

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        max_length: int = 512,
        batch_size: int = 8,
        quantize: bool = False,
    ) -> None:
        self._model_name = model_name
        self._max_length = max_length
        self._batch_size = batch_size
        self._quantize = quantize
        self._tokenizer: Any | None = None
        self._model: Any | None = None

    def _load(self) -> None:
        if self._model is None:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            self._tokenizer = AutoTokenizer.from_pretrained(self._model_name)
            model = AutoModelForSequenceClassification.from_pretrained(self._model_name).eval()
            if self._quantize:
                model = torch.quantization.quantize_dynamic(
                    model, {torch.nn.Linear}, dtype=torch.qint8
                )
            self._model = model

    def score(self, query: str, texts: list[str]) -> list[float]:
        self._load()
        import torch

        tokenizer = self._tokenizer
        model = self._model
        if tokenizer is None or model is None:
            raise RuntimeError("reranker model failed to load")

        order = sorted(range(len(texts)), key=lambda index: len(texts[index]))
        sorted_scores: list[float] = []
        with torch.inference_mode():
            for start in range(0, len(order), self._batch_size):
                batch = [texts[index] for index in order[start : start + self._batch_size]]
                inputs = tokenizer(
                    [query] * len(batch),
                    batch,
                    padding=True,
                    truncation="only_second",
                    max_length=self._max_length,
                    return_tensors="pt",
                )
                logits = model(**inputs).logits.view(-1).float()
                sorted_scores.extend(torch.sigmoid(logits).tolist())
        scores = [0.0] * len(texts)
        for position, index in enumerate(order):
            scores[index] = sorted_scores[position]
        return scores

    def rerank(self, query: str, hits: list[Hit], top_k: int) -> list[Hit]:
        if not hits:
            return []
        scores = self.score(query, [hit.text for hit in hits])
        ranked = sorted(zip(hits, scores, strict=True), key=lambda pair: pair[1], reverse=True)
        return [replace(hit, score=score) for hit, score in ranked[:top_k]]


class RerankedRetriever(Retriever):
    """Fetch candidates from a base retriever, then reorder them with a reranker."""

    def __init__(self, base: Retriever, reranker: Reranker, candidates: int = 30) -> None:
        self._base = base
        self._reranker = reranker
        self._candidates = candidates
        self.name = f"{base.name}+rerank"

    def close(self) -> None:
        close = getattr(self._base, "close", None)
        if close:
            close()

    def retrieve(self, query: str, top_k: int = 50, acl: dict | None = None) -> list[Hit]:
        candidates = self._base.retrieve(query, top_k=self._candidates, acl=acl)
        return self._reranker.rerank(query, candidates, top_k)
