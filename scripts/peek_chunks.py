import argparse

from qdrant_client import QdrantClient, models

from enterprise_search.config import settings


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("count", nargs="?", type=int, default=5)
    args = parser.parse_args()

    client = QdrantClient(url=settings.qdrant_url)
    points, _ = client.scroll(
        settings.qdrant_collection,
        limit=args.count,
        with_payload=True,
        scroll_filter=models.Filter(
            must=[
                models.FieldCondition(
                    key="source",
                    match=models.MatchValue(value=args.source),
                )
            ]
        ),
    )
    for point in points:
        payload = point.payload
        print(
            f"[{payload['token_count']} tok table={payload['is_table']}] "
            f"{payload['title']} | {' > '.join(payload['section_path'])}\n"
            f"{payload['text'][:250]!r}\n"
        )


if __name__ == "__main__":
    main()
