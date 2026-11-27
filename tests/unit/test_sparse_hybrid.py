from enterprise_search.embeddings.base import Embedder, Embedding, SparseVec
from enterprise_search.indexing.qdrant_store import ScoredChunk
from enterprise_search.retrieval.hybrid import HybridRetriever
from enterprise_search.retrieval.sparse import SparseRetriever


class FakeEmbedder(Embedder):
    dense_dim = 2

    def __init__(self, sparse=None):
        self.sparse = sparse if sparse is not None else SparseVec([5, 9], [0.4, 0.2])
        self.calls = 0

    def embed(self, texts):
        self.calls += 1
        return [Embedding(dense=[1.0, 0.0], sparse=self.sparse) for _ in texts]


def _chunk(cid, doc="d"):
    return ScoredChunk(
        cid,
        0.5,
        {"doc_id": f"{doc}-{cid}", "text": cid, "section_path": [], "source": "s"},
    )


class FakeStore:
    def __init__(self, dense, sparse):
        self._dense, self._sparse = dense, sparse
        self.dense_calls, self.sparse_calls = [], []

    def search_dense(self, vector, limit, acl=None):
        self.dense_calls.append((vector, limit, acl))
        return [_chunk(chunk_id) for chunk_id in self._dense]

    def search_sparse(self, indices, values, limit, acl=None):
        self.sparse_calls.append((indices, values, limit, acl))
        return [_chunk(chunk_id) for chunk_id in self._sparse]

    def close(self):
        pass


ACL = {"field": "acl_groups", "match_any": ["hr"]}


def test_sparse_retriever_passes_sparse_vector_limit_and_acl():
    store = FakeStore([], ["a"])
    hits = SparseRetriever(FakeEmbedder(), store).retrieve("q", top_k=7, acl=ACL)
    assert store.sparse_calls == [([5, 9], [0.4, 0.2], 7, ACL)]
    assert [hit.chunk_id for hit in hits] == ["a"]


def test_sparse_retriever_empty_query_vector_returns_nothing():
    store = FakeStore([], ["a"])
    assert SparseRetriever(FakeEmbedder(SparseVec([], [])), store).retrieve("q") == []
    assert store.sparse_calls == []


def test_hybrid_fuses_both_lists_and_embeds_once():
    store = FakeStore(dense=["A", "B"], sparse=["B", "C"])
    embedder = FakeEmbedder()
    hits = HybridRetriever(embedder, store).retrieve("q", top_k=10)
    assert [hit.chunk_id for hit in hits] == ["B", "A", "C"]
    assert embedder.calls == 1


def test_hybrid_passes_acl_to_both_legs():
    store = FakeStore(["A"], ["B"])
    HybridRetriever(FakeEmbedder(), store).retrieve("q", acl=ACL)
    assert store.dense_calls[0][2] == ACL
    assert store.sparse_calls[0][3] == ACL


def test_hybrid_respects_top_k_and_falls_back_to_dense_only():
    store = FakeStore(["A", "B", "C"], ["X"])
    hits = HybridRetriever(FakeEmbedder(SparseVec([], [])), store).retrieve("q", top_k=2)
    assert [hit.chunk_id for hit in hits] == ["A", "B"]
    assert store.sparse_calls == []
