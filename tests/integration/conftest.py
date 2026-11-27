import pytest
from qdrant_client import QdrantClient

from enterprise_search.config import Settings
from enterprise_search.embeddings.bge_m3 import BgeM3Embedder
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.retrieval.hybrid import HybridRetriever
from enterprise_search.retrieval.reranker import BgeReranker, RerankedRetriever
from enterprise_search.security.acl_policy import load_policy
from enterprise_search.security.users import UserDirectory


@pytest.fixture(scope="session")
def policy():
    return load_policy()


@pytest.fixture(scope="session")
def directory(policy):
    return UserDirectory.from_policy(policy)


@pytest.fixture(scope="session")
def hybrid():
    settings = Settings()
    client = QdrantClient(url=settings.qdrant_url)
    store = QdrantStore(client, settings.qdrant_collection)
    retriever = HybridRetriever(BgeM3Embedder(), store)
    yield retriever
    retriever.close()


@pytest.fixture(scope="session")
def reranked(hybrid):
    # int8 and depth 10 are the settings chosen in ADR 0007. The model loads lazily.
    return RerankedRetriever(hybrid, BgeReranker(quantize=True), candidates=10)
