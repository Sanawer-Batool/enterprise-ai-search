"""Core data contracts shared by every stage. Agreed in week 1; change only via an ADR.

Document  = one source file/record, as reported by a connector (and stored in Postgres).
Chunk     = one retrievable piece of a document (and stored in Qdrant as vectors + payload).
Chunk copies the metadata it needs for filtering and citations, so a search hit can be shown
and access-checked without a second database lookup.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class Document(BaseModel):
    doc_id: str  # see ids.make_doc_id
    source: str  # dataset name used for filtering, e.g. "kubernetes", "gitlab-handbook"
    uri: str  # where the raw file lives (MinIO key, URL, ...)
    title: str | None = None
    doc_type: str | None = None  # policy, product, docs, filing, handbook, ...
    version: str  # see ids.content_version
    updated_at: datetime  # when the SOURCE last changed it
    status: Literal["active", "deleted"] = "active"
    acl_groups: list[str] = Field(default_factory=list)  # who may see it; empty = nobody


class Chunk(BaseModel):
    chunk_id: str  # see ids.make_chunk_id (deterministic)
    doc_id: str
    chunk_index: int = Field(ge=0)  # position within the document version
    text: str
    token_count: int = Field(ge=0)
    section_path: list[str] = Field(default_factory=list)  # headings above this chunk
    page: int | None = None
    is_table: bool = False
    # Denormalised from Document so retrieval and citations need no extra lookup:
    source: str
    title: str | None = None
    doc_type: str | None = None
    version: str
    updated_at: datetime
    acl_groups: list[str] = Field(default_factory=list)  # copied from Document


class User(BaseModel):
    user_id: str
    groups: list[str] = Field(default_factory=list)


class RetrievedChunk(BaseModel):
    chunk: Chunk
    score: float
