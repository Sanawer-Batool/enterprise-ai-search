import hashlib
import uuid
from types import SimpleNamespace

import psycopg
import pytest
from minio import Minio
from qdrant_client import QdrantClient

from enterprise_search.config import settings
from enterprise_search.connectors.local_folder import LocalFolderConnector
from enterprise_search.embeddings.base import Embedder, Embedding, SparseVec
from enterprise_search.ids import content_version
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.ingestion.raw_store import RawStore
from enterprise_search.ingestion.registry import Registry
from enterprise_search.ingestion.runner import run_sync

pytestmark = pytest.mark.integration

TUNE = {
    "chunking": {
        "target_tokens": 100,
        "overlap_tokens": 20,
        "keep_tables_whole": True,
        "table_max_tokens": 1000,
    },
    "embedding": {"with_context": True},
}


class FakeEmbedder(Embedder):
    dense_dim = 1024

    def embed(self, texts: list[str]) -> list[Embedding]:
        result = []
        for text in texts:
            digest = hashlib.sha256(text.encode()).digest()
            dense = [(digest[i % 32] - 128) / 128 for i in range(1024)]
            sparse = SparseVec([digest[0], 256 + digest[1]], [0.5, 0.25])
            result.append(Embedding(dense, sparse))
        return result


class BrokenEmbedder(Embedder):
    dense_dim = 1024

    def embed(self, texts: list[str]) -> list[Embedding]:
        raise RuntimeError("embedder down")


class StubAcl:
    def groups_for(self, doc_id: str) -> list[str]:
        return ["Engineering"]


def body(n: int, tag: str = "") -> str:
    return "# T\n\n" + "\n\n".join(f"paragraph {tag}{i} " + "word " * 40 for i in range(n))


@pytest.fixture
def env(tmp_path):
    dataset = f"itest{uuid.uuid4().hex[:8]}"
    collection = f"chunks_{dataset}"
    conn = None
    try:
        conn = psycopg.connect(settings.postgres_dsn, connect_timeout=3)
        qc = QdrantClient(url=settings.qdrant_url, timeout=5)
        qc.get_collections()
    except Exception as exc:  # noqa: BLE001
        if conn is not None:
            conn.close()
        pytest.skip(f"stack not running: {exc}")

    minio = Minio(
        settings.minio_endpoint,
        access_key=settings.minio_root_user,
        secret_key=settings.minio_root_password,
        secure=False,
    )
    store = QdrantStore(qc, collection, dense_dim=1024)
    store.ensure_collection()
    yield SimpleNamespace(
        dataset=dataset,
        tmp=tmp_path,
        conn=conn,
        qc=qc,
        store=store,
        collection=collection,
        registry=Registry(conn),
        minio=minio,
        raw=RawStore(minio, settings.minio_bucket),
        connector=LocalFolderConnector(dataset, tmp_path, StubAcl(), include_ext=[".md"]),
    )

    qc.delete_collection(collection)
    for obj in minio.list_objects(settings.minio_bucket, prefix=f"{dataset}/", recursive=True):
        minio.remove_object(settings.minio_bucket, obj.object_name)
    with conn.cursor() as cur:
        like = f"{dataset}:%"
        cur.execute("DELETE FROM document_acl WHERE doc_id LIKE %s", (like,))
        cur.execute("DELETE FROM document_versions WHERE doc_id LIKE %s", (like,))
        cur.execute("DELETE FROM documents WHERE doc_id LIKE %s", (like,))
        cur.execute("DELETE FROM sync_state WHERE source = %s", (dataset,))
    conn.commit()
    conn.close()


def sync(env, embedder=None, tune=None, **kwargs):
    return run_sync(
        env.connector,
        registry=env.registry,
        store=env.store,
        raw=env.raw,
        embedder=embedder or FakeEmbedder(),
        count=lambda text: len(text.split()),
        tune=tune or TUNE,
        doc_type="docs",
        **kwargs,
    )


def pg_chunks(env) -> int:
    with env.conn.cursor() as cur:
        cur.execute(
            "SELECT coalesce(sum(v.chunk_count), 0) FROM document_versions v "
            "JOIN documents d ON d.doc_id = v.doc_id "
            "AND d.current_version = v.version "
            "WHERE d.source = %s AND d.status = 'active'",
            (env.dataset,),
        )
        return int(cur.fetchone()[0])


def pg_status(env, key: str):
    with env.conn.cursor() as cur:
        cur.execute(
            "SELECT status, deleted_at FROM documents WHERE doc_id = %s",
            (f"{env.dataset}:{key}",),
        )
        return cur.fetchone()


def ids(env, key: str) -> list[str]:
    return env.store.chunk_ids_for(f"{env.dataset}:{key}")


def test_first_sync_postgres_minio_matches_qdrant(env):
    first = body(6)
    (env.tmp / "a.md").write_text(first)
    (env.tmp / "b.md").write_text(body(3))

    result = sync(env)

    assert (result.new, result.failed) == (2, [])
    assert pg_chunks(env) == env.store.count() > 2
    assert set(env.registry.known_versions(env.dataset)) == {
        f"{env.dataset}:a.md",
        f"{env.dataset}:b.md",
    }
    assert env.minio.stat_object(settings.minio_bucket, f"{env.dataset}/a.md").size == len(
        first.encode()
    )
    with env.conn.cursor() as cur:
        cur.execute(
            "SELECT uri FROM documents WHERE doc_id = %s",
            (f"{env.dataset}:a.md",),
        )
        assert cur.fetchone()[0] == env.raw.uri(f"{env.dataset}/a.md")


def test_second_sync_is_idempotent(env):
    (env.tmp / "a.md").write_text(body(6))
    (env.tmp / "b.md").write_text(body(3))
    sync(env)
    before = (ids(env, "a.md"), ids(env, "b.md"), env.store.count())

    result = sync(env)

    assert (result.new, result.updated, result.deleted, result.unchanged) == (0, 0, 0, 2)
    assert (ids(env, "a.md"), ids(env, "b.md"), env.store.count()) == before


def test_edit_replaces_chunks_with_no_stale_tail(env):
    (env.tmp / "a.md").write_text(body(8))
    sync(env)
    old_ids = ids(env, "a.md")
    new_text = body(2, tag="new")
    (env.tmp / "a.md").write_text(new_text)

    result = sync(env)

    new_ids = ids(env, "a.md")
    assert result.updated == 1
    assert new_ids and set(new_ids).isdisjoint(old_ids) and len(new_ids) < len(old_ids)
    assert env.registry.known_versions(env.dataset)[f"{env.dataset}:a.md"] == (
        content_version(new_text.encode())
    )
    assert pg_chunks(env) == env.store.count()


def test_delete_then_restore(env):
    (env.tmp / "a.md").write_text(body(4))
    (env.tmp / "b.md").write_text(body(4))
    sync(env)
    (env.tmp / "a.md").unlink()

    result = sync(env)

    status, deleted_at = pg_status(env, "a.md")
    assert result.deleted == 1 and ids(env, "a.md") == [] and ids(env, "b.md")
    assert status == "deleted" and deleted_at is not None
    assert set(env.registry.known_versions(env.dataset)) == {f"{env.dataset}:b.md"}
    assert pg_chunks(env) == env.store.count()

    (env.tmp / "a.md").write_text(body(4))
    result = sync(env)
    assert result.new == 1 and ids(env, "a.md")
    assert pg_status(env, "a.md")[0] == "active"


def test_failed_document_is_retried_next_run(env):
    (env.tmp / "a.md").write_text(body(4))

    result = sync(env, embedder=BrokenEmbedder())

    assert len(result.failed) == 1
    assert env.registry.known_versions(env.dataset) == {}
    assert env.store.count() == 0
    result = sync(env)
    assert result.failed == [] and ids(env, "a.md")


def test_doc_with_no_chunks_is_registered_not_failed(env):
    (env.tmp / "empty_page.md").write_text("---\ntitle: Empty\n---\n")

    result = sync(env)

    assert result.failed == [] and env.store.count() == 0
    assert f"{env.dataset}:empty_page.md" in env.registry.known_versions(env.dataset)


def test_reindex_with_different_chunking_leaves_no_stale_chunks(env):
    (env.tmp / "a.md").write_text(body(8))
    sync(env)
    before = len(ids(env, "a.md"))
    big = {**TUNE, "chunking": {**TUNE["chunking"], "target_tokens": 400}}

    result = sync(env, tune=big, reindex=True)

    assert result.failed == [] and len(ids(env, "a.md")) < before
    assert pg_chunks(env) == env.store.count()
