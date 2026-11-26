from unittest.mock import MagicMock

from enterprise_search.config import Settings, load_yaml_config
from enterprise_search.connectors.base import DocumentRef
from enterprise_search.ingestion.registry import Registry


def test_postgres_dsn_uses_settings():
    settings = Settings(
        postgres_user="searcher",
        postgres_password="secret",
        postgres_host="db.example",
        postgres_port=5433,
        postgres_db="enterprise",
    )
    assert settings.postgres_dsn == ("postgresql://searcher:secret@db.example:5433/enterprise")


def test_load_yaml_config_returns_empty_for_missing_file(tmp_path):
    assert load_yaml_config(str(tmp_path / "missing.yaml")) == {}


def test_load_yaml_config_reads_yaml(tmp_path):
    path = tmp_path / "settings.yaml"
    path.write_text("chunking:\n  target_tokens: 400\n")
    assert load_yaml_config(str(path)) == {"chunking": {"target_tokens": 400}}


def test_known_versions_returns_active_dataset_versions():
    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [("kubernetes:a.md", "v1")]

    assert Registry(conn).known_versions("kubernetes") == {"kubernetes:a.md": "v1"}
    cursor.execute.assert_called_once_with(
        "SELECT doc_id, current_version FROM documents " "WHERE source = %s AND status = 'active'",
        ("kubernetes",),
    )


def test_commit_version_updates_document_version_and_acl():
    conn = MagicMock()
    cursor = conn.cursor.return_value.__enter__.return_value
    ref = DocumentRef("kubernetes:a.md", "kubernetes", "a.md", "v1", 4)

    Registry(conn).commit_version(
        ref,
        uri="s3://raw-documents/kubernetes/a.md",
        title="a.md",
        doc_type="docs",
        groups=["Engineering"],
        chunk_count=0,
    )

    assert cursor.execute.call_count == 4
    cursor.executemany.assert_called_once_with(
        "INSERT INTO document_acl (doc_id, group_id) VALUES (%s, %s)",
        [("kubernetes:a.md", "Engineering")],
    )
    conn.commit.assert_called_once_with()
