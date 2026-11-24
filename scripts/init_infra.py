"""Idempotent infrastructure bootstrap. Safe to run any number of times (`make init`).

1. Postgres: apply any unapplied SQL files from migrations/ (tracked in schema_migrations).
2. MinIO:    create the raw-documents bucket if it does not exist.

Qdrant collection creation is deliberately NOT here: it belongs to the indexing layer (week 2).
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import psycopg
from minio import Minio

from enterprise_search.config import settings

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"
ADVISORY_LOCK_ID = 727_274  # arbitrary constant: stops two runners migrating at once

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("init_infra")


def apply_migrations() -> None:
    conn = psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password,
        dbname=settings.postgres_db,
        autocommit=True,
    )
    with conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (ADVISORY_LOCK_ID,))
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version    TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}

        files = sorted(MIGRATIONS_DIR.glob("*.sql"))
        if not files:
            raise SystemExit(f"No migration files found in {MIGRATIONS_DIR}")

        for path in files:
            if path.stem in applied:
                log.info("migration %s already applied", path.stem)
                continue
            log.info("applying migration %s", path.stem)
            # One transaction per migration: it fully applies or not at all.
            with conn.transaction():
                conn.execute(path.read_text())
                conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (path.stem,))
        conn.execute("SELECT pg_advisory_unlock(%s)", (ADVISORY_LOCK_ID,))


def ensure_bucket() -> None:
    client = Minio(
        settings.minio_endpoint,
        access_key=settings.minio_root_user,
        secret_key=settings.minio_root_password,
        secure=False,  # local dev only; v2 uses real S3 over TLS
    )
    if client.bucket_exists(settings.minio_bucket):
        log.info("bucket %s already exists", settings.minio_bucket)
    else:
        client.make_bucket(settings.minio_bucket)
        log.info("created bucket %s", settings.minio_bucket)


def main() -> int:
    try:
        apply_migrations()
        ensure_bucket()
    except Exception as exc:  # noqa: BLE001 - top-level CLI: report and exit non-zero
        log.error("init failed: %s", exc)
        return 1
    log.info("infrastructure ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
