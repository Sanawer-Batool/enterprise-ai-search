from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path, PurePath
from typing import Protocol

from enterprise_search.connectors.base import Connector, DocumentRef
from enterprise_search.ids import content_version, in_sample, make_doc_id


class GroupsProvider(Protocol):
    def groups_for(self, doc_id: str) -> Iterable[str]: ...


class LocalFolderConnector(Connector):
    def __init__(
        self,
        dataset: str,
        root: Path,
        acl_policy: GroupsProvider,
        include_ext: Iterable[str],
        exclude_dirs: Iterable[str] = (),
        max_files: int | None = None,
        sample_pct: int | None = None,
        key_fn: Callable[[PurePath], str] | None = None,
        fmt: str | None = None,
    ) -> None:
        if sample_pct is not None and not 0 <= sample_pct <= 100:
            raise ValueError("sample_pct must be between 0 and 100")
        self.dataset = dataset
        self.root = Path(root)
        self._acl = acl_policy
        self._include = {e.lower() for e in include_ext}
        self._exclude_dirs = set(exclude_dirs)
        self._max_files = max_files
        self._sample_pct = sample_pct
        self._key_fn = key_fn
        self._fmt = fmt
        self._paths: dict[str, Path] = {}
        self.skipped_empty: list[str] = []

    def _key(self, path: Path) -> str:
        rel = path.relative_to(self.root)
        return self._key_fn(rel) if self._key_fn else rel.as_posix()

    @property
    def is_partial(self) -> bool:
        return self._max_files is not None or self._sample_pct is not None

    def _iter_files(self) -> list[Path]:
        files = []
        for path in self.root.rglob("*"):
            if not path.is_file():
                continue
            rel_parts = path.relative_to(self.root).parts
            if any(part.startswith(".") or part in self._exclude_dirs for part in rel_parts[:-1]):
                continue
            if path.suffix.lower() not in self._include:
                continue
            if path.stat().st_size == 0:
                self.skipped_empty.append(path.relative_to(self.root).as_posix())
                continue
            files.append(path)
        files.sort(key=lambda path: path.relative_to(self.root).as_posix())
        if self._sample_pct is not None:
            files = [
                path
                for path in files
                if in_sample(make_doc_id(self.dataset, self._key(path)), self._sample_pct)
            ]
        if self._max_files is not None:
            return files[: self._max_files]
        return files

    def scan(self) -> list[DocumentRef]:
        self.skipped_empty = []
        refs: list[DocumentRef] = []
        self._paths = {}
        for path in self._iter_files():
            key = self._key(path)
            data = path.read_bytes()
            doc_id = make_doc_id(self.dataset, key)
            self._paths[doc_id] = path
            refs.append(
                DocumentRef(doc_id, self.dataset, key, content_version(data), len(data), self._fmt)
            )
        return refs

    def fetch(self, doc_id: str) -> bytes:
        if doc_id not in self._paths:
            self.scan()
        return self._paths[doc_id].read_bytes()

    def get_permissions(self, doc_id: str) -> list[str]:
        return sorted(self._acl.groups_for(doc_id))
