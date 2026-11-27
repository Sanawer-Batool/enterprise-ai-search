"""Compare two eval run JSONs query by query. Usage: compare_runs.py OLD.json NEW.json"""

import argparse
import json
from collections import Counter
from pathlib import Path

METRICS = ["recall@1", "mrr", "evidence@5", "evidence@10"]


def load(path: str) -> dict:
    return json.loads(Path(path).read_text())


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("old")
    parser.add_argument("new")
    args = parser.parse_args()
    old, new = load(args.old), load(args.new)
    if old["golden_fingerprint"] != new["golden_fingerprint"]:
        print("WARNING: golden sets differ, comparison is not fair\n")
    old_q = {q["query_id"]: q for q in old["queries"]}
    up, down = Counter(), Counter()
    for query in new["queries"]:
        before = old_q.get(query["query_id"])
        if before is None:
            continue
        changes = []
        for metric in METRICS:
            a, b = before["metrics"].get(metric), query["metrics"].get(metric)
            if a is None or b is None or abs(a - b) < 1e-9:
                continue
            changes.append(f"{metric} {a:.2f}->{b:.2f}")
            (up if b > a else down)[metric] += 1
        if changes:
            print(f"[{query['query_id']}] {query['source']} | {query['question'][:90]}")
            print(f"    {', '.join(changes)}")
    print(f"\n{old['retriever']} -> {new['retriever']}")
    for metric in METRICS:
        print(f"  {metric:<12} better on {up[metric]:>2}  worse on {down[metric]:>2}")


if __name__ == "__main__":
    main()
