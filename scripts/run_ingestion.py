import argparse
import time
from pathlib import Path

import psycopg
import yaml
from minio import Minio
from qdrant_client import QdrantClient

from enterprise_search.config import load_yaml_config, settings
from enterprise_search.connectors.local_folder import LocalFolderConnector
from enterprise_search.connectors.postgres_products import PostgresProductsConnector
from enterprise_search.embeddings.bge_m3 import BgeM3Embedder
from enterprise_search.indexing.qdrant_store import QdrantStore
from enterprise_search.ingestion.raw_store import RawStore
from enterprise_search.ingestion.registry import Registry
from enterprise_search.ingestion.runner import SyncResult, run_sync
from enterprise_search.ingestion.tokens import hf_counter
from enterprise_search.security.acl_policy import load_policy


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--sample", type=int, default=None, help="only the first N files")
    ap.add_argument("--sample-pct", type=int, default=None, help="deterministic percentage of docs")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--reindex", action="store_true", help="re-process unchanged docs too")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path("configs/sources.yaml").read_text())
    src = cfg["sources"][args.dataset]
    tune = load_yaml_config()

    with psycopg.connect(settings.postgres_dsn) as conn:
        registry = Registry(conn)
        if src.get("type") == "postgres_products":
            connector = PostgresProductsConnector(
                conn, load_policy(), sample_pct=args.sample_pct, max_docs=args.sample
            )
        else:
            connector = LocalFolderConnector(
                args.dataset,
                Path(cfg["data_root"]) / src["path"],
                load_policy(),
                include_ext=src["include_ext"],
                max_files=args.sample,
                sample_pct=args.sample_pct,
                fmt=src.get("fmt"),
                key_fn=(
                    (lambda rel: rel.parent.as_posix()) if src.get("key_mode") == "parent" else None
                ),
            )
        if args.dry_run:
            plan = connector.plan(registry.known_versions(args.dataset))
            print(
                f"{args.dataset}: new={len(plan.new)} updated={len(plan.updated)} "
                f"unchanged={plan.unchanged} deleted={len(plan.deleted)}"
            )
            return

        raw = RawStore(
            Minio(
                settings.minio_endpoint,
                access_key=settings.minio_root_user,
                secret_key=settings.minio_root_password,
                secure=False,
            ),
            settings.minio_bucket,
        )
        store = QdrantStore(
            QdrantClient(url=settings.qdrant_url),
            settings.qdrant_collection,
            dense_dim=1024,
        )
        store.ensure_collection()
        embedder = BgeM3Embedder(
            batch_size=tune["embedding"]["batch_size"],
            max_length=tune["embedding"]["max_length"],
        )
        started = time.monotonic()

        def progress(i: int, total: int, result: SyncResult) -> None:
            rate = result.chunks / max(time.monotonic() - started, 1e-9)
            print(
                f"  {i}/{total} docs | {result.chunks} chunks | {rate:.1f} chunks/s "
                f"| failed={len(result.failed)}"
            )

        result = run_sync(
            connector,
            registry=registry,
            store=store,
            raw=raw,
            embedder=embedder,
            count=hf_counter(),
            tune=tune,
            doc_type=src["doc_type"],
            reindex=args.reindex,
            on_progress=progress,
        )
        print(
            f"{args.dataset}: new={result.new} updated={result.updated} "
            f"unchanged={result.unchanged} deleted={result.deleted} "
            f"chunks={result.chunks} failed={len(result.failed)}"
        )
        for doc_id, error in result.failed[:10]:
            print(f"  FAILED {doc_id}: {error}")
        if getattr(connector, "skipped_empty", None):
            print("skipped empty:", connector.skipped_empty)


if __name__ == "__main__":
    main()
