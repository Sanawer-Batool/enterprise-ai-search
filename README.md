# Enterprise AI Search & Knowledge Platform

Natural-language search and grounded question answering over enterprise-style documents,
policies and product data. Learning project: public datasets, simulated enterprise features
(access groups, freshness).

<img width="1824" height="957" alt="image" src="https://github.com/user-attachments/assets/afbf8a0d-eeed-41e5-898e-14723ee5272a" />


## Architecture (v1, local)
Ingestion: connectors -> parse -> structure-aware chunk -> ACL/metadata enrich -> embed -> index (Qdrant)
Query: FastAPI -> hybrid retrieval (dense + sparse, ACL-filtered) -> RRF -> rerank -> grounded LLM answer with citations
Cross-cutting: evaluation harness, structured logging, Docker Compose.
See `docs/architecture.md` and `docs/diagrams/`.

## Ingestion sources
Markdown and reStructuredText folders, compliance PDFs, SEC 10-K submissions, and products
loaded into Postgres are supported. Run `make init` before loading products, then use
`python scripts/load_products.py` and `python scripts/run_ingestion.py <source>`.
Use `--sample-pct N` for deterministic partial runs; partial runs do not delete unsampled docs.
Use `--reindex` after parser or chunking changes. Run `python scripts/sec_headings_report.py`
to inspect SEC Part/Item coverage.

## Quick start
```bash
cp .env.example .env
make setup        # create venv + install deps
make up           # start postgres, minio, qdrant
make test         # unit tests
make api          # run API on :8000
```

## Repo map
- `src/enterprise_search/`  application code (one package per pipeline stage)
- `tests/`                  unit + integration tests (ACL isolation, ingestion idempotency)
- `scripts/`                data download, ACL simulation, ingestion and eval runners
- `configs/`                settings (chunk size, models, top-k, thresholds)
- `data/`                   raw / processed / eval data (git-ignored)
- `docs/`                   plan, architecture, decision records (ADRs), diagrams
- `infra/`                  v2 AWS infrastructure as code (later)

## Rules of this repo
1. Every component sits behind an interface (embedder, retriever, reranker, LLM).
2. No change is kept unless the evaluation scorecard justifies it.
3. Access control is enforced at retrieval time, and is covered by an automated test.
