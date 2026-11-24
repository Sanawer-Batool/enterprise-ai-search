from enterprise_search.retrieval.fusion import reciprocal_rank_fusion


def test_item_ranked_high_in_both_lists_wins():
    dense = ["a", "b", "c"]
    sparse = ["b", "a", "d"]
    fused = reciprocal_rank_fusion([dense, sparse])
    assert {fused[0][0], fused[1][0]} == {"a", "b"}
    assert fused[-1][0] in {"c", "d"}


def test_item_in_only_one_list_still_appears():
    fused = reciprocal_rank_fusion([["a"], ["b"]])
    assert {i for i, _ in fused} == {"a", "b"}
