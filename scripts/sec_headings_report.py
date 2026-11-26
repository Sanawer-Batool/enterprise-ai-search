import collections

from qdrant_client import QdrantClient, models

from enterprise_search.config import settings

client = QdrantClient(url=settings.qdrant_url)
flt = models.Filter(
    must=[models.FieldCondition(key="source", match=models.MatchValue(value="sec"))]
)
total, empty = collections.Counter(), collections.Counter()
items = collections.defaultdict(set)
offset = None
while True:
    points, offset = client.scroll(
        settings.qdrant_collection,
        scroll_filter=flt,
        limit=500,
        offset=offset,
        with_payload=["title", "section_path"],
    )
    for point in points:
        title, path = point.payload["title"], point.payload["section_path"]
        total[title] += 1
        if not path:
            empty[title] += 1
        if len(path) > 1:
            items[title].add(path[1].split(".")[0])
    if offset is None:
        break

for title in sorted(total):
    print(
        f"{title}: {total[title]} chunks, {empty[title]} with no section, "
        f"{len(items[title])} distinct items"
    )
