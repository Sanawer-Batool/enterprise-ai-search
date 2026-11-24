# ADR 0001: Hybrid retrieval (dense + sparse) with RRF and reranking
Status: accepted
Context: dense-only search misses exact terms; keyword-only misses paraphrases.
Decision: run both, fuse with Reciprocal Rank Fusion, rerank top candidates with a cross-encoder.
Consequences: more components, justified by evaluation metrics (see scorecard).
