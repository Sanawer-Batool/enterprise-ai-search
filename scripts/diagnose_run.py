"""List queries that were not ranked first or missed evidence. Usage: diagnose_run.py RUN.json"""

import json
import sys
from pathlib import Path

run = json.loads(Path(sys.argv[1]).read_text())
for q in run["queries"]:
    metrics = q["metrics"]
    not_first = metrics["recall@1"] < 1.0
    ev_miss = any(metrics[key] == 0.0 for key in ("evidence@5", "evidence@10"))
    if not (not_first or ev_miss):
        continue
    gold, top = q["gold_doc_id"], q["top_docs"]
    rank = top.index(gold) + 1 if gold in top else None
    print(f"[{q['query_id']}] {q['source']} | {q['question'][:100]}")
    print(f"  gold : {gold}")
    print(
        f"  gold doc rank: {rank or 'not in top 5'} | "
        f"ev@5={metrics['evidence@5']} ev@10={metrics['evidence@10']}"
    )
    for doc in top[:3]:
        print(f"  top  : {doc}{'  <-- gold' if doc == gold else ''}")
    print()
