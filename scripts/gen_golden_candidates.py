"""Generate golden-set candidates: stratified chunks -> LLM Q&A/evidence -> automatic checks."""

import argparse
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from litellm.exceptions import APIError
from qdrant_client import QdrantClient

from enterprise_search.config import Settings
from enterprise_search.evaluation.golden import (
    QUOTAS,
    build_messages,
    copy_ratio,
    parse_candidate,
    select_chunks,
    validate_candidate,
)
from enterprise_search.generation.llm import BudgetExceededError, LLMClient

OUT = Path("data/eval/candidates.jsonl")


def load_chunks(client: QdrantClient, collection: str) -> list[dict]:
    chunks = []
    offset = None
    while True:
        points, offset = client.scroll(
            collection,
            limit=1000,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        for point in points:
            payload = dict(point.payload or {})
            payload["chunk_id"] = str(point.id)
            chunks.append(payload)
        if offset is None:
            return chunks


def generate(llm: LLMClient, chunk: dict) -> dict:
    result = llm.complete(
        build_messages(chunk),
        purpose="golden_gen",
        max_tokens=500,
        json_mode=True,
    )
    candidate = parse_candidate(result.text)
    problems = ["unparseable_json"] if candidate is None else validate_candidate(candidate, chunk)
    candidate = candidate or {}
    question = candidate.get("question")
    if not isinstance(question, str):
        question = None
    return {
        "candidate_id": chunk["chunk_id"],
        "doc_id": chunk["doc_id"],
        "source": chunk["source"],
        "doc_type": chunk.get("doc_type"),
        "title": chunk.get("title"),
        "section_path": chunk.get("section_path"),
        "is_table": chunk.get("is_table", False),
        "chunk_text": chunk["text"],
        "question": question,
        "answer": candidate.get("answer") or "",
        "evidence_quote": candidate.get("evidence_quote") or "",
        "question_type": candidate.get("question_type"),
        "copy_ratio": round(copy_ratio(question, chunk["text"]), 3) if question else None,
        "auto_problems": problems,
        "model": result.model,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="show the sample, make no LLM calls")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--retry-invalid",
        action="store_true",
        help="regenerate candidates that failed automatic validation",
    )
    parser.add_argument(
        "--source",
        choices=sorted(QUOTAS),
        help="top-up run: only this source, skipping chunks that already have candidates",
    )
    parser.add_argument("--n", type=int, default=15, help="quota for --source")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be at least 1")
    if args.n < 1:
        parser.error("--n must be at least 1")
    if args.source and args.retry_invalid:
        parser.error("--source and --retry-invalid cannot be used together")

    settings = Settings()
    qdrant = QdrantClient(url=settings.qdrant_url)
    try:
        chunks = load_chunks(qdrant, settings.qdrant_collection)
    finally:
        qdrant.close()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    existing_rows = (
        [json.loads(line) for line in OUT.open() if line.strip()] if OUT.exists() else []
    )
    latest = {row["candidate_id"]: row for row in existing_rows}
    existing_ids = set(latest)
    if args.source:
        pool = [chunk for chunk in chunks if chunk["chunk_id"] not in existing_ids]
        selected = select_chunks(pool, quotas={args.source: args.n})
    else:
        selected = select_chunks(chunks, quotas=QUOTAS)

    print(f"loaded {len(chunks)} chunks, selected {len(selected)}")
    print("by source:", dict(Counter(chunk["source"] for chunk in selected)))
    print("table chunks:", sum(bool(chunk.get("is_table")) for chunk in selected))
    if args.dry_run:
        return

    done = (
        {candidate_id for candidate_id, row in latest.items() if not row["auto_problems"]}
        if args.retry_invalid
        else existing_ids
    )
    todo = [chunk for chunk in selected if chunk["chunk_id"] not in done]
    print(f"already generated: {len(done)}, to generate: {len(todo)}")

    llm = LLMClient.from_settings()
    ok = failed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as executor, OUT.open("a") as output:
        futures = {executor.submit(generate, llm, chunk) for chunk in todo}
        for future in as_completed(futures):
            try:
                row = future.result()
            except BudgetExceededError as error:
                print("STOP:", error)
                for pending in futures:
                    pending.cancel()
                break
            except (APIError, OSError, ValueError, RuntimeError) as error:
                failed += 1
                print("failed:", repr(error)[:200])
                continue
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()
            ok += 1

    print(f"written={ok} failed={failed} spent=${llm.spent_usd():.4f}")
    rows_by_id = {}
    for line in OUT.open():
        if line.strip():
            row = json.loads(line)
            rows_by_id[row["candidate_id"]] = row
    rows = list(rows_by_id.values())
    print(
        "auto problems:", dict(Counter(problem for row in rows for problem in row["auto_problems"]))
    )
    print(
        "passed automatic checks:", sum(not row["auto_problems"] for row in rows), "of", len(rows)
    )


if __name__ == "__main__":
    main()
