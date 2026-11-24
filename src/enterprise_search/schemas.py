"""Core data contracts shared by every stage. Agree on these in week 1."""
from datetime import datetime

from pydantic import BaseModel, Field


class Document(BaseModel):
    doc_id: str
    source: str                      # e.g. "local_folder", "postgres_products"
    uri: str                         # where the raw file lives (MinIO key, URL, ...)
    title: str | None = None
    doc_type: str | None = None      # policy, product, wiki, email, ...
    version: str                     # content hash or source version
    updated_at: datetime
    acl_groups: list[str] = Field(default_factory=list)   # who may see it


class Chunk(BaseModel):
    chunk_id: str
    doc_id: str
    text: str
    section_path: list[str] = Field(default_factory=list)  # headings above this chunk
    page: int | None = None
    is_table: bool = False
    source: str
    version: str
    acl_groups: list[str] = Field(default_factory=list)    # copied from Document


class User(BaseModel):
    user_id: str
    groups: list[str] = Field(default_factory=list)


class RetrievedChunk(BaseModel):
    chunk: Chunk
    score: float
