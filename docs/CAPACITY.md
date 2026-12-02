# Capacity Plan: NikshayNavigator

**Full corpus target:** 5,000+ pages of applicable NTEP guidelines, training modules and circulars.

## 1. Current Configuration

| Parameter | Current value |
|---|---:|
| Chunking strategy | `structure` |
| Embedding model | `gemini-embedding-001` |
| Embedding dimensions | 768 |
| Vector data type | float32 |
| Chunk selection | Child chunks (parent chunks excluded) |
| USD to INR assumption | Rs 95 |
| Embedding price assumption | USD 0.15 / million tokens |

## 2. Measured Corpus (Day 12)

Measurements retrieved directly from the PostgreSQL database.

- **Documents:** 15 (measured corpus)
- **PDF pages:** 1,018
- **Child chunks:** 4,376
- **Total tokens:** 586,885
- **Average chunks per page:** 4.3

## 3. Projected Vector Capacity

Projection for a 5,000-page corpus, using the measured chunks-per-page ratio.

<!-- vectors:start -->
Measured today: 4,376 chunks from 1,018 pages = 4.3 chunks per page, 586,885 tokens.

| Measurement | Current corpus | Full target (5,000 pages) |
|---|---:|---:|
| Chunks | 4,376 | 21,493 |
| Vectors at 768 dimensions | 13.4 MB | 66.0 MB |
| Vectors at 3,072 dimensions | 53.8 MB | 264.1 MB |
| Vectors at 256 dimensions | 4.5 MB | 22.0 MB |
| One-time embedding cost | Rs 8.36 | Rs 41.08 |

**Storage formula:**

`Vector storage = Number of chunks × Dimensions × 4 bytes`

For one million chunks at 768 dimensions, raw vector storage is approximately 3.1 GB.

<!-- vectors:end -->

## 4. Assumptions and Limitations

1. Vector storage assumes four bytes per dimension (float32).
2. The estimates represent raw vector storage and exclude PostgreSQL indexes, metadata, row overhead and other database storage.
3. Allow additional storage for indexes; actual usage depends on the database index configuration.
4. Embedding cost uses an assumed price of USD 0.15 per million tokens and an exchange rate of Rs 95 per USD.
5. These are estimated one-time embedding costs, not confirmed API billing amounts.
6. Full-corpus projections assume the current chunks-per-page and tokens-per-chunk averages remain representative.
7. Scanned PDFs and documents with poor text extraction may require OCR and can change the estimates.
8. Actual PostgreSQL storage usage must be checked against the database provider's available capacity.

## 5. What I Conclude

**Is embedding cost a problem?**

Based on the current assumptions, embedding the projected 5,000-page corpus once costs approximately Rs 41.08. This is relatively small, although retries, re-embedding and future corpus updates can add costs.

**Will vectors fit in PostgreSQL?**

The projected raw vector storage at 768 dimensions is approximately 66 MB. Indexes, metadata and database overhead require additional capacity. The actual database limit must be verified before declaring capacity sufficient.

**Which estimate is least certain?**

The full-corpus projection is least certain because it assumes the current corpus represents the future documents. Different document structures, extraction quality and chunk counts may change the results.

**What happens when the corpus grows?**

Storage, embedding cost and processing requirements grow approximately linearly if the average chunks and tokens per page remain constant. Capacity should be recalculated as new documents are ingested.

## 6. Next Capacity Checks

- [ ] Compare estimated storage with actual PostgreSQL usage.
- [ ] Measure index overhead after vector indexing.
- [ ] Recalculate capacity when the corpus grows.
- [ ] Compare 768-dimensional and 256-dimensional retrieval quality before choosing a reduced dimension.
