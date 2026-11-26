from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from enterprise_search.ids import content_version, make_chunk_id, make_doc_id
from enterprise_search.schemas import Chunk, Document


def test_doc_id_is_normalised_and_stable():
    assert make_doc_id("gitlab-handbook", "about/_index.md") == "gitlab-handbook:about/_index.md"
    assert make_doc_id("python", "\\library\\asyncio.rst") == "python:library/asyncio.rst"


def test_doc_id_rejects_empty_parts():
    with pytest.raises(ValueError):
        make_doc_id("", "a.md")
    with pytest.raises(ValueError):
        make_doc_id("python", "")


def test_version_changes_only_when_content_changes():
    assert content_version(b"hello") == content_version(b"hello")
    assert content_version(b"hello") != content_version(b"hello!")


def test_chunk_id_is_deterministic():
    a = make_chunk_id("d:1", "v1", 0)
    assert a == make_chunk_id("d:1", "v1", 0)


def test_chunk_id_differs_by_doc_version_and_index():
    base = make_chunk_id("d:1", "v1", 0)
    assert base != make_chunk_id("d:2", "v1", 0)
    assert base != make_chunk_id("d:1", "v2", 0)
    assert base != make_chunk_id("d:1", "v1", 1)


def test_negative_chunk_index_rejected():
    with pytest.raises(ValueError):
        make_chunk_id("d:1", "v1", -1)


def _chunk_kwargs(**overrides):
    base = {
        "chunk_id": make_chunk_id("d:1", "v1", 0),
        "doc_id": "d:1",
        "chunk_index": 0,
        "text": "some text",
        "token_count": 2,
        "source": "local_folder",
        "version": "v1",
        "updated_at": datetime(2026, 1, 1, tzinfo=UTC),
    }
    base.update(overrides)
    return base


def test_chunk_defaults_to_no_access():
    assert Chunk(**_chunk_kwargs()).acl_groups == []


def test_chunk_rejects_negative_index():
    with pytest.raises(ValidationError):
        Chunk(**_chunk_kwargs(chunk_index=-1))


def test_document_status_is_restricted():
    kwargs = {
        "doc_id": "d:1",
        "source": "s",
        "uri": "u",
        "version": "v1",
        "updated_at": datetime(2026, 1, 1, tzinfo=UTC),
    }
    assert Document(**kwargs).status == "active"
    with pytest.raises(ValidationError):
        Document(**kwargs, status="archived")
