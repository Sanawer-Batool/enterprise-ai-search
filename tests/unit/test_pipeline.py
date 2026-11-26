from datetime import UTC, datetime

from enterprise_search.connectors.base import DocumentRef
from enterprise_search.ingestion.pipeline import embed_text, process_document

TUNE = {"target_tokens": 100, "overlap_tokens": 20, "keep_tables_whole": True}
NOW = datetime(2026, 1, 1, tzinfo=UTC)


def count(t: str) -> int:
    return len(t.split())


def _run(md: str):
    ref = DocumentRef("kubernetes:a.md", "kubernetes", "a.md", "v1", len(md))
    return process_document(
        ref,
        md.encode(),
        doc_type="docs",
        groups=["Engineering"],
        updated_at=NOW,
        count=count,
        tune=TUNE,
    )


def test_chunk_ids_are_deterministic_and_metadata_copied():
    md = "# Title\n\n" + "\n\n".join(f"para {i} " * 30 for i in range(6))
    t1, c1 = _run(md)
    t2, c2 = _run(md)
    assert t1 == t2 == "Title"
    assert [c.chunk_id for c in c1] == [c.chunk_id for c in c2]
    assert len({c.chunk_id for c in c1}) == len(c1)
    assert all(c.source == "kubernetes" and c.acl_groups == ["Engineering"] for c in c1)
    assert [c.chunk_index for c in c1] == list(range(len(c1)))


def test_front_matter_only_doc_gives_no_chunks():
    _, chunks = _run("---\ntitle: Empty\n---\n")
    assert chunks == []


def test_embed_text_adds_context_without_repeating_title():
    _, chunks = _run("# Title\n\nbody\n\n## Sub\n\nmore\n")
    assert embed_text(chunks[1]).startswith("Title > Sub\n\n")
    assert embed_text(chunks[1], with_context=False) == chunks[1].text
