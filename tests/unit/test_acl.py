from enterprise_search.security.acl import acl_filter, is_allowed


def test_user_in_matching_group_is_allowed():
    assert is_allowed(["HR"], ["HR", "Eng"])


def test_user_outside_group_is_denied():
    assert not is_allowed(["HR"], ["Eng"])


def test_chunk_without_groups_is_denied_by_default():
    assert not is_allowed([], ["HR"])


def test_filter_contains_only_user_groups():
    assert acl_filter(["Eng", "Eng"]) == {"field": "acl_groups", "match_any": ["Eng"]}
