# 0005: Sampling, CPU throughput and parser choices

## Status
Accepted

## Context
Embedding runs on CPU only (8 cores, no GPU). BGE-M3 measured about 1.1 chunks/s (SEC about 0.8-0.9). The full md/rst corpus would be about 90K chunks, roughly 24 hours of embedding. The project has only a few days.

## Decisions
- Sample documents by a salted hash of doc_id: 10% for gitlab-handbook, kubernetes and python; 20% for products. Raising the percentage later only adds documents. The salt keeps the sample independent of the ACL slice.
- Index all of compliance (2 PDFs) and all 10 SEC filings (main 10-K document only).
- PDFs: Docling with OCR off, converted to Markdown, then `clean_pdf_markdown` (EUR-Lex markers, soft hyphens, article heading merge).
- SEC: extract the main 10-K from the SGML submission, detect Part/Item headings (both "Item" and "ITEM" styles), clean tables.
- Products: one single-section Markdown document per product, so one product is about one chunk.
- The Week 6 scale test uses synthetic vectors, because embedding 1M real chunks on this CPU would take about 10 days.

## Result
1,620 active documents, 14,638 chunks; Postgres and Qdrant counts are equal. SEC filings show 22-23 distinct Items each.

## Consequences
Eval results describe this sample, not the full corpus. Numbers must be reported that way.
