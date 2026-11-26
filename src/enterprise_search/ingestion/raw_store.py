from __future__ import annotations

import io

from minio import Minio


class RawStore:
    """Raw files in MinIO at <dataset>/<key>. Overwriting is safe (idempotent)."""

    def __init__(self, client: Minio, bucket: str = "raw-documents") -> None:
        self._client = client
        self._bucket = bucket

    @staticmethod
    def object_name(dataset: str, key: str) -> str:
        return f"{dataset}/{key}"

    def put(self, dataset: str, key: str, data: bytes) -> str:
        name = self.object_name(dataset, key)
        self._client.put_object(
            self._bucket,
            name,
            io.BytesIO(data),
            length=len(data),
            content_type="application/octet-stream",
        )
        return name

    def uri(self, name: str) -> str:
        return f"s3://{self._bucket}/{name}"
