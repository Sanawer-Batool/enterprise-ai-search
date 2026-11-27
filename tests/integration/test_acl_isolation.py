"""Access control is enforced at retrieval time, through the real retrievers and real Qdrant."""

import pytest

from enterprise_search.security.acl import is_allowed

pytestmark = pytest.mark.integration

TOPICS = {
    "gitlab-handbook": "parental leave policy for team members",
    "kubernetes": "how to create a deployment with kubectl",
    "python": "how to use the asyncio library",
    "sec": "Microsoft annual report revenue by segment",
    "compliance": "right to erasure of personal data",
    "products": "micro USB charging cable",
}
TOP_K = 10


def _dataset(doc_id: str) -> str:
    return doc_id.split(":", 1)[0]


def _restricted_target(retriever, policy, admin, dataset, query):
    """Top admin hit of `dataset` that is NOT shared with Everyone (a clean 'must not leak' doc)."""
    hits = retriever.retrieve(query, top_k=TOP_K, acl=admin.acl)
    for hit in hits:
        if _dataset(hit.doc_id) == dataset and policy.shared_group not in policy.groups_for(
            hit.doc_id
        ):
            return hit
    return None


def _assert_all_allowed(hits, policy, user):
    for hit in hits:
        allowed = policy.groups_for(hit.doc_id)
        assert is_allowed(
            allowed, list(user.groups)
        ), f"LEAK: {user.user_id} {user.groups} got {hit.doc_id} which allows only {allowed}"


def test_every_hit_is_allowed_for_every_user_hybrid(hybrid, policy, directory):
    for user in directory.all():
        for query in TOPICS.values():
            _assert_all_allowed(hybrid.retrieve(query, top_k=TOP_K, acl=user.acl), policy, user)


@pytest.mark.parametrize("dataset", list(TOPICS))
def test_restricted_doc_never_reaches_other_departments_hybrid(hybrid, policy, directory, dataset):
    admin = directory.get("admin-all")
    query = TOPICS[dataset]
    target = _restricted_target(hybrid, policy, admin, dataset, query)
    assert target is not None, f"admin found no restricted {dataset} doc for {query!r}"

    exact_query = target.text[:200]
    target_groups = set(policy.groups_for(target.doc_id))

    for user in directory.all():
        for current_query in (query, exact_query):
            ids = {hit.doc_id for hit in hybrid.retrieve(current_query, top_k=TOP_K, acl=user.acl)}
            if target_groups & set(user.groups):
                continue
            assert target.doc_id not in ids, f"LEAK: {user.user_id} got {target.doc_id}"

    owner = next(
        user for user in directory.all() if target_groups & set(user.groups) and user != admin
    )
    owner_ids = {hit.doc_id for hit in hybrid.retrieve(query, top_k=TOP_K, acl=owner.acl)}
    assert target.doc_id in owner_ids


def test_acl_also_holds_through_the_reranker(reranked, policy, directory):
    admin = directory.get("admin-all")
    dataset = "gitlab-handbook"
    query = TOPICS[dataset]
    target = _restricted_target(reranked, policy, admin, dataset, query)
    assert target is not None

    for user_id in ("carol-eng", "bob-finance"):
        user = directory.get(user_id)
        hits = reranked.retrieve(query, top_k=TOP_K, acl=user.acl)
        _assert_all_allowed(hits, policy, user)
        assert target.doc_id not in {hit.doc_id for hit in hits}

    for query in (TOPICS["kubernetes"], TOPICS["sec"]):
        user = directory.get("alice-hr")
        _assert_all_allowed(reranked.retrieve(query, top_k=TOP_K, acl=user.acl), policy, user)
