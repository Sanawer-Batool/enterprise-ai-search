import json
import math
from pathlib import Path

import psycopg
import yaml
from psycopg.types.json import Jsonb

from enterprise_search.config import settings


def num(value, cast):
    if value is None:
        return None
    try:
        parsed = cast(str(value).replace("$", "").replace(",", ""))
    except (TypeError, ValueError, OverflowError):
        return None
    if isinstance(parsed, float) and not math.isfinite(parsed):
        return None
    return parsed


def as_list(value):
    if isinstance(value, list):
        return [str(item) for item in value if item]
    return [str(value)] if value else []


def as_dict(value):
    if isinstance(value, dict):
        return value
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def main() -> None:
    cfg = yaml.safe_load(Path("configs/sources.yaml").read_text())
    path = Path(cfg["data_root"]) / "products" / "electronics_products.jsonl"

    rows = []
    with path.open(encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            record = json.loads(line)
            if not record.get("parent_asin"):
                continue
            rows.append(
                (
                    record["parent_asin"],
                    record.get("title"),
                    record.get("store"),
                    record.get("main_category"),
                    num(record.get("price"), float),
                    num(record.get("average_rating"), float),
                    num(record.get("rating_number"), lambda value: int(float(value))),
                    Jsonb(as_list(record.get("categories"))),
                    Jsonb(as_list(record.get("features"))),
                    Jsonb(as_list(record.get("description"))),
                    Jsonb(as_dict(record.get("details"))),
                )
            )

    sql = """
        INSERT INTO products (
            parent_asin, title, store, main_category, price, average_rating,
            rating_number, categories, features, description, details
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (parent_asin) DO UPDATE SET
            title = EXCLUDED.title,
            store = EXCLUDED.store,
            main_category = EXCLUDED.main_category,
            price = EXCLUDED.price,
            average_rating = EXCLUDED.average_rating,
            rating_number = EXCLUDED.rating_number,
            categories = EXCLUDED.categories,
            features = EXCLUDED.features,
            description = EXCLUDED.description,
            details = EXCLUDED.details,
            loaded_at = now()
    """
    with psycopg.connect(settings.postgres_dsn) as conn, conn.cursor() as cur:
        cur.executemany(sql, rows)
    print(f"loaded {len(rows)} products")


if __name__ == "__main__":
    main()
