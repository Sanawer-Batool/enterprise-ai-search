"""Spot-check CLI for golden-set candidates. Resumable: every decision is saved immediately."""

import json
import textwrap
from collections import Counter
from pathlib import Path

EVAL = Path("data/eval")
CANDIDATES = EVAL / "candidates.jsonl"
REVIEWS = EVAL / "reviews.jsonl"
GOLDEN = EVAL / "golden.jsonl"
REASONS = {
    "1": "not_self_contained",
    "2": "answer_not_in_chunk",
    "3": "trivial_or_copied",
    "4": "ambiguous_gold_doc",
    "5": "other",
}


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open() as file:
        return [json.loads(line) for line in file if line.strip()]


def append_jsonl(path: Path, row: dict) -> None:
    with path.open("a") as file:
        file.write(json.dumps(row, ensure_ascii=False) + "\n")


def ask(prompt: str, allowed: str) -> str:
    while True:
        key = input(prompt).strip().lower()
        if key and key[0] in allowed:
            return key[0]


def show(candidate: dict, index: int, total: int) -> None:
    print("\n" + "=" * 100)
    print(
        f"[{index}/{total}] {candidate['source']} | {candidate['title']} | "
        f"{' > '.join(candidate['section_path'] or [])}"
        f" | table={candidate['is_table']} | type={candidate['question_type']} "
        f"| copy={candidate['copy_ratio']}"
    )
    print("-" * 100)
    text = candidate["chunk_text"]
    print(text[:1500] + ("\n... [truncated]" if len(text) > 1500 else ""))
    print("-" * 100)
    print("QUESTION :", candidate["question"])
    print("ANSWER   :", textwrap.shorten(candidate["answer"], 400))
    print("EVIDENCE :", textwrap.shorten(candidate["evidence_quote"], 300))
    if candidate.get("question_type") == "product_search":
        print(
            "PRODUCT MODE (evidence is empty by design). Check: would a shopper type this? "
            "is every attribute in the query true for the listing above? "
            "specific enough to be a strong match?"
        )
    else:
        print(
            "Check: self-contained? answer really in the text? only THIS document answers it? "
            "not just copied words?"
        )


def export_and_summarize() -> None:
    candidates = {c["candidate_id"]: c for c in read_jsonl(CANDIDATES)}
    latest = {r["candidate_id"]: r for r in read_jsonl(REVIEWS)}
    accepted = []
    for candidate_id, review in latest.items():
        if review["decision"] == "accept" and candidate_id in candidates:
            candidate = candidates[candidate_id]
            accepted.append(
                {
                    "query_id": f"q-{candidate_id[:8]}",
                    "question": review.get("question") or candidate["question"],
                    "reference_answer": candidate["answer"],
                    "gold_doc_id": candidate["doc_id"],
                    "gold_section_path": candidate["section_path"],
                    "evidence_quote": candidate["evidence_quote"],
                    "source": candidate["source"],
                    "doc_type": candidate["doc_type"],
                    "question_type": candidate["question_type"],
                    "is_table": candidate["is_table"],
                    "title": candidate["title"],
                }
            )
    accepted.sort(key=lambda item: item["query_id"])
    EVAL.mkdir(parents=True, exist_ok=True)
    with GOLDEN.open("w") as file:
        for item in accepted:
            file.write(json.dumps(item, ensure_ascii=False) + "\n")

    reviewed = len(latest)
    rejected = Counter(
        review["reason"] for review in latest.values() if review["decision"] == "reject"
    )
    auto = Counter(
        problem for candidate in candidates.values() for problem in candidate["auto_problems"]
    )
    print("\n--- summary ---")
    print(
        f"generated={len(candidates)} "
        f"auto-rejected={sum(bool(candidate['auto_problems']) for candidate in candidates.values())} "
        f"{dict(auto)}"
    )
    if reviewed:
        print(
            f"human reviewed={reviewed} accepted={len(accepted)} "
            f"accept rate={len(accepted) / reviewed:.0%}"
        )
    else:
        print("human reviewed=0")
    print("human reject reasons:", dict(rejected))
    print("golden by source:", dict(Counter(item["source"] for item in accepted)))
    print(f"wrote {GOLDEN} ({len(accepted)} queries)")


def main() -> None:
    candidates_by_id = {
        candidate["candidate_id"]: candidate for candidate in read_jsonl(CANDIDATES)
    }
    candidates = list(candidates_by_id.values())
    reviewed = {review["candidate_id"] for review in read_jsonl(REVIEWS)}
    pending = [
        candidate
        for candidate in candidates
        if not candidate["auto_problems"] and candidate["candidate_id"] not in reviewed
    ]
    print(f"{len(pending)} candidates to review ({len(reviewed)} already done)")
    try:
        for index, candidate in enumerate(pending, 1):
            show(candidate, index, len(pending))
            key = ask("[a]ccept  [r]eject  [e]dit question  [s]kip  [q]uit > ", "arseq")
            if key == "q":
                break
            if key == "s":
                continue
            row = {"candidate_id": candidate["candidate_id"]}
            if key == "a":
                row["decision"] = "accept"
            elif key == "e":
                question = input("new question > ").strip()
                if not question:
                    continue
                row.update(decision="accept", question=question, edited=True)
            else:
                code = ask(
                    "reason 1=not self-contained 2=answer not in text 3=trivial/copied "
                    "4=ambiguous gold doc 5=other > ",
                    "12345",
                )
                row.update(decision="reject", reason=REASONS[code])
            append_jsonl(REVIEWS, row)
    except (EOFError, KeyboardInterrupt):
        print()
    export_and_summarize()


if __name__ == "__main__":
    main()
