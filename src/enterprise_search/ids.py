"""Identity rules for documents, versions and chunks. One place, fully unit-tested.

Why this matters: idempotent ingestion (week 2) only works if the SAME input always produces
the SAME ids. Nothing here may depend on time, randomness or insertion order.

doc_id   = "<dataset>:<stable key>"        identifies a document across edits
version  = hash of the raw bytes            changes if and only if the content changes
chunk_id = uuid5(doc_id | version | index)  deterministic; also a valid Qdrant point id

Stable keys per source (the part after the colon):
    gitlab-handbook   relative path          gitlab-handbook:about/_index.md
    kubernetes        relative path          kubernetes:concepts/overview/_index.md
    python            relative path          python:library/asyncio.rst
    compliance        relative path          compliance:gdpr/GDPR.pdf
    sec_filings       ticker/form/accession  sec:AAPL/10-K/0000320193-25-000079
    products          product id from source products:<product id>
"""

from __future__ import annotations

import hashlib
import uuid

# Fixed namespace so chunk ids are stable across machines and runs. Never change this value.
_CHUNK_NAMESPACE = uuid.UUID("6f1d3c52-8a4e-4b7b-9d0a-2c5e7a1b9f30")


def make_doc_id(dataset: str, key: str) -> str:
    """Build a doc_id. `key` must be stable when content is edited (a path or a source id)."""
    key = key.replace("\\", "/").strip("/")
    if not dataset or not key:
        raise ValueError("dataset and key must both be non-empty")
    return f"{dataset}:{key}"


def content_version(raw: bytes) -> str:
    """Version of a document = first 16 hex chars of the SHA-256 of its raw bytes."""
    return hashlib.sha256(raw).hexdigest()[:16]


def in_sample(doc_id: str, pct: int) -> bool:
    """Return whether doc_id belongs to a deterministic, salted percentage sample."""
    if not 0 <= pct <= 100:
        raise ValueError("pct must be between 0 and 100")
    digest = hashlib.sha256(f"sample:{doc_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % 100 < pct


def make_chunk_id(doc_id: str, version: str, chunk_index: int) -> str:
    """Deterministic chunk id. Same doc + same version + same position -> same id."""
    if chunk_index < 0:
        raise ValueError("chunk_index must be >= 0")
    return str(uuid.uuid5(_CHUNK_NAMESPACE, f"{doc_id}|{version}|{chunk_index}"))
