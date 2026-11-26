from pathlib import Path

from enterprise_search.connectors.base import plan_sync
from enterprise_search.connectors.local_folder import LocalFolderConnector
from enterprise_search.ids import in_sample
from enterprise_search.security.acl_policy import load_policy


class StubAcl:
    def groups_for(self, doc_id):
        return ["Engineering"]


def make(tmp_path: Path, **kw) -> LocalFolderConnector:
    return LocalFolderConnector("kubernetes", tmp_path, StubAcl(), include_ext=[".md"], **kw)


def test_scan_filters_extensions_and_hidden_dirs(tmp_path):
    (tmp_path / "a.md").write_text("A")
    (tmp_path / "logo.png").write_bytes(b"x")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "b.md").write_text("B")
    ids = [ref.doc_id for ref in make(tmp_path).scan()]
    assert ids == ["kubernetes:a.md"]


def test_scan_skips_empty_files(tmp_path):
    (tmp_path / "empty.md").write_bytes(b"")
    (tmp_path / "ok.md").write_text("x")
    connector = make(tmp_path)
    assert [ref.doc_id for ref in connector.scan()] == ["kubernetes:ok.md"]
    assert connector.skipped_empty == ["empty.md"]


def test_new_updated_unchanged_deleted(tmp_path):
    (tmp_path / "keep.md").write_text("keep")
    (tmp_path / "edit.md").write_text("v1")
    connector = make(tmp_path)
    known = {ref.doc_id: ref.version for ref in connector.scan()}
    known["kubernetes:gone.md"] = "oldversion"

    (tmp_path / "edit.md").write_text("v2")
    (tmp_path / "new.md").write_text("new")

    plan = connector.plan(known)
    assert [ref.doc_id for ref in plan.new] == ["kubernetes:new.md"]
    assert [ref.doc_id for ref in plan.updated] == ["kubernetes:edit.md"]
    assert plan.unchanged == 1
    assert plan.deleted == ["kubernetes:gone.md"]


def test_partial_scan_never_deletes(tmp_path):
    for name in "abc":
        (tmp_path / f"{name}.md").write_text(name)
    connector = make(tmp_path, max_files=1)
    plan = connector.plan({"kubernetes:zzz.md": "v"})
    assert plan.deleted == []


def test_scan_is_deterministic(tmp_path):
    for name in "cab":
        (tmp_path / f"{name}.md").write_text(name)
    connector = make(tmp_path)
    assert connector.scan() == connector.scan()


def test_fetch_and_permissions(tmp_path):
    (tmp_path / "a.md").write_text("hello")
    connector = make(tmp_path)
    connector.scan()
    assert connector.fetch("kubernetes:a.md") == b"hello"
    assert connector.get_permissions("kubernetes:a.md") == ["Engineering"]


def test_plan_sync_can_disable_deletes(tmp_path):
    plan = plan_sync([], {"kubernetes:gone.md": "version"}, allow_deletes=False)
    assert plan.deleted == []


def test_max_files_zero_scans_nothing_and_is_partial(tmp_path):
    (tmp_path / "a.md").write_text("A")
    connector = make(tmp_path, max_files=0)
    assert connector.scan() == []
    assert connector.is_partial


def test_local_connector_supports_parent_keys_and_format_hints(tmp_path):
    filing = tmp_path / "AAPL" / "10-K" / "0000320193-25-000079"
    filing.mkdir(parents=True)
    (filing / "full-submission.txt").write_text("submission")
    connector = LocalFolderConnector(
        "sec",
        tmp_path,
        StubAcl(),
        include_ext=[".txt"],
        key_fn=lambda rel: rel.parent.as_posix(),
        fmt=".sec",
    )

    [ref] = connector.scan()

    assert ref.doc_id == "sec:AAPL/10-K/0000320193-25-000079"
    assert ref.key == "AAPL/10-K/0000320193-25-000079"
    assert ref.fmt == ".sec"


def test_sample_is_deterministic_and_nested():
    ids = [f"kubernetes:doc{i}.md" for i in range(3000)]
    s10 = {doc_id for doc_id in ids if in_sample(doc_id, 10)}
    s20 = {doc_id for doc_id in ids if in_sample(doc_id, 20)}
    assert s10 <= s20
    assert 0.17 < len(s20) / len(ids) < 0.23
    assert s10 == {doc_id for doc_id in ids if in_sample(doc_id, 10)}


def test_sample_is_independent_of_acl_slice():
    policy = load_policy()
    ids = (f"kubernetes:doc{i}.md" for i in range(3000))
    sampled = [doc_id for doc_id in ids if in_sample(doc_id, 20)]
    shared = sum("Everyone" in policy.groups_for(doc_id) for doc_id in sampled)
    assert 0.05 < shared / len(sampled) < 0.15


def test_sample_pct_is_partial_and_never_deletes(tmp_path):
    for i in range(200):
        (tmp_path / f"f{i}.md").write_text(str(i))
    connector = make(tmp_path, sample_pct=20)
    assert 0 < len(connector.scan()) < 100
    assert connector.is_partial
    assert connector.plan({"kubernetes:zzz.md": "v"}).deleted == []
