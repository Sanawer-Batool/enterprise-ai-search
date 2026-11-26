from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class DocumentRef:
    doc_id: str
    dataset: str
    key: str
    version: str
    size_bytes: int
    fmt: str | None = None


@dataclass
class SyncPlan:
    new: list[DocumentRef] = field(default_factory=list)
    updated: list[DocumentRef] = field(default_factory=list)
    unchanged: int = 0
    deleted: list[str] = field(default_factory=list)

    @property
    def to_ingest(self) -> list[DocumentRef]:
        return self.new + self.updated


def plan_sync(
    refs: list[DocumentRef],
    known_versions: Mapping[str, str],
    *,
    allow_deletes: bool = True,
) -> SyncPlan:
    """Compare what the source has now with what the registry knows.

    known_versions: doc_id -> current_version for ACTIVE docs of this dataset.
    """
    plan = SyncPlan()
    seen: set[str] = set()
    for ref in refs:
        seen.add(ref.doc_id)
        old = known_versions.get(ref.doc_id)
        if old is None:
            plan.new.append(ref)
        elif old != ref.version:
            plan.updated.append(ref)
        else:
            plan.unchanged += 1
    if allow_deletes:
        plan.deleted = sorted(set(known_versions) - seen)
    return plan


class Connector(ABC):
    dataset: str

    @property
    def is_partial(self) -> bool:
        """True if scan() may return only a subset of the source."""
        return False

    @abstractmethod
    def scan(self) -> list[DocumentRef]:
        """List every current document with its content version."""

    @abstractmethod
    def fetch(self, doc_id: str) -> bytes:
        """Return the raw bytes of one document."""

    @abstractmethod
    def get_permissions(self, doc_id: str) -> list[str]:
        """Return the access groups for one document."""

    def plan(self, known_versions: Mapping[str, str]) -> SyncPlan:
        return plan_sync(self.scan(), known_versions, allow_deletes=not self.is_partial)
