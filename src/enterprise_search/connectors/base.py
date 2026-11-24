"""The common connector interface. Every data source implements these three methods."""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from datetime import datetime

from enterprise_search.schemas import Document


class Connector(ABC):
    name: str

    @abstractmethod
    def list_changes(self, since: datetime | None) -> Iterable[Document]:
        """Yield documents added or modified since `since` (None = everything)."""

    @abstractmethod
    def list_deleted(self, known_doc_ids: set[str]) -> set[str]:
        """Return the ids from `known_doc_ids` that no longer exist in the source."""

    @abstractmethod
    def fetch(self, doc_id: str) -> bytes:
        """Return the raw bytes of a document."""

    @abstractmethod
    def get_permissions(self, doc_id: str) -> list[str]:
        """Return the groups allowed to see this document."""
