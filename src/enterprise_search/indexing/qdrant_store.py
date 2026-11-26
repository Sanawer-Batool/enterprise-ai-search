from __future__ import annotations

from qdrant_client import QdrantClient, models

from enterprise_search.embeddings.base import Embedding
from enterprise_search.schemas import Chunk

_INDEXED = ("acl_groups", "doc_id", "source", "doc_type", "version")


def _match(key: str, value: str) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))


class QdrantStore:
    def __init__(self, client: QdrantClient, collection: str, dense_dim: int = 1024):
        self._client = client
        self._name = collection
        self._dim = dense_dim

    def ensure_collection(self) -> None:
        if self._client.collection_exists(self._name):
            return
        self._client.create_collection(
            self._name,
            vectors_config={
                "dense": models.VectorParams(size=self._dim, distance=models.Distance.COSINE)
            },
            sparse_vectors_config={
                "sparse": models.SparseVectorParams(index=models.SparseIndexParams(on_disk=False))
            },
        )
        for field in _INDEXED:
            self._client.create_payload_index(
                self._name, field_name=field, field_schema=models.PayloadSchemaType.KEYWORD
            )

    def upsert_chunks(
        self, chunks: list[Chunk], embeddings: list[Embedding], batch: int = 64
    ) -> None:
        points = [
            models.PointStruct(
                id=c.chunk_id,
                vector={
                    "dense": e.dense,
                    "sparse": models.SparseVector(indices=e.sparse.indices, values=e.sparse.values),
                },
                payload=c.model_dump(mode="json", exclude={"chunk_id"}),
            )
            for c, e in zip(chunks, embeddings, strict=True)
        ]
        for i in range(0, len(points), batch):
            self._client.upsert(self._name, points=points[i : i + batch], wait=True)

    def delete_stale_versions(self, doc_id: str, keep_version: str) -> None:
        """Remove chunks of this doc from any OTHER version (ADR 0004)."""
        self._delete(
            models.Filter(
                must=[_match("doc_id", doc_id)], must_not=[_match("version", keep_version)]
            )
        )

    def delete_other_chunks(self, doc_id: str, keep_ids: list[str]) -> None:
        """Remove every chunk of this doc that is not in keep_ids."""
        if not keep_ids:
            self.delete_doc(doc_id)
            return
        self._delete(
            models.Filter(
                must=[_match("doc_id", doc_id)],
                must_not=[models.HasIdCondition(has_id=keep_ids)],
            )
        )

    def delete_doc(self, doc_id: str) -> None:
        self._delete(models.Filter(must=[_match("doc_id", doc_id)]))

    def _delete(self, flt: models.Filter) -> None:
        self._client.delete(
            self._name, points_selector=models.FilterSelector(filter=flt), wait=True
        )

    def chunk_ids_for(self, doc_id: str) -> list[str]:
        points, _ = self._client.scroll(
            self._name,
            scroll_filter=models.Filter(must=[_match("doc_id", doc_id)]),
            limit=10_000,
            with_payload=False,
        )
        return sorted(str(p.id) for p in points)

    def count(self) -> int:
        return self._client.count(self._name, exact=True).count
