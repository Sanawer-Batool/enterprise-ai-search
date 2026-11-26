import time
from datetime import UTC, datetime
from pathlib import Path

import yaml

from enterprise_search.config import load_yaml_config
from enterprise_search.connectors.local_folder import LocalFolderConnector
from enterprise_search.embeddings.bge_m3 import BgeM3Embedder
from enterprise_search.ingestion.pipeline import embed_text, process_document
from enterprise_search.ingestion.tokens import hf_counter
from enterprise_search.security.acl_policy import load_policy

cfg = yaml.safe_load(Path("configs/sources.yaml").read_text())
src = cfg["sources"]["kubernetes"]
tune = load_yaml_config()
emb = tune["embedding"]

t0 = time.time()
embedder = BgeM3Embedder(batch_size=emb["batch_size"], max_length=emb["max_length"])
print(f"model load: {time.time() - t0:.0f}s")

count = hf_counter()
conn = LocalFolderConnector(
    "kubernetes",
    Path(cfg["data_root"]) / src["path"],
    load_policy(),
    include_ext=src["include_ext"],
    max_files=40,
)
now = datetime.now(UTC)
texts: list[str] = []
for ref in conn.scan():
    _, chunks = process_document(
        ref,
        conn.fetch(ref.doc_id),
        doc_type="docs",
        groups=[],
        updated_at=now,
        count=count,
        tune=tune["chunking"],
    )
    texts += [embed_text(c, emb["with_context"]) for c in chunks]
texts = texts[:128]

embedder.embed(texts[:8])
t = time.time()
out = embedder.embed(texts)
dt = time.time() - t
rate = len(texts) / dt
print(f"{len(texts)} chunks in {dt:.1f}s = {rate:.1f} chunks/s")
print(f"~90,000 chunks would take ~{90_000 / rate / 3600:.1f} h")
print(
    f"dense dim: {len(out[0].dense)} | sparse non-zeros (first chunk): {len(out[0].sparse.indices)}"
)
