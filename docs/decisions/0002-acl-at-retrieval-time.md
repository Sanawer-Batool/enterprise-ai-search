# ADR 0002: Access control enforced at retrieval time
Status: accepted
Decision: ACL groups are stored as payload on every chunk; search filters by the user's groups.
Consequences: restricted text never reaches the LLM. Covered by tests/unit/test_acl.py.
