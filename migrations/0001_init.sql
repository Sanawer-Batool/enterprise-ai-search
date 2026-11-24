-- 0001_init.sql
-- Core metadata schema for Enterprise AI Search (v1).
-- Postgres is the source of truth for *what exists and who may see it*;
-- Qdrant only holds a searchable copy of chunk vectors + payload.
-- Applied once by scripts/init_infra.py and tracked in schema_migrations.

-- Access groups (HR, Finance, ...). Seeded by scripts/simulate_acl.py, not here.
CREATE TABLE access_groups (
    group_id    TEXT PRIMARY KEY,
    description TEXT
);

-- Document registry: one row per source document, holding its CURRENT state.
CREATE TABLE documents (
    doc_id          TEXT PRIMARY KEY,
    source          TEXT NOT NULL,               -- 'local_folder', 'postgres_products', ...
    uri             TEXT NOT NULL,               -- MinIO key / URL of the raw file
    title           TEXT,
    doc_type        TEXT,                        -- policy, product, wiki, docs, filing, ...
    current_version TEXT NOT NULL,               -- content hash of the latest ingested version
    status          TEXT NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'deleted')),
    updated_at      TIMESTAMPTZ NOT NULL,        -- when the SOURCE says it last changed
    last_synced_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at      TIMESTAMPTZ                  -- soft delete: keeps history, drives index cleanup
);
CREATE INDEX idx_documents_source_status ON documents (source, status);

-- Version history: lets us detect "unchanged" (skip) vs "changed" (re-chunk, re-embed).
CREATE TABLE document_versions (
    doc_id       TEXT NOT NULL REFERENCES documents (doc_id) ON DELETE CASCADE,
    version      TEXT NOT NULL,
    chunk_count  INTEGER,
    ingested_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (doc_id, version)
);

-- Which groups may see which document (normalised; copied into Qdrant payload at index time).
CREATE TABLE document_acl (
    doc_id   TEXT NOT NULL REFERENCES documents (doc_id) ON DELETE CASCADE,
    group_id TEXT NOT NULL REFERENCES access_groups (group_id),
    PRIMARY KEY (doc_id, group_id)
);
CREATE INDEX idx_document_acl_group ON document_acl (group_id);

-- Per-source sync bookmark for incremental ingestion.
CREATE TABLE sync_state (
    source       TEXT PRIMARY KEY,
    cursor       TEXT,                           -- e.g. last-seen timestamp or manifest hash
    last_run_at  TIMESTAMPTZ,
    last_status  TEXT,                           -- 'ok' | 'failed'
    last_error   TEXT
);

-- Evaluation results: every scorecard run is stored so changes can be compared with numbers.
CREATE TABLE eval_runs (
    run_id     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    label      TEXT NOT NULL,                    -- e.g. 'dense-baseline', 'hybrid+rerank'
    git_sha    TEXT,
    config     JSONB NOT NULL DEFAULT '{}'::jsonb  -- snapshot of settings used for the run
);

CREATE TABLE eval_metrics (
    run_id UUID NOT NULL REFERENCES eval_runs (run_id) ON DELETE CASCADE,
    metric TEXT NOT NULL,                        -- 'recall', 'mrr', 'ndcg', 'faithfulness', ...
    k      INTEGER NOT NULL DEFAULT 0,           -- cutoff for @k metrics, 0 if not applicable
    value  DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (run_id, metric, k)
);
