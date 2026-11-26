# ADR 0004: Deterministic ids and insert-then-delete updates
Status: accepted
Context: Ingestion must be idempotent (re-running creates no duplicates) and must handle edits
and deletes without leaving stale chunks searchable.
Decision:
- doc_id = "<dataset>:<stable key>". The key is a path or a source id that survives edits
  (products use `parent_asin`; SEC filings use ticker/form/accession number). See ids.py.
- version = first 16 hex chars of SHA-256 of the raw bytes. Unchanged version -> skip the document.
- chunk_id = uuid5(doc_id | version | chunk_index): deterministic and a valid Qdrant point id.
- Update flow: parse and embed the new version, upsert its chunks, THEN delete chunks of the same
  doc_id whose version differs. Searches never see a gap, and a shorter new version leaves no
  stale tail chunks.
- Delete flow: mark documents.status = 'deleted' with deleted_at, then delete the doc's chunks
  from Qdrant. The registry row stays as history.
- Sources without a modified date (e.g. products) use ingestion time as updated_at; change
  detection relies on version, not on updated_at.
Consequences: re-ingesting identical input produces identical ids and zero writes. Verified by
tests/integration/test_ingestion_idempotency.py in week 2.

## Addendum: reindex
A reindex (`--reindex`) re-ingests a document whose raw bytes did not change, for example after a parser or chunker fix. Because chunk ids depend on version and index, the runner upserts the new chunks first and then deletes every chunk of that document that is not in the new set. This removes stale tail chunks from the earlier chunking and leaves no search gap.
