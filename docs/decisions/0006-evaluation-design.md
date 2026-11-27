# 0006: Evaluation design

## Status
Accepted

## Context
No labelled data exists for our corpus. Public benchmarks do not fit: FinanceBench points at filings that are not in our index (different companies and years), and the BEIR download failed. We need a golden set that matches the indexed documents.

## Decisions
- Golden set built from our own chunks: stratified sample (per-source quotas, at most one chunk per document, SEC three per filing), an LLM writes a question, answer and exact evidence quote, then automatic checks, then human review.
- Automatic checks: the evidence quote must appear in the chunk (whitespace-insensitive), the question must not refer to "the passage", must not copy more than 50% of its 3-word runs from the chunk, and quotes over 300 characters are rejected.
- Products use a separate mode: shopper-style search queries with no evidence quote (brand named in half of them, chosen by hash of the chunk id). A product is about one chunk, so relevance means "this product", and the first approach (specification questions with a quote) failed review for about 30 of 32 candidates.
- Gold label is a document id. Metrics: document-level Recall@1/5/10, MRR, nDCG@10, plus Evidence@5/10 (a top-k chunk from the gold document contains the gold quote), because one SEC filing has about 330 chunks.
- Every saved run records the golden-set hash and git SHA.
- Generation metrics (faithfulness, answer relevance) are deferred to the generation phase, when the answer function exists.

## Result
156 candidates generated, 38 rejected automatically, 118 reviewed by hand, 71 accepted (60%). Most human rejections (38) were `answer_not_in_chunk`: the question needed more than the one quoted sentence. Final set: sec 17, products 16, gitlab-handbook 11, kubernetes 10, python 9, compliance 8.

The dense baseline on the frozen set is Recall@1 0.845, Recall@5 0.986, Recall@10 1.000, MRR 0.908, nDCG@10 0.932, Evidence@5 0.704, and Evidence@10 0.718.

## Consequences and limits
- Questions are LLM-written from indexed chunks, so they stay close to the chunk's meaning. This makes the set easier than real user queries. The dense baseline reaches Recall@10 of 1.0, so later changes can only be judged on Recall@1, MRR and Evidence@k.
- Product queries have no evidence quote by design, so their Evidence@k scores are zero and should not be interpreted as retrieval failures; document-level retrieval metrics apply to products.
- With 71 queries, one query is about 1.4 percentage points. Differences of 1-2 queries are noise; compare per-query changes, not only averages.
- Sources with under 10 queries are noisy and results describe this sample, not the full corpus.
- The evaluation is not yet run in CI because it needs the full stack (Qdrant, embedding model). Unit tests run in CI; running the eval there is an upgrade.
- Postgres storage of evaluation results is deferred; the JSON run files hold the same information.
