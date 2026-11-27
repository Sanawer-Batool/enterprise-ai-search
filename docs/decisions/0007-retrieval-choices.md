# 0007: Retrieval choices

## Status
Accepted, 2026-11-27

## Context
Dense retrieval already finds the gold document in the top 10 for all 71 golden
queries (Recall@10 = 1.000), so Phase 4 is judged on Recall@1, MRR and Evidence@5/10.
Rule: keep a step only if it improves these by about 3 queries net without hurting
other sources, and state its latency next to its gain.

## Results
71 queries, document level, same golden set and index sample:

| Retriever | R@1 | R@5 | MRR | nDCG@10 | Evid@5 | Evid@10 | ms/query |
|---|---:|---:|---:|---:|---:|---:|---:|
| dense | 0.845 | 0.986 | 0.908 | 0.932 | 0.909 | 0.927 | 603 |
| sparse | 0.873 | 0.972 | 0.919 | 0.939 | 0.873 | 0.945 | 614 |
| hybrid (RRF k=60, 50 per leg) | 0.901 | 0.986 | 0.942 | 0.956 | 0.891 | 0.964 | 608 |
| hybrid + rerank (int8, depth 10) | 0.859 | 1.000 | 0.925 | 0.944 | 0.927 | 0.964 | 6451 |

Recall@1 by source (dense / sparse / hybrid / hybrid+rerank):

| Source | n | dense | sparse | hybrid | +rerank |
|---|---:|---:|---:|---:|---:|
| compliance | 8 | 1.000 | 1.000 | 1.000 | 1.000 |
| gitlab-handbook | 11 | 0.909 | 1.000 | 0.909 | 0.818 |
| kubernetes | 10 | 0.600 | 0.800 | 0.800 | 0.700 |
| products | 16 | 0.875 | 0.938 | 0.938 | 1.000 |
| python | 9 | 1.000 | 1.000 | 1.000 | 1.000 |
| sec | 17 | 0.765 | 0.647 | 0.824 | 0.706 |

## Decision
1. Default retriever: **hybrid** (dense + sparse from one query embedding, both legs
   filtered by the user's ACL, fused with RRF k=60). Dense to hybrid: Recall@1 better
   on 4 queries and worse on 0; MRR better on 6, worse on 1; no source worse at
   Recall@1. Latency unchanged because query embedding dominates.
2. **Reranker is optional and off by default.** bge-reranker-v2-m3, int8 dynamic
   quantization, max_length 512, 10 candidates. Hybrid to hybrid+rerank: Recall@1
   better on 4, worse on 7; Evidence@5 better on 2, worse on 0; Evidence@10 unchanged;
   latency about 6.5 s per query (10x).

## Deviations from the plan
- Reranker depth is 10, not 50. Measured on this 8-core CPU: about 1.7 s per chunk in
  fp32 (95 s per query at depth 50). int8 gave 3x speed-up with the same top-1 on 6/6
  benchmark queries; max_length 256 changed the top-1 on 1/6, so 512 was kept.
  Torch with 4 threads was faster than 6 or 8.
- Recall@10 is saturated at 1.000, so rerank depth 10 does not reduce what it can fix.

## Diagnosis of the 7 Recall@1 regressions (scripts/explain_flips.py)
- 3 SEC queries and 1 GitLab query: the reranker's top chunk comes from a near-duplicate
  document (other fiscal year, or a templated sibling page) with the same text. Recall@1
  counts this as a miss, so the metric undercounts when near-duplicate documents exist.
- 3 others (minikube metrics-server, corporate security support, kubectl describe pod):
  gold document was within 0.003-0.007 of the winner, except pod state (0.930 vs 0.991).
  The metrics-server winner looks like a real error. Top reranker scores are crowded
  (0.92-0.99), so small gaps are noise.
- The official verdict is not changed by this diagnosis: even if all duplicate flips are
  forgiven, the reranker's gain is net +2 queries on Evidence@5 at 10x latency.

## Known limits
- 71 queries: one query is about 1.4 points; compliance and python have fewer than 10.
- The golden set is easy by construction and the index is a 10% sample (20% products).
- SEC queries that name no fiscal period cannot be separated by any retriever.
- Evidence is averaged over the 55 queries with a quote; products have none.

## Consequences and revisit
- Revisit the reranker with a GPU, a smaller or fine-tuned reranker, or near-duplicate
  collapsing. Revisit SEC with period-aware filtering or metadata boosts.
- RRF scores are not on a 0-1 scale, so the refusal threshold (Phase 5) cannot use
  them; it needs its own signal.
