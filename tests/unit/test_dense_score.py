from enterprise_search.embeddings.base import Embedding, SparseVec
from enterprise_search.indexing.qdrant_store import ScoredChunk
from enterprise_search.retrieval.base import hit_from_payload
from enterprise_search.retrieval.hybrid import HybridRetriever


def _payload(doc_id: str) -> dict:
    return {"doc_id": doc_id, "text": "t", "section_path": [], "source": "s"}


class FakeEmbedder:
    def embed(self, texts):
        return [Embedding(dense=[0.1], sparse=SparseVec(indices=[1], values=[1.0]))]


class FakeStore:
    def search_dense(self, vector, limit, acl):
        return [
            ScoredChunk("a", 0.8, _payload("x:a")),
            ScoredChunk("c", 0.5, _payload("x:c")),
        ]

    def search_sparse(self, indices, values, limit, acl):
        return [
            ScoredChunk("b", 9.0, _payload("x:b")),
            ScoredChunk("a", 7.0, _payload("x:a")),
        ]

    def close(self):
        pass


def test_hit_dense_score_defaults_to_none():
    assert hit_from_payload("a", 0.5, _payload("x:a")).dense_score is None


def test_hybrid_keeps_dense_cosine_next_to_rrf_score():
    hits = {hit.chunk_id: hit for hit in HybridRetriever(FakeEmbedder(), FakeStore()).retrieve("q")}
    assert hits["a"].dense_score == 0.8
    assert hits["c"].dense_score == 0.5
    assert hits["b"].dense_score is None
    assert all(hit.score < 0.05 for hit in hits.values())
