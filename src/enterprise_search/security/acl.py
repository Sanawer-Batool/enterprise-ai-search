"""Access control helpers. The ACL rule lives in ONE place so it can be tested."""


def is_allowed(doc_groups: list[str], user_groups: list[str]) -> bool:
    """A user may see a chunk if they share at least one group with it.
    Chunks with no groups are visible to nobody (deny by default)."""
    return bool(set(doc_groups) & set(user_groups))


def acl_filter(user_groups: list[str]) -> dict:
    """Backend-neutral description of the retrieval filter (translated to a Qdrant filter in
    indexing/qdrant_store.py): payload field `acl_groups` must contain any of `user_groups`."""
    return {"field": "acl_groups", "match_any": sorted(set(user_groups))}
