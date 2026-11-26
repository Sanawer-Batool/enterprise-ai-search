import argparse
from pathlib import Path

import yaml

from enterprise_search.config import load_yaml_config
from enterprise_search.connectors.local_folder import LocalFolderConnector
from enterprise_search.ingestion.chunking import chunk_parsed
from enterprise_search.ingestion.parsing import parse_document
from enterprise_search.ingestion.tokens import approx_tokens, hf_counter
from enterprise_search.security.acl_policy import load_policy

ap = argparse.ArgumentParser()
ap.add_argument("dataset")
ap.add_argument("--sample", type=int, default=200)
ap.add_argument("--real-tokens", action="store_true", help="use the BGE-M3 tokenizer")
ap.add_argument("--show", action="store_true", help="print chunks of one multi-chunk doc")
args = ap.parse_args()

cfg = yaml.safe_load(Path("configs/sources.yaml").read_text())
src = cfg["sources"][args.dataset]
tune = load_yaml_config()["chunking"]
count = hf_counter() if args.real_tokens else approx_tokens
target = tune["target_tokens"]

conn = LocalFolderConnector(
    args.dataset,
    Path(cfg["data_root"]) / src["path"],
    load_policy(),
    include_ext=src["include_ext"],
    max_files=args.sample,
)
sizes, tables, no_chunks, shown = [], 0, [], False
big = []
for ref in conn.scan():
    chunks = chunk_parsed(
        parse_document(ref.key, conn.fetch(ref.doc_id)),
        count,
        target,
        tune["overlap_tokens"],
        tune["keep_tables_whole"],
        table_max_tokens=tune.get("table_max_tokens", 1000),
    )
    if not chunks:
        no_chunks.append(ref.key)
    sizes += [c.token_count for c in chunks]
    big += [
        (c.token_count, ref.doc_id, c.is_table, c.text[:90].replace("\n", " "))
        for c in chunks
        if c.token_count > target * 1.25
    ]
    tables += sum(c.is_table for c in chunks)
    if args.show and not shown and len(chunks) >= 3:
        shown = True
        print(f"--- {ref.doc_id} ---")
        for c in chunks[:3]:
            print(f"[{c.token_count} tok] {' > '.join(c.section_path)}\n{c.text[:400]}\n")

sizes.sort()


def pct(p: float) -> int:
    return sizes[min(len(sizes) - 1, int(len(sizes) * p))]


print(
    f"{args.dataset}: {len(sizes)} chunks | tokens p10={pct(.1)} p50={pct(.5)} "
    f"p90={pct(.9)} max={sizes[-1]} | target={target}"
)
print(
    f"tiny (<50 tok): {sum(s < 50 for s in sizes)} | over 1.25x target: "
    f"{sum(s > target * 1.25 for s in sizes)} | table chunks: {tables} | "
    f"docs with no chunks: {len(no_chunks)} {no_chunks[:3]}"
)
print("largest:")
for t, d, is_t, s in sorted(big, reverse=True)[:5]:
    print(f"  {t:>5} tok table={is_t} {d} | {s}")
