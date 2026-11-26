from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from enterprise_search.connectors.base import Connector, DocumentRef
from enterprise_search.ids import content_version, in_sample, make_doc_id

_COLUMNS = (
    "parent_asin, title, store, main_category, price, average_rating, "
    "rating_number, categories, features, description, details"
)


class GroupsProvider(Protocol):
    def groups_for(self, doc_id: str) -> Iterable[str]: ...


def _clip(value, limit: int = 300) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= limit else text[:limit] + "..."


def render_product(product: dict) -> str:
    """Render a product as one Markdown document without section-splitting headings."""
    title = " ".join(str(product.get("title") or product["parent_asin"]).split())
    metadata = []
    if product.get("store"):
        metadata.append(f"Store: {product['store']}")
    if product.get("main_category"):
        metadata.append(f"Category: {product['main_category']}")
    if product.get("categories"):
        metadata.append("Categories: " + " > ".join(product["categories"]))
    if product.get("price") is not None:
        metadata.append(f"Price: {product['price']}")
    if product.get("average_rating") is not None:
        ratings = product.get("rating_number") or 0
        metadata.append(f"Rating: {product['average_rating']} ({ratings} ratings)")

    parts = [f"# {title}", "\n".join(metadata)]
    if product.get("features"):
        parts.append(
            "Features:\n" + "\n".join(f"- {_clip(feature)}" for feature in product["features"])
        )
    for description in product.get("description") or []:
        parts.append(_clip(description, 1000))
    specifications = [
        f"{key}: {_clip(value, 200)}"
        for key, value in (product.get("details") or {}).items()
        if value
    ]
    if specifications:
        parts.append("Specifications:\n" + "\n".join(specifications))
    return "\n\n".join(part for part in parts if part) + "\n"


class PostgresProductsConnector(Connector):
    dataset = "products"

    def __init__(
        self,
        conn,
        acl_policy: GroupsProvider,
        sample_pct: int | None = None,
        max_docs: int | None = None,
    ) -> None:
        if sample_pct is not None and not 0 <= sample_pct <= 100:
            raise ValueError("sample_pct must be between 0 and 100")
        if max_docs is not None and max_docs < 0:
            raise ValueError("max_docs must be >= 0")
        self._conn = conn
        self._acl = acl_policy
        self._sample_pct = sample_pct
        self._max_docs = max_docs
        self._data: dict[str, bytes] = {}

    @property
    def is_partial(self) -> bool:
        return self._sample_pct is not None or self._max_docs is not None

    def scan(self) -> list[DocumentRef]:
        with self._conn.cursor() as cur:
            cur.execute(f"SELECT {_COLUMNS} FROM products ORDER BY parent_asin")
            columns = [description[0] for description in cur.description]
            rows = [dict(zip(columns, row, strict=True)) for row in cur.fetchall()]
        self._conn.commit()

        refs: list[DocumentRef] = []
        self._data = {}
        for row in rows:
            doc_id = make_doc_id(self.dataset, row["parent_asin"])
            if self._sample_pct is not None and not in_sample(doc_id, self._sample_pct):
                continue
            data = render_product(row).encode("utf-8")
            self._data[doc_id] = data
            refs.append(
                DocumentRef(
                    doc_id,
                    self.dataset,
                    row["parent_asin"],
                    content_version(data),
                    len(data),
                    ".md",
                )
            )
        if self._max_docs is not None:
            return refs[: self._max_docs]
        return refs

    def fetch(self, doc_id: str) -> bytes:
        if doc_id not in self._data:
            self.scan()
        return self._data[doc_id]

    def get_permissions(self, doc_id: str) -> list[str]:
        return sorted(self._acl.groups_for(doc_id))
