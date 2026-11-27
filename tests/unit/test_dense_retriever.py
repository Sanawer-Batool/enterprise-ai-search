from enterprise_search.embeddings.base import Embedder, Embedding, SparseVec
from enterprise_search.indexing.qdrant_store import ScoredChunk
from enterprise_search.retrieval.dense import DenseRetriever


class FakeEmbedder(Embedder):
    dense_dim = 2

    def embed(self, texts):
        return [Embedding(dense=[1.0, 0.0], sparse=SparseVec([], [])) for _ in texts]


class FakeStore:
    def __init__(self):
        self.calls = []

    def search_dense(self, vector, limit, acl=None):
        self.calls.append((vector, limit, acl))
        return [
            ScoredChunk(
                "c1",
                0.9,
                {"doc_id": "d1", "text": "hello", "section_path": ["A"], "source": "kubernetes"},
            )
        ]


def test_dense_retriever_embeds_query_and_maps_hits():
    store = FakeStore()
    acl = {"field": "acl_groups", "match_any": ["hr"]}

    hits = DenseRetriever(FakeEmbedder(), store).retrieve("q", top_k=7, acl=acl)

    assert store.calls == [([1.0, 0.0], 7, acl)]
    assert hits[0].doc_id == "d1"
    assert hits[0].section_path == ["A"]
    assert hits[0].score == 0.9
