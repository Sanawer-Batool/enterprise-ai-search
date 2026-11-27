import pytest

from enterprise_search.security.users import UnknownUserError, UserDirectory


def test_groups_are_sorted_and_deduplicated():
    directory = UserDirectory({"u": ["HR", "Everyone", "HR"]})
    assert directory.get("u").groups == ("Everyone", "HR")


def test_unknown_user_raises():
    with pytest.raises(UnknownUserError):
        UserDirectory({"u": ["HR"]}).get("nobody")


def test_user_without_groups_is_rejected():
    with pytest.raises(ValueError):
        UserDirectory({"u": []})


def test_acl_property_matches_filter_shape():
    user = UserDirectory({"u": ["HR", "Everyone"]}).get("u")
    assert user.acl == {"field": "acl_groups", "match_any": ["Everyone", "HR"]}


def test_real_policy_users_load():
    directory = UserDirectory.from_policy()
    assert {user.user_id for user in directory.all()} >= {
        "alice-hr",
        "carol-eng",
        "admin-all",
    }
    assert len(directory.get("admin-all").groups) == 6
