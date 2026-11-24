"""Smoke test: proves the local stack is not just running but actually usable (`make smoke`).

Exit code 0 = everything ready, 1 = at least one check failed.
"""

from __future__ import annotations

import sys
from collections.abc import Callable

import httpx
import psycopg
from minio import Minio

from enterprise_search.config import settings

EXPECTED_TABLES = {
    "schema_migrations",
    "access_groups",
    "documents",
    "document_versions",
    "document_acl",
    "sync_state",
    "eval_runs",
    "eval_metrics",
}


def check_postgres() -> str:
    with psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password,
        dbname=settings.postgres_db,
        connect_timeout=5,
    ) as conn:
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    missing = EXPECTED_TABLES - {r[0] for r in rows}
    if missing:
        raise RuntimeError(f"missing tables {sorted(missing)} (run `make init`)")
    return f"{len(EXPECTED_TABLES)} tables present"


def check_minio() -> str:
    client = Minio(
        settings.minio_endpoint,
        access_key=settings.minio_root_user,
        secret_key=settings.minio_root_password,
        secure=False,
    )
    if not client.bucket_exists(settings.minio_bucket):
        raise RuntimeError(f"bucket '{settings.minio_bucket}' missing (run `make init`)")
    return f"bucket '{settings.minio_bucket}' exists"


def check_qdrant() -> str:
    resp = httpx.get(f"{settings.qdrant_url}/readyz", timeout=5)
    resp.raise_for_status()
    return "ready"


CHECKS: list[tuple[str, Callable[[], str]]] = [
    ("postgres", check_postgres),
    ("minio", check_minio),
    ("qdrant", check_qdrant),
]


def main() -> int:
    failed = False
    for name, fn in CHECKS:
        try:
            print(f"[ OK ] {name:<9} {fn()}")
        except Exception as exc:  # noqa: BLE001 - report every failure, don't stop at the first
            failed = True
            print(f"[FAIL] {name:<9} {exc}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
