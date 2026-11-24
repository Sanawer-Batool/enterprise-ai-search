from enterprise_search.evaluation.metrics import mrr, ndcg_at_k, recall_at_k


def test_recall_at_k():
    assert recall_at_k(["a", "b", "c"], {"a", "c"}, 2) == 0.5


def test_mrr():
    assert mrr(["x", "a"], {"a"}) == 0.5


def test_ndcg_perfect_ranking_is_one():
    assert ndcg_at_k(["a", "b"], {"a", "b"}, 2) == 1.0
