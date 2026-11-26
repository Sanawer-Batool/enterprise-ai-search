from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from enterprise_search.connectors.base import Connector, plan_sync
from enterprise_search.embeddings.base import Embedder
from enterprise_search.ids import content_version
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.ingestion.pipeline import embed_text, process_document
from enterprise_search.ingestion.raw_store import RawStore
from enterprise_search.ingestion.registry import Registry
from enterprise_search.ingestion.tokens import TokenCounter


@dataclass
class SyncResult:
    new: int = 0
    updated: int = 0
    unchanged: int = 0
    deleted: int = 0
    chunks: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)


def run_sync(
    connector: Connector,
    *,
    registry: Registry,
    store: QdrantStore,
    raw: RawStore,
    embedder: Embedder,
    count: TokenCounter,
    tune: dict,
    doc_type: str,
    reindex: bool = False,
    on_progress: Callable[[int, int, SyncResult], None] | None = None,
) -> SyncResult:
    refs = connector.scan()
    plan = plan_sync(
        refs,
        registry.known_versions(connector.dataset),
        allow_deletes=not connector.is_partial,
    )
    result = SyncResult(
        new=len(plan.new),
        updated=len(plan.updated),
        unchanged=plan.unchanged,
        deleted=len(plan.deleted),
    )
    todo = refs if reindex else plan.to_ingest
    emb_cfg = tune["embedding"]

    for i, ref in enumerate(todo, 1):
        try:
            data = connector.fetch(ref.doc_id)
            if content_version(data) != ref.version:
                continue
            groups = connector.get_permissions(ref.doc_id)
            name = raw.put(ref.dataset, ref.key, data)
            title, chunks = process_document(
                ref,
                data,
                doc_type=doc_type,
                groups=groups,
                updated_at=datetime.now(UTC),
                count=count,
                tune=tune["chunking"],
            )
            if chunks:
                embs = embedder.embed(
                    [embed_text(chunk, emb_cfg["with_context"]) for chunk in chunks]
                )
                store.upsert_chunks(chunks, embs)
            store.delete_other_chunks(ref.doc_id, [chunk.chunk_id for chunk in chunks])
            registry.commit_version(
                ref,
                uri=raw.uri(name),
                title=title,
                doc_type=doc_type,
                groups=groups,
                chunk_count=len(chunks),
            )
            result.chunks += len(chunks)
        except Exception as exc:  # noqa: BLE001
            registry.rollback()
            result.failed.append((ref.doc_id, repr(exc)[:200]))

        if on_progress and (i % 25 == 0 or i == len(todo)):
            on_progress(i, len(todo), result)

    for doc_id in plan.deleted:
        store.delete_doc(doc_id)
    registry.mark_deleted(plan.deleted)

    if result.failed:
        registry.record_sync(
            connector.dataset,
            "error",
            f"{len(result.failed)} docs failed, first: {result.failed[0]}",
        )
    else:
        registry.record_sync(connector.dataset, "ok")
    return result
