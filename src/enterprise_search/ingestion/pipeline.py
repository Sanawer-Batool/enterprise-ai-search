from __future__ import annotations

from datetime import datetime

from enterprise_search.connectors.base import DocumentRef
from enterprise_search.ids import make_chunk_id
from enterprise_search.ingestion.chunking import RawChunk, chunk_parsed
from enterprise_search.ingestion.parsing import parse_document
from enterprise_search.ingestion.tokens import TokenCounter
from enterprise_search.schemas import Chunk


def build_chunks(
    ref: DocumentRef,
    *,
    title: str | None,
    doc_type: str,
    groups: list[str],
    updated_at: datetime,
    raw_chunks: list[RawChunk],
) -> list[Chunk]:
    return [
        Chunk(
            chunk_id=make_chunk_id(ref.doc_id, ref.version, i),
            doc_id=ref.doc_id,
            chunk_index=i,
            text=c.text,
            token_count=c.token_count,
            section_path=c.section_path,
            is_table=c.is_table,
            source=ref.dataset,
            title=title,
            doc_type=doc_type,
            version=ref.version,
            updated_at=updated_at,
            acl_groups=groups,
        )
        for i, c in enumerate(raw_chunks)
    ]


def process_document(
    ref: DocumentRef,
    data: bytes,
    *,
    doc_type: str,
    groups: list[str],
    updated_at: datetime,
    count: TokenCounter,
    tune: dict,
) -> tuple[str, list[Chunk]]:
    """Parse and chunk one document. Returns (title, chunks); chunks may be empty."""
    parsed = parse_document(ref.key, data, ref.fmt)
    raw = chunk_parsed(
        parsed,
        count,
        tune["target_tokens"],
        tune["overlap_tokens"],
        tune["keep_tables_whole"],
        table_max_tokens=tune.get("table_max_tokens", 1000),
    )
    chunks = build_chunks(
        ref,
        title=parsed.title,
        doc_type=doc_type,
        groups=groups,
        updated_at=updated_at,
        raw_chunks=raw,
    )
    return parsed.title, chunks


def embed_text(chunk: Chunk, with_context: bool = True) -> str:
    """Text sent to the embedder. `chunk.text` stays clean for display and citations."""
    if not with_context:
        return chunk.text
    path = chunk.section_path
    head = [chunk.title] if chunk.title and (not path or path[0] != chunk.title) else []
    header = " > ".join(head + path)
    return f"{header}\n\n{chunk.text}" if header else chunk.text
