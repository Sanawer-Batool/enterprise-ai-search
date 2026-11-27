from enterprise_search.retrieval.base import Hit, Retriever
from enterprise_search.retrieval.reranker import BgeReranker, RerankedRetriever, Reranker


def _hit(cid, text="t"):
    return Hit(cid, f"d-{cid}", 0.1, text, [], "s")


class FakeBase(Retriever):
    name = "base"

    def __init__(self, hits):
        self.hits, self.calls = hits, []

    def retrieve(self, query, top_k=50, acl=None):
        self.calls.append((query, top_k, acl))
        return self.hits[:top_k]


class LongestWins(Reranker):
    name = "fake"

    def rerank(self, query, hits, top_k):
        return sorted(hits, key=lambda hit: len(hit.text), reverse=True)[:top_k]


ACL = {"field": "acl_groups", "match_any": ["hr"]}


def test_wrapper_asks_base_for_candidates_with_acl_then_reorders():
    base = FakeBase([_hit("a", "x"), _hit("b", "xxx"), _hit("c", "xx"), _hit("d", "xxxx")])
    retriever = RerankedRetriever(base, LongestWins(), candidates=3)
    hits = retriever.retrieve("q", top_k=2, acl=ACL)
    assert base.calls == [("q", 3, ACL)]
    assert [hit.chunk_id for hit in hits] == ["b", "c"]
    assert retriever.name == "base+rerank"


def test_bge_reranker_sorts_by_score_and_replaces_score():
    class Stub(BgeReranker):
        def score(self, query, texts):
            return [0.1, 0.9, 0.5]

    output = Stub().rerank("q", [_hit("a"), _hit("b"), _hit("c")], 2)
    assert [hit.chunk_id for hit in output] == ["b", "c"]
    assert output[0].score == 0.9


def test_bge_reranker_empty_input_does_not_load_model():
    reranker = BgeReranker()
    assert reranker.rerank("q", [], 5) == []
    assert reranker._model is None
