from datetime import UTC, datetime

from qdrant_client import QdrantClient

from enterprise_search.embeddings.base import Embedding, SparseVec
from enterprise_search.ids import make_chunk_id
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.schemas import Chunk

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def chunks(doc_id: str, version: str, n: int) -> list[Chunk]:
    return [
        Chunk(
            chunk_id=make_chunk_id(doc_id, version, i),
            doc_id=doc_id,
            chunk_index=i,
            text=f"t{i}",
            token_count=1,
            source="kubernetes",
            version=version,
            updated_at=NOW,
            acl_groups=["Engineering"],
        )
        for i in range(n)
    ]


def embs(n: int) -> list[Embedding]:
    return [Embedding([0.1, 0.2, 0.3, 0.4], SparseVec([1, 2], [0.5, 0.3]))] * n


def store() -> QdrantStore:
    s = QdrantStore(QdrantClient(":memory:"), "t", dense_dim=4)
    s.ensure_collection()
    return s


def test_upsert_is_idempotent():
    s = store()
    c = chunks("k:a", "v1", 3)
    s.upsert_chunks(c, embs(3))
    s.upsert_chunks(c, embs(3))
    assert s.count() == 3


def test_update_removes_stale_chunks_including_tail():
    s = store()
    s.upsert_chunks(chunks("k:a", "v1", 3), embs(3))
    new = chunks("k:a", "v2", 2)
    s.upsert_chunks(new, embs(2))
    assert s.count() == 5
    s.delete_stale_versions("k:a", "v2")
    assert s.chunk_ids_for("k:a") == sorted(c.chunk_id for c in new)


def test_update_to_zero_chunks_removes_everything():
    s = store()
    s.upsert_chunks(chunks("k:a", "v1", 3), embs(3))
    s.delete_stale_versions("k:a", "v2")
    assert s.count() == 0


def test_delete_other_chunks_handles_same_version_reindex_and_zero():
    s = store()
    s.upsert_chunks(chunks("k:a", "v1", 4), embs(4))
    s.upsert_chunks(chunks("k:b", "v1", 2), embs(2))
    keep = chunks("k:a", "v1", 2)
    s.upsert_chunks(keep, embs(2))
    s.delete_other_chunks("k:a", [c.chunk_id for c in keep])
    assert s.chunk_ids_for("k:a") == sorted(c.chunk_id for c in keep)
    assert len(s.chunk_ids_for("k:b")) == 2
    s.delete_other_chunks("k:a", [])
    assert s.chunk_ids_for("k:a") == []


def test_delete_doc_only_touches_that_doc():
    s = store()
    s.upsert_chunks(chunks("k:a", "v1", 2), embs(2))
    s.upsert_chunks(chunks("k:b", "v1", 2), embs(2))
    s.delete_doc("k:a")
    assert s.chunk_ids_for("k:a") == [] and len(s.chunk_ids_for("k:b")) == 2
