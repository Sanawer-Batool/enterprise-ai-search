"""Run retrieval metrics over the golden set, print a scorecard, and save the run."""

from __future__ import annotations

import json
import statistics
import subprocess
import time
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from enterprise_search.evaluation.golden_set import GoldenQuery, file_fingerprint
from enterprise_search.evaluation.metrics import (
    evidence_hit_at_k,
    mrr,
    ndcg_at_k,
    recall_at_k,
)
from enterprise_search.retrieval.base import Hit, Retriever

KS = (1, 5, 10)
METRIC_NAMES = [
    "recall@1",
    "recall@5",
    "recall@10",
    "mrr",
    "ndcg@10",
    "evidence@5",
    "evidence@10",
]


@dataclass
class QueryResult:
    query_id: str
    source: str
    question_type: str
    question: str
    gold_doc_id: str
    metrics: dict[str, float | None]
    latency_ms: float
    top_docs: list[str]


def collapse_to_docs(hits: list[Hit]) -> list[str]:
    """Collapse chunk rankings to document rankings, keeping first occurrence."""
    seen: set[str] = set()
    documents = []
    for hit in hits:
        if hit.doc_id not in seen:
            seen.add(hit.doc_id)
            documents.append(hit.doc_id)
    return documents


def evaluate(
    retriever: Retriever, queries: list[GoldenQuery], top_k: int = 50
) -> list[QueryResult]:
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    results = []
    for index, query in enumerate(queries, 1):
        start = time.perf_counter()
        hits = retriever.retrieve(query.question, top_k=top_k)
        latency_ms = (time.perf_counter() - start) * 1000

        documents = collapse_to_docs(hits)
        relevant = {query.gold_doc_id}
        pairs = [(hit.doc_id, hit.text) for hit in hits]
        metrics: dict[str, float | None] = {
            f"recall@{k}": recall_at_k(documents, relevant, k) for k in KS
        }
        metrics["mrr"] = mrr(documents, relevant)
        metrics["ndcg@10"] = ndcg_at_k(documents, relevant, 10)
        has_quote = bool(" ".join(query.evidence_quote.split()))
        for k in (5, 10):
            metrics[f"evidence@{k}"] = (
                evidence_hit_at_k(pairs, query.gold_doc_id, query.evidence_quote, k)
                if has_quote
                else None
            )
        results.append(
            QueryResult(
                query.query_id,
                query.source,
                query.question_type,
                query.question,
                query.gold_doc_id,
                metrics,
                latency_ms,
                documents[:5],
            )
        )
        if index % 10 == 0:
            print(f"  evaluated {index}/{len(queries)}")
    return results


def _mean(results: list[QueryResult]) -> dict[str, float | int | None]:
    if not results:
        raise ValueError("cannot aggregate an empty evaluation")
    output: dict[str, float | int | None] = {}
    for metric in METRIC_NAMES:
        present = [
            result.metrics[metric] for result in results if result.metrics[metric] is not None
        ]
        output[metric] = statistics.fmean(present) if present else None
    output["latency_ms"] = statistics.fmean(result.latency_ms for result in results)
    output["n"] = len(results)
    return output


def aggregate(results: list[QueryResult]) -> dict:
    if not results:
        raise ValueError("cannot aggregate an empty evaluation")
    by_source: dict[str, list[QueryResult]] = defaultdict(list)
    for result in results:
        by_source[result.source].append(result)
    return {
        "overall": _mean(results),
        "by_source": {source: _mean(rows) for source, rows in sorted(by_source.items())},
    }


def format_scorecard(name: str, aggregate_results: dict) -> str:
    header = f"{name:<18}{'n':>4}" + "".join(f"{column:>12}" for column in METRIC_NAMES)
    header += f"{'lat_ms':>9}"

    def format_row(label: str, metrics: dict) -> str:
        values = "".join(
            f"{'n/a':>12}" if metrics[column] is None else f"{metrics[column]:>12.3f}"
            for column in METRIC_NAMES
        )
        return f"{label:<18}{metrics['n']:>4}{values}{metrics['latency_ms']:>9.0f}"

    lines = [
        header,
        "-" * len(header),
        format_row("OVERALL", aggregate_results["overall"]),
    ]
    for source, metrics in aggregate_results["by_source"].items():
        lines.append(format_row(source + ("*" if metrics["n"] < 10 else ""), metrics))
    lines.append("* fewer than 10 queries: treat as noisy")
    lines.append("recall/mrr/ndcg: document level (chunks collapsed to documents).")
    lines.append("evidence@k: top-k chunks include the gold quote from the gold document.")
    lines.append("evidence@k: averaged only over queries that have a quote (n/a = none).")
    return "\n".join(lines)


def _git_sha() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "--short", "HEAD"],
        text=True,
    ).strip()


def save_run(
    name: str,
    aggregate_results: dict,
    results: list[QueryResult],
    golden_path: Path,
    top_k: int,
    out_dir: Path = Path("data/eval/runs"),
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    path = out_dir / f"{timestamp}_{name}.json"
    path.write_text(
        json.dumps(
            {
                "retriever": name,
                "top_k": top_k,
                "timestamp": timestamp,
                "golden_fingerprint": file_fingerprint(golden_path),
                "git_sha": _git_sha(),
                "aggregate": aggregate_results,
                "queries": [asdict(result) for result in results],
            },
            indent=2,
        )
    )
    return path
