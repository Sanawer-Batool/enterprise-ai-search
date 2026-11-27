"""Sanity run of the grounded answer path on a few real questions (costs about 1 cent)."""

from __future__ import annotations

from qdrant_client import QdrantClient

from enterprise_search.config import Settings, load_yaml_config
from enterprise_search.embeddings.bge_m3 import BgeM3Embedder
from enterprise_search.evaluation.golden_set import load_golden
from enterprise_search.generation.answer import answer_question
from enterprise_search.generation.llm import LLMClient
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.retrieval.hybrid import HybridRetriever
from enterprise_search.security.users import UserDirectory

OOC = [
    "What was Tesla's total revenue in fiscal year 2024?",
    "Who won the 2022 FIFA World Cup?",
    "What is the difference between Docker Swarm and Docker Compose?",
]


def show(label, question, user, retriever, llm, cfg):
    hits = retriever.retrieve(question, top_k=10, acl=user.acl)
    ans = answer_question(
        question,
        hits,
        llm,
        refuse_below=float(cfg["refuse_below_score"]),
        max_chunks=int(load_yaml_config()["retrieval"]["final_context_chunks"]),
        max_tokens=int(cfg["max_context_tokens"]),
    )
    print(f"\n[{label}] user={user.user_id}  Q: {question}")
    print(f"  refused={ans.refused} reason={ans.refusal_reason} top_dense={ans.top_dense_score}")
    print(f"  A: {ans.text}")
    print(f"  citations={ans.citations} invalid={ans.invalid_citations} uncited={ans.uncited}")
    for chunk in ans.context:
        mark = "*" if chunk.cid in ans.citations else " "
        print(f"   {mark}[{chunk.cid}] {chunk.doc_id}  {' > '.join(chunk.section_path)[:60]}")
    print(f"  cost=${ans.cost_usd:.5f} llm={ans.latency_s:.1f}s")


def main() -> None:
    settings = Settings()
    config = load_yaml_config()
    generation_config = config["generation"]
    store = QdrantStore(QdrantClient(url=settings.qdrant_url), settings.qdrant_collection)
    retriever = HybridRetriever(BgeM3Embedder(model_name=settings.embedding_model), store)
    llm = LLMClient.from_settings()
    users = UserDirectory.from_policy()
    admin = users.get("admin-all")

    try:
        golden = load_golden()
        picks = []
        for source in ("kubernetes", "sec", "gitlab-handbook", "compliance", "products"):
            picks.append(next(query for query in golden if query.source == source))
        for query in picks:
            show("answerable", query.question, admin, retriever, llm, generation_config)
        for question in OOC:
            show("out-of-corpus", question, admin, retriever, llm, generation_config)
        kubernetes = next(query for query in golden if query.source == "kubernetes")
        show(
            "wrong-department",
            kubernetes.question,
            users.get("alice-hr"),
            retriever,
            llm,
            generation_config,
        )

        print(f"\ntotal LLM spend so far: ${llm.spent_usd():.4f} of ${llm.max_budget_usd:.2f}")
    finally:
        retriever.close()


if __name__ == "__main__":
    main()
