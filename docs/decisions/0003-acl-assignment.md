# ADR 0003: Deterministic ACL assignment by dataset
Status: accepted
Context: No real company data exists, so access groups are simulated. The v1 plan proposed random
assignment. Random assignment makes ACL tests flaky and can hide a document from the user whose
question it answers, which makes retrieval scores look worse for the wrong reason.
Decision:
- Each dataset maps to one department group (configs/acl.yaml): gitlab-handbook -> HR,
  kubernetes and python -> Engineering, sec -> Finance, compliance -> Compliance,
  products -> Product.
- A fixed ~10% slice of every dataset, chosen by hashing doc_id, is also visible to `Everyone`.
  This gives documents with two groups and exercises "match any group" filtering.
- An empty group list means visible to nobody (deny by default, security/acl.py).
- An unmapped dataset raises an error during ingestion instead of silently guessing.
- Evaluation runs as the simulated user `admin-all`, so retrieval metrics measure search
  quality only. Access control is verified separately by dedicated tests.
Consequences: reproducible ACLs on any machine; assignment is computed from doc_id, so it needs
no stored randomness; changing the policy requires re-indexing payloads. Documented limitation:
the mapping is artificial and one group per dataset is simpler than a real organisation.
