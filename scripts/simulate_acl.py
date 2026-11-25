"""Seed the access_groups table from configs/acl.yaml (idempotent: safe to re-run).

Document-to-group assignment is NOT done here. It is computed on the fly by
AclPolicy.groups_for(doc_id) during ingestion (week 2), so it needs no stored randomness.
"""

from __future__ import annotations

import sys

import psycopg

from enterprise_search.config import settings
from enterprise_search.security.acl_policy import load_policy


def main() -> int:
    policy = load_policy()
    with psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        user=settings.postgres_user,
        password=settings.postgres_password,
        dbname=settings.postgres_db,
    ) as conn:
        for group_id, description in policy.groups.items():
            conn.execute(
                """
                INSERT INTO access_groups (group_id, description) VALUES (%s, %s)
                ON CONFLICT (group_id) DO UPDATE SET description = EXCLUDED.description
                """,
                (group_id, description),
            )
        rows = conn.execute("SELECT group_id FROM access_groups ORDER BY group_id").fetchall()
    print(f"access_groups now holds {len(rows)} groups: {', '.join(r[0] for r in rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
