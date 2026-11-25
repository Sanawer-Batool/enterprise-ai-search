import pytest

from enterprise_search.security.acl import is_allowed
from enterprise_search.security.acl_policy import load_policy

policy = load_policy()


def test_real_config_loads_and_is_valid():
    assert "admin-all" in policy.users
    assert set(policy.dataset_groups.values()) <= set(policy.groups)


def test_assignment_is_deterministic():
    assert policy.groups_for("sec:AAPL/10-K/x") == policy.groups_for("sec:AAPL/10-K/x")


def test_every_document_gets_its_department_group():
    assert policy.groups_for("sec:AAPL/10-K/x")[0] == "Finance"
    assert policy.groups_for("kubernetes:concepts/a.md")[0] == "Engineering"
    assert policy.groups_for("products:B00MCW7G9M")[0] == "Product"


def test_shared_slice_is_about_ten_percent():
    ids = [f"gitlab-handbook:page-{i}.md" for i in range(10_000)]
    shared = sum("Everyone" in policy.groups_for(i) for i in ids)
    assert 800 <= shared <= 1200


def test_shared_documents_have_exactly_two_groups():
    for i in range(500):
        groups = policy.groups_for(f"python:doc-{i}.rst")
        assert groups in (["Engineering"], ["Engineering", "Everyone"])


def test_unknown_dataset_fails_loudly():
    with pytest.raises(ValueError):
        policy.groups_for("mystery:file.txt")


def test_finance_user_cannot_see_engineering_only_document():
    ids = [f"kubernetes:doc-{i}.md" for i in range(200)]
    eng_only = [i for i in ids if policy.groups_for(i) == ["Engineering"]]
    assert eng_only  # the slice is only ~10%, so most are Engineering-only
    finance_user = policy.users["bob-finance"]
    assert not any(is_allowed(policy.groups_for(i), finance_user) for i in eng_only)


def test_admin_user_sees_every_dataset():
    admin = policy.users["admin-all"]
    for doc_id in [
        "sec:a",
        "kubernetes:a",
        "python:a",
        "compliance:a",
        "gitlab-handbook:a",
        "products:a",
    ]:
        assert is_allowed(policy.groups_for(doc_id), admin)


def test_config_with_undefined_group_is_rejected(tmp_path):
    bad = tmp_path / "acl.yaml"
    bad.write_text(
        "groups: {HR: x}\n"
        "dataset_groups: {sec: Finance}\n"
        "shared_slice: {group: HR, percent: 10}\n"
        "users: {u: [HR]}\n"
    )
    with pytest.raises(ValueError):
        load_policy(bad)
