"""Load the golden set built by the candidate generator and review CLI."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

GOLDEN_PATH = Path("data/eval/golden.jsonl")


@dataclass(frozen=True)
class GoldenQuery:
    query_id: str
    question: str
    gold_doc_id: str
    evidence_quote: str
    source: str
    question_type: str
    reference_answer: str
    is_table: bool


def load_golden(path: Path = GOLDEN_PATH) -> list[GoldenQuery]:
    with Path(path).open() as golden_file:
        rows = [json.loads(line) for line in golden_file if line.strip()]
    return [
        GoldenQuery(
            query_id=row["query_id"],
            question=row["question"],
            gold_doc_id=row["gold_doc_id"],
            evidence_quote=row["evidence_quote"],
            source=row["source"],
            question_type=row["question_type"],
            reference_answer=row["reference_answer"],
            is_table=bool(row["is_table"]),
        )
        for row in rows
    ]


def file_fingerprint(path: Path = GOLDEN_PATH) -> str:
    """Return a short hash identifying the exact golden set used by a run."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]
