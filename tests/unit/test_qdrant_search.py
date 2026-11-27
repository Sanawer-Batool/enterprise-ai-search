import uuid

from qdrant_client import QdrantClient, models

from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.security.acl import acl_filter


def _store():
    client = QdrantClient(":memory:")
    store = QdrantStore(client, "t", dense_dim=4)
    store.ensure_collection()
    a, b = str(uuid.uuid4()), str(uuid.uuid4())
    points = [
        models.PointStruct(
            id=a,
            vector={
                "dense": [1, 0, 0, 0],
                "sparse": models.SparseVector(indices=[1], values=[1.0]),
            },
            payload={"doc_id": "dA", "acl_groups": ["hr"]},
        ),
        models.PointStruct(
            id=b,
            vector={
                "dense": [0, 1, 0, 0],
                "sparse": models.SparseVector(indices=[2], values=[1.0]),
            },
            payload={"doc_id": "dB", "acl_groups": ["finance"]},
        ),
    ]
    client.upsert("t", points=points, wait=True)
    return store, a, b


def test_dense_search_returns_nearest_first():
    store, a, b = _store()

    hits = store.search_dense([0.9, 0.1, 0, 0], limit=2)

    assert [hit.chunk_id for hit in hits] == [a, b]


def test_sparse_search_matches_on_shared_terms():
    store, _, b = _store()

    hits = store.search_sparse([2], [1.0], limit=2)

    assert hits[0].chunk_id == b


def test_acl_filter_excludes_other_groups():
    store, _, b = _store()

    hits = store.search_dense([1, 0, 0, 0], limit=5, acl=acl_filter(["finance"]))

    assert {hit.chunk_id for hit in hits} == {b}


def test_empty_acl_matches_no_chunks():
    store, _, _ = _store()

    hits = store.search_dense([1, 0, 0, 0], limit=5, acl=acl_filter([]))

    assert hits == []
