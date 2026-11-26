from __future__ import annotations

from datetime import UTC, datetime

from enterprise_search.connectors.base import DocumentRef


class Registry:
    """Postgres document registry. Works with any DB-API connection (%s style)."""

    def __init__(self, conn) -> None:
        self._conn = conn

    def rollback(self) -> None:
        self._conn.rollback()

    def known_versions(self, dataset: str) -> dict[str, str]:
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT doc_id, current_version FROM documents "
                "WHERE source = %s AND status = 'active'",
                (dataset,),
            )
            return {row[0]: row[1] for row in cur.fetchall()}

    def commit_version(
        self,
        ref: DocumentRef,
        *,
        uri: str,
        title: str,
        doc_type: str,
        groups: list[str],
        chunk_count: int,
    ) -> None:
        """Call ONLY after the document is fully indexed (see ADR 0004)."""
        now = datetime.now(UTC)
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO documents (doc_id, source, uri, title, doc_type,
                    current_version, status, updated_at, last_synced_at, deleted_at)
                VALUES (%s, %s, %s, %s, %s, %s, 'active', %s, %s, NULL)
                ON CONFLICT (doc_id) DO UPDATE SET
                    uri = EXCLUDED.uri, title = EXCLUDED.title,
                    doc_type = EXCLUDED.doc_type,
                    current_version = EXCLUDED.current_version,
                    status = 'active', updated_at = EXCLUDED.updated_at,
                    last_synced_at = EXCLUDED.last_synced_at, deleted_at = NULL
                """,
                (ref.doc_id, ref.dataset, uri, title, doc_type, ref.version, now, now),
            )
            cur.execute(
                "DELETE FROM document_versions WHERE doc_id = %s AND version = %s",
                (ref.doc_id, ref.version),
            )
            cur.execute(
                "INSERT INTO document_versions (doc_id, version, chunk_count, ingested_at) "
                "VALUES (%s, %s, %s, %s)",
                (ref.doc_id, ref.version, chunk_count, now),
            )
            cur.execute("DELETE FROM document_acl WHERE doc_id = %s", (ref.doc_id,))
            cur.executemany(
                "INSERT INTO document_acl (doc_id, group_id) VALUES (%s, %s)",
                [(ref.doc_id, group) for group in groups],
            )
        self._conn.commit()

    def mark_deleted(self, doc_ids: list[str]) -> None:
        if not doc_ids:
            return
        now = datetime.now(UTC)
        with self._conn.cursor() as cur:
            cur.execute(
                "UPDATE documents SET status = 'deleted', deleted_at = %s, "
                "last_synced_at = %s WHERE doc_id = ANY(%s)",
                (now, now, doc_ids),
            )
        self._conn.commit()

    def record_sync(self, source: str, status: str, error: str | None = None) -> None:
        now = datetime.now(UTC)
        with self._conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO sync_state (source, last_run_at, last_status, last_error)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (source) DO UPDATE SET last_run_at = EXCLUDED.last_run_at,
                    last_status = EXCLUDED.last_status, last_error = EXCLUDED.last_error
                """,
                (source, now, status, error),
            )
        self._conn.commit()
