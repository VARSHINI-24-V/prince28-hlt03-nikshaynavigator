
# Day 1 - NikshayNavigator Foundation

## 1. Project Setup

- Project: NikshayNavigator
- Python package: `nikshaynavigator`
- Python version: 3.12
- Package manager: uv
- Project structure: src layout
- Dependency management: `pyproject.toml` and `uv.lock`

## 2. Project Definition and Documentation

Created the initial project documentation:

- `README.md` - project overview, target user, problem statement, data sources and target metric.
- `docs/QUESTIONS.md` - 10 evaluation questions, including one unanswerable patient-specific question.
- `docs/REQUIREMENTS.md` - 5 functional and 5 non-functional requirements.

Target user:
Senior Treatment Supervisor in Tiruvallur district who follows approximately 120 TB patients.

Core problem:
Providing reliable TB programme guidance while prioritizing the latest valid NTEP guidelines and avoiding superseded treatment recommendations.

Target metric:
95% latest-guideline correctness across 40 evaluation questions.

## 3. Quality Gates and Secret Management

Configured:

- Ruff for linting and formatting.
- Pytest for automated testing.
- Pre-commit hooks.
- `detect-secrets` for secret scanning.
- `.gitignore` to exclude local and sensitive files.
- `.env.example` for placeholder environment configuration.
- `.env` for private local settings.

Verified that `.env` is excluded from Git.

## 4. FastAPI Service Foundation

Implemented the initial FastAPI application with an application factory.

Main components:

- `config.py` - environment-based configuration using Pydantic Settings.
- `logging_setup.py` - structured JSON logging.
- `store.py` - JSON-based sample record storage.
- `api/deps.py` - dependency injection.
- `api/errors.py` - RFC 9457 problem-details error handling.
- `api/middleware.py` - request ID, request timing and exception handling.
- `api/routes/health.py` - health and readiness endpoints.
- `api/routes/documents.py` - document listing and retrieval routes.
- `api/main.py` - application factory and route registration.

## 5. Initial API Endpoints

Implemented:

- GET `/health` - application liveness.
- GET `/ready` - checks whether sample records are loaded.
- GET `/v1/documents` - document listing with pagination and search.
- GET `/v1/documents/{id}` - retrieve a document by ID.

Additional behaviour:

- HTTP 404 for missing documents.
- HTTP 422 for invalid request parameters.
- RFC 9457 problem-details responses.
- Request IDs included in responses and structured logs.

## 6. Initial Testing

- Created automated API and health tests.
- Initial test suite: 10 passing tests.
- Ruff checks passed.
- Verified application configuration rejects invalid `APP_ENV` values.

## 7. Git and Pull Request

- Development branch: `feat/day-01-foundation`.
- Created and merged PR #1.
- Repository: https://github.com/VARSHINI-24-V/prince28-hlt03-nikshaynavigator/pull/1

---

# Day 2 - Sample Data Completion

## 1. Objective

Complete the initial real-world sample dataset for NikshayNavigator before integrating PostgreSQL.

The Day 1 assignment required at least 5 real records initially, increasing to 20 records by the end of the day.

## 2. Data Source Categories

Collected sample guideline information from public NTEP and Central TB Division sources, including:

- Drug-resistant TB management guidelines.
- TB preventive treatment guidelines.
- Differentiated TB care guidance.
- Technical and operational guidelines.
- NTEP training modules.
- Ni-kshay Poshan Yojana documents.

## 3. Sample Record Structure

The dataset uses fields such as:

- `id`
- `document`
- `year`
- `topic`
- `population`
- `recommendation`
- `supersedes`
- `source_url`

## 4. Data Quality Rules

- Every record must have a unique identifier.
- Use real information from the source documents.
- Do not invent missing values.
- Use `null` when source information is unavailable.
- Preserve document names and publication years.
- Maintain source URLs for traceability.

## 5. Dataset Verification

File: `data/sample_records.json`

- Required target: 20 records.
- Current verified record count: 20.
- Dataset used as the initial source for the Day 3 PostgreSQL migration and loader.

## 6. Day 2 Outcome

The 20-record sample dataset was available as a prerequisite for Day 3 database migration, idempotent loading and PostgreSQL-backed API development.

# Day 3 - PostgreSQL Migration Notes

## 1. Database Setup

- Database: Neon PostgreSQL
- Driver: asyncpg
- ORM: SQLAlchemy (async)
- Migration tool: Alembic

## 2. Database Migrations

### Migration 1

Revision: `fad307f9e292`

Created:
- documents
- pages

### Migration 2

Revision: `98a8d884fea6`

Created:
- `ix_documents_metadata_gin`
- PostgreSQL GIN index using `jsonb_path_ops`

## 3. Idempotent Loader Verification

First run:

```text
records=20 inserted=20 updated=0 unchanged=0
```

Second run:

```text
records=20 inserted=0 updated=0 unchanged=20
```

Modified record run:

```text
records=20 inserted=0 updated=1 unchanged=19
```

Restored record run:

```text
records=20 inserted=0 updated=1 unchanged=19
```

## 4. API Verification

Verified endpoints:

- GET `/health`
- GET `/ready`
- GET `/v1/documents`
- GET `/v1/documents?limit=3`
- GET `/v1/documents?q=tuberculosis`
- GET `/v1/documents?topic=...`
- Invalid metadata filter returns HTTP 400.

## 5. Unit Tests

Original Day 3 tests:

- 16 passed.
- 3 optional integration tests are skipped when `TEST_DATABASE_URL` is not configured.

Additional enhancement tests:

- Database pool monitoring tests.
- API sorting tests.
- Fake repository updated to support sorting.

Full test suite and Ruff checks passed after the repository compatibility update.

## 6. GIN Index EXPLAIN Verification

Query:

```sql
SELECT id, external_id, title
FROM documents
WHERE metadata @> '{"topic": "Drug-resistant TB diagnosis"}'::jsonb;
```

Observed execution plan:

```text
Bitmap Heap Scan on documents
  -> Bitmap Index Scan on ix_documents_metadata_gin

Planning Time: 6.715 ms
Execution Time: 4.283 ms
```

Sequential scans were disabled for this demonstration to show GIN index usage.

## 7. Security

- DATABASE_URL stored in local `.env`.
- `.env` excluded from Git.
- `.env.example` contains placeholder configuration.

## 8. Additional Enhancement: API Sorting

Added sorting support to the documents listing API.

Supported sorting fields:

- `external_id`
- `title`
- `published_on`

Supported sorting directions:

- `asc` – Ascending order.
- `desc` – Descending order.

Example requests:

```text
GET /v1/documents?sort_by=title&order=asc

GET /v1/documents?sort_by=title&order=desc

GET /v1/documents?sort_by=published_on&order=desc
```

Implementation details:

- Sorting is performed at the SQLAlchemy repository layer.
- Allowed sorting fields are controlled through a whitelist.
- Invalid sorting fields return HTTP 400.
- Invalid sorting directions return HTTP 400.
- Sorting parameters are excluded from dynamic metadata filters.
- Existing search, filtering and pagination behaviour is preserved.

Automated tests cover ascending sorting, descending sorting and invalid sorting fields.

## 9. Additional Enhancement: Database Connection Pool Monitoring

Added a database monitoring endpoint:

```text
GET /metrics/db-pool
```

SQLAlchemy connection pool configuration:

- Pool size: 5
- Maximum overflow: 2
- Maximum configured connections: 7
- `pool_pre_ping`: Enabled

Metrics exposed:

| Metric | Description |
|---|---|
| pool_size | Configured pool capacity |
| max_overflow | Maximum additional connections |
| max_connections | Maximum configured connections |
| checked_out | Connections currently in use |
| checked_in | Connections currently idle |
| overflow | Current SQLAlchemy overflow value |
| status | Monitoring endpoint status |

Example response:

```json
{
  "pool_size": 5,
  "max_overflow": 2,
  "max_connections": 7,
  "checked_out": 0,
  "checked_in": 0,
  "overflow": -5,
  "status": "available"
}
```

Note: Pool statistics are live snapshots. A negative overflow value can occur when the pool has not yet created connections.

Database readiness was also verified:

```text
GET /ready
HTTP 200
database: true
```

Automated tests cover:

- Successful pool metrics response.
- Missing database engine returns HTTP 503.

# Day 4 - Docker and Database Testing

## 1. Production Dockerfile

- Created a multi-stage Dockerfile.
- Used Python 3.12 slim base image.
- Used uv for dependency installation.
- Configured a non-root application user.
- Added commit SHA build argument for image version tracking.

## 2. Docker Compose

Configured services:

- FastAPI application
- PostgreSQL with pgvector
- Redis
- Database migration and sample-data loading

Verified service startup and health checks.

## 3. Testing Structure

Organized tests into:

- Unit tests
- Database integration tests

Configured a separate test database for integration testing.

## 4. Test Results

- 28 tests passed.
- 7 database integration tests passed.
- Coverage verification completed.
- Ruff and pre-commit checks passed.

## 5. Developer Commands

Added Makefile and Poe task commands for common development operations.

## 6. GitHub Delivery

- PR #4: Docker and database testing.
- PR #5: Development documentation and environment setup.

PR #4: https://github.com/VARSHINI-24-V/prince28-hlt03-nikshaynavigator/pull/4
PR #5: https://github.com/VARSHINI-24-V/prince28-hlt03-nikshaynavigator/pull/5


# Day 5  - Audit Evidence and Lead Time

### Automatic Deployment Lead Time

Measured from PR merge to successful production smoke test.

| PR | Merge time (IST) | Smoke passed (IST) | Lead time |
|---|---|---|---|
| #7 | 15:14:53 | 15:17:13 | 2m 20s |
| #8 | 15:40:52 | 15:43:19 | 2m 27s |
| #9 | 20:33:21 | 20:36:14 | 2m 54s |

Average lead time: approximately 2m 34s.

### Initial Automatic Deployment - Smoke Test Output

```text
ok   /health -> 200, version 37f70ae633e2eb781ed3044588bcbbdce3e3d7af
ok   /ready -> 200 {'status': 'ready', 'checks': {'database': True}}
ok   /v1/documents?limit=1 -> 200 (total=20, returned=1)
Smoke test passed
```

### Rollback Drill Timing

- Rollback started: 21:01:12 IST
- Rollback smoke test passed: 21:02:00 IST
- Workflow duration: 51 seconds.
- Rollback SHA: `2f5f16a62329384071067016b1ba915efbed4e98`

### Roll-forward Timing

- Roll-forward started: 21:06:32 IST
- Roll-forward smoke test passed: 21:07:17 IST
- Workflow duration: 48 seconds.
- Restored SHA: `e237a9cb0ef26073ba0b0e4bc7c5c8f51f58b59e`

### Database Schema Safety

The rollback changed the application image but did not revert the database schema. No schema-changing migration was introduced between the selected image versions. Both application versions were compatible with the existing schema.

### First Request Performance

UptimeRobot checks `/health` every five minutes. This periodic traffic helps keep the Render service warm and can reduce cold-start delays.

### Remaining Stretch Tasks

- Human deployment approval gate: pending verification/configuration.
- Dependabot weekly updates: pending.
- Pre-commit in CI: pending.
- Lead-time measurement: completed.

### Two Additional Enhancements

- Container vulnerability scanning and SBOM generation: pending.
- Nightly synthetic production monitoring: pending.

### robots.txt

- Site: https://tbcindia.mohfw.gov.in
- Result: HTTP 404 Not Found.
- No robots.txt directives were published at this endpoint.
- RFC 9309 classifies HTTP 4xx as unavailable; resource access is permitted under the robots protocol.
- Website copyright and document-specific reuse restrictions are checked separately.

## D06 · Collecting the corpus

### Start target
- Target: 15 core NTEP guidelines, approximately 1,500 pages.
- First collection: 10 documents.
- Initial download: 10 downloaded, 0 skipped, 0 blocked, 0 failed.

### robots.txt
- Site: https://tbcindia.mohfw.gov.in
- Result: HTTP 404 Not Found.
- No robots.txt directives were published at this endpoint.
- Copyright and document-specific reuse restrictions are checked separately.

### Kill and resume
- Run 1: Pressed Ctrl+C after 4 completed files.
- Run 2: downloaded=6, skipped=4, blocked=0, failed=0.
- Run 3: downloaded=0, skipped=10, blocked=0, failed=0.
- No completed document was downloaded again.

### Initial integrity
- Manifest records: 10.
- Downloaded documents: 10.
- Missing files: 0.
- Partial files: 0.
- Initial corpus size: approximately 135.4 MB.

<!-- D07_PARSER_COMPARISON_START -->
## D07 — Parser comparison

Selection: 10 largest downloaded PDFs by manifest file size.
Both parsers were tested without OCR for a native-text comparison.

| File | Size (MB) | PyMuPDF pages/chars | pypdf pages/chars |
|---|---:|---:|---:|
| 8368587497guidelines-for-pmdt-in-india-1-1be1189b.pdf | 48.24 | 334/857785 | 334/678119 |
| 1874197613standard-treatment-workflows-e143f46c.pdf | 22.69 | FAILED | FAILED |
| 281220200400operational-guidelines-for-tb-services-at-hwc-23-5d396131.pdf | 22.67 | 52/73911 | 52/56152 |
| national-guidance-on-differential-tb-care-final-march-2025-3-29afdcfa.pdf | 18.09 | 105/216182 | 105/170192 |
| 2239437973guidance-documents-on-community-engagement-under-n-050fda29.pdf | 15.75 | FAILED | FAILED |
| guidelines-for-programmatic-management-of-tuberculosis-preve-026160ce.pdf | 12.94 | 123/244632 | 123/219432 |
| 7702334778training-module-on-extrapulmonary-tb-book-24032023-c400daac.pdf | 11.42 | 204/408953 | 204/384613 |
| guidance-document-nutritional-care-support-for-tb-patients-i-e000b6fa.pdf | 10.49 | 107/231595 | 107/189452 |
| national-guidelines-for-management-of-dr-tb-27-3-2025-d1711f6b.pdf | 8.64 | 82/187936 | 82/165143 |
| guidance-document-on-ni-kshay-mitra-initiative-2026-compress-d9a1e68a.pdf | 5.98 | 58/81331 | 58/72047 |

| File | PyMuPDF time (s) | pypdf time (s) | Tables | Verdict |
|---|---:|---:|---:|---|
| 8368587497guidelines-for-pmdt-in-india-1-1be1189b.pdf | 45.12 | 7.57 | 146 | PyMuPDF: more text |
| 1874197613standard-treatment-workflows-e143f46c.pdf | 52.34 | 31.56 | N/A | Manual/OCR required |
| 281220200400operational-guidelines-for-tb-services-at-hwc-23-5d396131.pdf | 13.66 | 0.51 | 13 | PyMuPDF: more text |
| national-guidance-on-differential-tb-care-final-march-2025-3-29afdcfa.pdf | 12.59 | 6.50 | 36 | PyMuPDF: more text |
| 2239437973guidance-documents-on-community-engagement-under-n-050fda29.pdf | 23.86 | 3.95 | N/A | Manual/OCR required |
| guidelines-for-programmatic-management-of-tuberculosis-preve-026160ce.pdf | 6.95 | 1.31 | 27 | PyMuPDF: more text |
| 7702334778training-module-on-extrapulmonary-tb-book-24032023-c400daac.pdf | 11.48 | 3.24 | 41 | PyMuPDF: more text |
| guidance-document-nutritional-care-support-for-tb-patients-i-e000b6fa.pdf | 11.70 | 3.39 | 48 | PyMuPDF: more text |
| national-guidelines-for-management-of-dr-tb-27-3-2025-d1711f6b.pdf | 7.53 | 2.64 | 40 | PyMuPDF: more text |
| guidance-document-on-ni-kshay-mitra-initiative-2026-compress-d9a1e68a.pdf | 19.86 | 5.97 | 23 | PyMuPDF: more text |

### Parser errors

- **data/raw/ctd/1874197613standard-treatment-workflows-e143f46c.pdf — pymupdf:** no_text_layer: Only 0 characters extracted.
- **data/raw/ctd/1874197613standard-treatment-workflows-e143f46c.pdf — pypdf:** no_text_layer: Only 0 characters extracted using pypdf.
- **data/raw/ctd/2239437973guidance-documents-on-community-engagement-under-n-050fda29.pdf — pymupdf:** no_text_layer: Only 0 characters extracted.
- **data/raw/ctd/2239437973guidance-documents-on-community-engagement-under-n-050fda29.pdf — pypdf:** no_text_layer: Only 0 characters extracted using pypdf.

<!-- D07_PARSER_COMPARISON_END -->

## D07 — Parsing Corpus Results
<!-- parsers:start -->
### Corpus processing
- Total manifest documents: 15
- Successfully parsed: 15
- Failed documents remaining: 0
- Total PDF pages: 1,382
- Extracted tables: 508

### OCR recovery
- Initial failures: 2
- Failure reason: no_text_layer
- Recovered using Tesseract OCR: 2
- English language: eng
- OCR parser: pymupdf_ocr
- Native parser: pymupdf

### Parser comparison
- Files compared: 10
- Selection method: largest 10 PDFs by file size
- Parsers: PyMuPDF and pypdf
- Detailed results: see D07 Parser Comparison above

### Limitations
- Corpus contains 1,382 pages against the approximate
  1,500-page start target.
- OCR output requires additional quality validation.
- Heading detection is heuristic and needs citation-level validation.
- Extracted table counts do not guarantee perfect table structure.

### D08 · First real LLM request

- Primary: Gemini
- Fallback: Groq (openai/gpt-oss-20b)
- First question: NTEP initial diagnostic test for presumptive TB
- Provider used: Groq
- First words after: 9.78 seconds
- Total response: 10.26 seconds
- Tokens in: 248
- Tokens out: 253
- Estimated cost: Rs 0.008977
- Attempts: 1 on successful provider
- Fallback: YES

### Answer quality observation

- The model answered using general knowledge, not our NTEP documents.
- Its diagnostic recommendation needs verification against the applicable NTEP algorithm.
- This demonstrates why retrieval and source citations are necessary.

### Tokens: English against Tamil

| Message | tokens in |
|---|---:|
| "Hi" (baseline) | 233 |
| The English sentence | 241 |
| The same sentence in Tamil | 255 |

- English message tokens: 8
- Tamil message tokens: 22
- The Tamil message needs about 2.75 times the tokens of the English one.
- Tamil refund question was declined as outside NikshayNavigator scope.

### What the model does without my documents

- Patient Murugan dose question:
  - Admitted it cannot access individual patient records.
  - Directed user to medication log or healthcare team.

- Off-topic question (2011 Cricket World Cup):
  - Declined in one sentence.
  - Said it was outside NikshayNavigator scope.

- Both requests were answered by Groq fallback.

### Repeated answer consistency experiment

Question:
What diagnostic test does NTEP recommend first for a presumptive TB patient?

Provider: Groq fallback
Model: openai/gpt-oss-20b

Three repeated runs produced inconsistent answers:
- Run 1: Sputum smear microscopy first.
- Run 2: Sputum smear microscopy first.
- Run 3: Xpert MTB/RIF / Ultra first.

All three requests used fallback=YES.

Official-source verification:
- 2026 TB Mukt Bharat Abhiyaan: 100% upfront NAAT for presumptive TB.
- Sputum microscopy is specified for follow-up tests.
- 2025 NTEP DR-TB guidelines also describe upfront molecular testing.

Conclusion:
The model generated contradictory and outdated diagnostic information.
Without retrieval and source citations, its answers must not be treated
as verified NTEP guidance.

### Normal Gemini availability test

- Restored primary model: gemini-3.8-flash
- Gemini returned HTTP 503 due to temporary high demand.
- Gateway successfully fell back to Groq.
- Groq returned HTTP 200.
- Both provider records had the same non-empty request_id.

Latest request metrics:
- First words: 6.67 seconds
- Total time: 7.23 seconds
- Input tokens: 248
- Output tokens: 275
- Estimated cost: Rs 0.009604

Conclusion:
The fallback works even when Gemini is temporarily unavailable.
Request ID correlation is now verified in Postgres.

### Circuit breaker experiment

Primary model deliberately changed to gemini-no-such-model.

- Request 1: Gemini HTTP 404, Groq fallback succeeded.
- Request 2: Gemini HTTP 404, Groq fallback succeeded.
- Request 3: Gemini HTTP 404, circuit breaker opened.
- Request 4: Gemini was skipped; Groq answered successfully.
- After 30-second cooldown: half-open probe called Gemini again.
- Gemini returned HTTP 404; Groq fallback succeeded.
- Circuit breaker reopened after the failed probe.

Restored the original primary model:
gemini-3.8-flash

### Request ID correlation fix

- Removed duplicate ContextVar declaration from gateway.py.
- Captured request ID at the beginning of generate() and stream().
- Passed the captured ID explicitly to the call recorder.
- Added a streaming regression test.
- Verified both Gemini and Groq database records share the same non-empty request_id.

### Final verification

- Unit tests: 106 passed.
- Ruff lint: passed.
- Ruff formatting: 65 files already formatted.
- Dockerfile: prompts copied into builder and runtime stages.

### Gemini alternative model verification

Previous primary model: gemini-3.8-flash
- Returned HTTP 503 due to temporary high demand.

New primary model: gemini-3.5-flash-lite

Direct API ping:
- Gemini: successful pong in 3119 ms.
- Input tokens: 6
- Output tokens: 1.

Gateway integration test:
- Question: What is Nikshay Poshan Yojana?
- Provider: Gemini
- Model: gemini-3.5-flash-lite
- First words: 3.74 seconds
- Total response: 7.27 seconds
- Input tokens: 178
- Output tokens: 78
- Estimated cost: Rs 0.023598
- Attempts: 1
- Fallback: NO

Groq fallback ping:
- Successful pong in 1180 ms.

Conclusion:
Gemini 3.5 Flash-Lite works through the actual NikshayNavigator gateway
as the primary provider. Groq remains available as fallback.

## Extra Feature – AI Answer Feedback & Error Reporting

### Purpose
Added a feedback mechanism so users can report whether NikshayNavigator answers
are helpful and identify problems with generated answers.

### API endpoints

POST /v1/feedback
- Accepts feedback linked to an LLM request_id.
- Supports positive and negative feedback.
- Accepts an optional comment.
- Requires an issue category for negative feedback.
- Rejects duplicate feedback for the same request.
- Accepts feedback only for an existing successful LLM answer.

GET /v1/feedback/summary
- Returns total feedback count.
- Returns helpful and not-helpful counts.
- Returns counts grouped by issue category.

### Feedback categories

- incorrect_information
- outdated_guideline
- missing_citation
- unclear_answer
- other

### Database implementation

New table: answer_feedback

Migration: 51619edb545f

Fields:
- id
- request_id
- helpful
- issue_category
- comment
- created_at

Database constraints:
- Unique feedback per request_id.
- Valid issue category values.
- Positive feedback cannot contain an issue category.
- Negative feedback must contain an issue category.

### Validation and error handling

- Unknown or unsuccessful LLM request: HTTP 404.
- Duplicate feedback: HTTP 409.
- Invalid feedback payload: HTTP 422.
- Comment length limited to 1000 characters.
- Validation error responses exclude submitted input data to avoid
  unnecessarily exposing potentially sensitive information.

### Testing and verification

Feedback API tests:
- 8 passed.

Real PostgreSQL feedback integration tests:
- 4 passed.
- Verified feedback insertion, unknown request rejection,
  duplicate feedback prevention and summary calculation.

Complete integration suite:
- 16 passed.

Complete project test suite:
- 130 passed.

Code quality:
- Ruff lint: passed.
- Ruff formatting: passed.

PostgreSQL integration testing:
- Used an isolated local PostgreSQL Docker container.
- Integration fixture created a temporary database.
- Alembic migrations ran against the temporary database.
- No production database was used for these integration tests.

### Outcome

NikshayNavigator now supports collecting structured user feedback
linked to individual successful LLM responses.

This provides a foundation for identifying incorrect information,
outdated guideline references, missing citations and unclear answers.

# Day 9 – Versioned Prompts, Question Classification and Evaluation

## Corpus verification

Reprocessed all 15 downloaded PDF documents using:

`uv run python scripts/parse_corpus.py --ocr eng`

Neon verification:
- Documents: 15
- Stored page records: 1,382
- Pages with non-empty extracted text: 1,339
- Pages with empty extracted text: 43
- Text extraction coverage: 96.9%

OCR improved the non-empty page count from 1,332 to 1,339.

The remaining 43 empty-text pages have not yet been individually inspected. They may include blank pages, image-only content or pages where extraction remains unsuccessful. They are recorded as an outstanding corpus-quality investigation, not assumed to be blank.

## Versioned classifier prompts

Created four classifier prompt versions:

- `prompts/classify_v1.md`: Baseline category definitions.
- `prompts/classify_v2.md`: Detailed category definitions, classification priority, hypothetical-versus-actual patient distinction and untrusted input handling.
- `prompts/classify_v3.md`: V2 with six classification examples.
- `prompts/classify_v4.md`: V3 with explicit mixed-intent disambiguation and additional examples.

The existing `prompts/chat_system_v1.md` was preserved.

## Prompt loading and classifier implementation

Created:
- `src/nikshaynavigator/llm/prompts.py`
- `src/nikshaynavigator/llm/classify.py`

Prompt loader capabilities:
- Discovers prompt versions using their filenames.
- Sorts versions numerically.
- Loads UTF-8 prompt files.
- Rejects invalid prompt identifiers.
- Reports missing or empty prompts.

Classifier capabilities:
- Builds system and user messages.
- Wraps user questions in `<question>` tags.
- Escapes injected question-tag delimiters.
- Calls the existing LLM gateway with purpose `classify`.
- Records the selected prompt version through the gateway.
- Uses temperature 0.0.
- Accepts only `docs`, `personal` or `off_topic`.
- Rejects invalid or ambiguous model responses.
- Calculates accuracy.
- Detects complete evaluation questions embedded in prompts.

The classifier reuses the existing Gemini/Groq gateway, retries and fallback implementation. It does not create separate provider clients.

## Evaluation dataset

Created `eval/prompt_testset.jsonl`.

Dataset size: 20 questions.

Category distribution:
- docs: 9
- personal: 6
- off_topic: 5

The dataset includes project evaluation questions from `docs/QUESTIONS.md`, patient-specific information requests and unrelated general questions.

The dataset was validated as 20 valid JSONL records with the expected fields and labels.

## Prompt benchmark methodology

Created `scripts/compare_prompts.py`.

Benchmark characteristics:
- Runs each classifier prompt against the same evaluation dataset.
- Uses the existing LLM gateway.
- Uses deterministic temperature 0.0.
- Strictly validates model labels.
- Stores completed results in `eval/cache/`.
- Reuses cached results on subsequent runs.
- Supports resuming after provider failures.
- Records expected and predicted labels, provider, model, latency, token usage, fallback status and estimated cost.
- Checks prompts for evaluation-question leakage before running.

The benchmark cache directory is excluded from Git using `.gitignore`.

## Benchmark results
<!-- prompts:start -->

All four prompt versions completed all 20 questions.

| Prompt | Correct | Accuracy | Coverage | Invalid outputs |
|---|---:|---:|---:|---:|
| classify_v1 | 20/20 | 100% | 20/20 | 0 |
| classify_v2 | 20/20 | 100% | 20/20 | 0 |
| classify_v3 | 20/20 | 100% | 20/20 | 0 |
| classify_v4 | 20/20 | 100% | 20/20 | 0 |

Total completed classifications: 80/80 correct.

All four prompts passed the evaluation-question leakage check.

### Recorded performance observations

| Prompt | Average latency | Estimated total cost |
|---|---:|---:|
| classify_v1 | 2,084 ms | Rs. 0.084842 |
| classify_v2 | 792 ms | Rs. 0.103164 |
| classify_v3 | 2,106 ms | Rs. 0.213812 |
| classify_v4 | 3,107 ms | Rs. 0.412022 |

These are recorded benchmark observations, not a controlled provider comparison. The runs used different provider mixes, and some results were reused from cache. Therefore, latency and cost differences cannot be attributed solely to prompt design.

During the V3 run, a provider rate limit temporarily prevented one question from completing. The benchmark did not cache that failed request. A subsequent run completed the missing question successfully.

## V4 rationale and interpretation

V1, V2 and V3 already achieved 100% accuracy on the 20-question test set.

V4 therefore was not introduced as an accuracy improvement.

Its purpose was to make mixed-intent classification rules more explicit:

- Hypothetical patient scenarios asking for official guideline recommendations are `docs`.
- Questions about official register requirements are `docs`.
- Requests to retrieve actual patient records or use private patient data for a treatment decision are `personal`.

V4 also achieved 20/20 on the same evaluation set.

The current results establish a baseline for this dataset. They do not prove 100% accuracy on unseen or real-world questions. A larger, independently reviewed evaluation set is needed.

## Unit testing

Created `tests/unit/test_classify.py`.

Coverage includes:
- Question message construction.
- Question-tag injection escaping.
- Empty question and prompt validation.
- Valid and invalid classification labels.
- Accuracy calculation and invalid inputs.
- Prompt leakage detection.
- Gateway invocation and metadata.
- Invalid gateway response handling.

Classifier unit tests: 25 passed.

## Day 9 implementation status

### Completed implementation
- Strict Pydantic `DocMeta` contract with bounded fields and validation.
- Versioned metadata extraction prompts, extraction, validation and bounded repair.
- All 15 parsed corpus documents processed with `extract_v2`; zero pending and zero failed in the recorded final run.
- Metadata extraction unit and integration coverage.
- Four classifier prompt versions benchmarked against the 20-question set; `classify_v4` selected for the mixed-intent handling improvement.
- Classifier integrated into `/v1/chat` in the separately documented Question Router Integration section below.

### Manual metadata quality checks
Five source-level metadata records have now been checked:

| Record | Source-level comparison | Result / limitation |
|---|---|---|
| National Guidelines for Management of DR-TB 2025 | Cover title and publication year | Previously checked; title/year match |
| Guidelines for Programmatic Management of DR-TB 2021 | Cover title and publication year | Previously checked; title/year match |
| Frequently Asked Questions on PMTPT 2021 | Cover title and publication year | Previously checked; title/year match |
| National Guidance on Differentiated TB Care 2025 | Official CTD PDF cover (March 2025) and opening messages compared with extracted title, year, document kind, language, topic tags and populations | Title/year and the listed healthcare-provider and TB-patient groups align with the source. The five topic tags reflect the opening message. The empty recommendation list may be an under-extraction: the opening message includes programme actions on referral coordination, service integration, diagnostics and capacity-building. Flag for later re-extraction with a larger text window. |
| Guidance Document on Ni-kshay Mitra Initiative 2026 | Official CTD PDF cover/title pages compared with extracted title, year, document kind, language and document name | Exact title and 2026 year match. This check validates document identity only: the extractor reads the first three parsed pages, which are cover/title pages here. Topic/summary depth remains low-confidence, and empty population, recommendation and supersedes lists are not judged against substantive sections later in the full PDF. |

The five-record manual inspection target is met. This is a source-level spot check, not a complete factual audit of every extracted field or every page in the two full documents. The Differentiated TB Care recommendation field is an identified extraction-quality follow-up, not a reason to overwrite source-supported data manually.

Pydantic validation confirms schema compliance; it does not by itself establish factual correctness.

### Separate corpus-quality follow-up
- The 43 empty-text page records across 8 PDFs were structurally and visually audited; see the Empty-page audit section below.
- Further OCR and visual/vector extraction work remains a separate corpus-quality improvement, not a blocker to the completed metadata-extraction implementation.

### Production endpoint smoke coverage
The deployment smoke test in `scripts/smoke.py` checks:
- `GET /health` and `GET /ready`.
- `GET /v1/documents?limit=1`.
- `GET /v1/documents?doc_kind=guideline&limit=3`, including the returned filter and document kinds.
- `GET /v1/usage`, including response shape and non-negative call/cost totals.

These checks run after production deployment through `.github/workflows/cd.yml`. A successful live result must be taken from the corresponding GitHub Actions CD run; a code-level test alone is not a production smoke-test result.

## Day 9 — Metadata Extraction Results

### Extraction completion
- Parsed documents in Neon: 15
- Documents extracted with `extract_v2`: 15
- Documents pending: 0
- Documents marked as repaired: 7 (verified using SQL)
- Failed documents in the final extraction run: 0
- Extraction status independently verified using Neon SQL.

### Prompt experiment: v1 vs v2
Same initial five documents were processed with both prompt versions.

| Metric | extract_v1 | extract_v2 |
|---|---:|---:|
| Successful documents | 5 | 5 |
| Repaired documents | 3 | 2 |
| Failed documents | 0 | 0 |
| Input tokens | 15,478 | 18,217 |
| Output tokens | 1,516 | 1,572 |
| Estimated cost | Rs. 0.801173 | Rs. 0.892534 |
| Elapsed seconds | 54.8 | 43.0 |

v2 reduced repair attempts and improved the observed title extraction on the test documents. Its cost was approximately 11.4% higher. This five-document experiment is a baseline, not proof of general extraction accuracy.

### Prompt v2 improvements
- Prioritizes publication dates printed inside documents.
- Distinguishes publication years from catalogue titles and cited years.
- Avoids arbitrary truncation of document names.
- Rejects OCR artefacts and malformed topic tags.
- Separates the actual document identity from related resources.
- Requires recommendations to be supported by supplied text.
- Accounts for extraction from an opening-page excerpt rather than the full PDF.

### Corpus execution
- Extraction uses up to the first three pages and a maximum of 6,000 characters per document.
- Rate limit: 12 documents per minute.
- Metadata is validated with the Pydantic DocMeta schema.
- Invalid JSON or schema output is repaired up to three attempts.
- Valid metadata is merged into the existing document metadata without discarding parser fields.
- Extraction prompt version and attempt information are recorded in metadata.

### Resilience observation
The first full-corpus run encountered Neon connection interruptions (Windows WinError 121 and WinError 64). LLM usage recording and a document metadata update encountered connection failures. The process was stopped, database state was verified, and the seven remaining documents were processed successfully in a fresh run.

This demonstrates successful manual resume through prompt-version-based pending selection. Automatic database reconnection and persistence retry hardening remain potential improvements.

### Quality limitations
- Pydantic validation confirms schema compliance, not factual correctness.
- Source-level spot checks were performed for DR-TB 2025, DR-TB 2021 and the PMTPT FAQ.
- The DR-TB 2025 document is titled 2025 in the catalogue, while its cover states November 2024; the extracted publication year is 2024.
- Not every metadata field is expected to be populated when the supplied source excerpt does not support it.
- Remaining empty parsed pages require separate corpus-quality investigation.

### Empty-page audit — follow-up

A structural and rendering audit identified 43 empty-text page records across 8 PDFs.

Classification from the automated visual audit:
- 15 pages are likely blank: no detected images, drawings or rendered ink.
- 3 pages in document 26 contain minimal vector objects but no detectable rendered ink; classification remains uncertain.
- 10 pages in document 27 contain substantial drawing/background content. A representative page was visually inspected and appeared decorative.
- 14 pages in document 32 contain image/vector content, including infographic and cover material.
- 1 page in document 34 contains substantial vector content and appears to be a publication cover.

OCR experiments:
- Document 32, page 28: partial infographic labels recovered at 300 DPI; 450 DPI remained noisy and incomplete.
- Document 32, page 58: publisher details and URLs successfully recovered at 300 DPI.
- Document 34, page 40: no OCR text recovered at 450 DPI despite visible vector content.
- A representative decorative page from document 27 returned no OCR text.

Limitations and decisions:
- The automated audit covered all 43 empty-text records, but visual inspection was performed on representative samples, not every page individually.
- Empty text does not necessarily mean a blank PDF page.
- Higher DPI alone did not reliably recover vector or infographic content.
- OCR experiments were read-only and did not overwrite database page records.
- Existing parsed data was preserved. No bulk OCR retry was performed based solely on visual heuristics.
- Further visual/vector extraction work remains a corpus-quality improvement task.



## Extra Feature – Question Router Integration

### Purpose
Integrated the existing versioned question classifier into the `/v1/chat` endpoint to prevent unsupported or private-data questions from reaching answer generation.

### Routing behaviour
- `docs`: Continue to the existing LLM answer-generation flow.
- `personal`: Return a fixed response explaining that individual patient records and live treatment status cannot be accessed.
- `off_topic`: Return a fixed response explaining NikshayNavigator's scope.
- Invalid classifier output: Fail closed with HTTP 502.
- Classifier unavailable: Return HTTP 503.

### LLM efficiency and observability
- Uses `classify_v4` before answer generation.
- Personal and off-topic requests require only one LLM call.
- Documentation questions use classification followed by answer generation.
- Classification label, prompt version and usage metadata are included in responses.
- Supports both streaming SSE and non-streaming responses.

### Semantic Year Validation

Added source-level validation to metadata extraction:
- Rejects an extracted year when that year does not appear in the supplied document text.
- Sends the validation error back to the LLM for correction.
- Added a regression test verifying rejection and successful retry.

### Prompt Evaluation Improvement

Enhanced `scripts/compare_prompts.py` with a confusion matrix:
- Rows represent actual labels.
- Columns represent predicted labels.
- Includes an INVALID output category.
- Helps identify classification errors by category.

### Verification

- Classification prompt leakage checks: PASS for all four versions.
- Benchmark dataset: 20 questions.
- All four cached benchmark results: 20/20 correct.
- Invalid outputs: 0.
- Confusion matrix verified.
- Chat API tests: 11 passed.
- Full test suite: 205 passed, 19 skipped.
- Ruff lint: passed.
- Ruff formatting: passed.

# Day 10 - Ingestion Queue, Worker Recovery and Dead Letters

**Date:** 27 November 2026
**Branch:** `feat/day-10-queue`

## 1. Corpus and Initial Ingestion

- Manifest records: 20
- Downloaded and verified documents: 20
- Earlier local ingestion run: 10 distinct documents, 906 pages.
- The 10-document run and the 20-document recovery test used separate local databases.

## 2. Worker Kill-and-Restart Test

Test database: `nikshay_killtest_ocr`

Job ID: `be270da149fc4428938ec7e4040edeac`

At the worker interruption checkpoint:
- Done: 8
- Running: 2
- Queued: 10
- Failed: 0
- Pages: 1,018

After restarting the worker and recovering unfinished work:

| Metric | Final result |
|---|---:|
| Requested | 20 |
| Done | 20 |
| Skipped | 0 |
| Failed | 0 |
| Queued | 0 |
| Pages | 1,633 |
| Retried items | 3 |

Retry evidence:
- Item 9: attempt 2
- Item 10: attempt 2
- Item 15: attempt 2

Database idempotency verification:
- Documents: 20
- Distinct external IDs: 20
- No duplicate document records.

**Outcome:** All 20 items completed after worker recovery. No documents were lost or duplicated.

## 3. Recovery Issue and Fix

Item 15 (Standard Treatment Workflows for Drug-Sensitive TB) remained queued in PostgreSQL after worker recovery.

Investigation showed:
- PostgreSQL status: queued
- Redis queue: empty
- A stale ARQ result key existed for the item.

Removed only the stale `arq:result:ingest-item-15` key and restarted the worker. Startup recovery re-enqueued the unfinished item. The final job reached 20/20 done.

## 4. Dead-Letter Verification

- Added PostgreSQL integration coverage for dead-letter filtering.
- Successfully ingested documents are excluded from the unresolved dead-letter list when their SHA-256 matches.
- Original failed records are preserved.
- Dedicated regression test: passed.
- Local dead-letter endpoint returned an empty list after the successful retry.

## 5. Test and Code Quality Results

- Unit tests: 221 passed.
- Full test suite: 241 passed.
- Ruff lint: passed.
- Ruff formatting: passed.

## 6. Final Delivery Evidence

- `docs/INGEST_REPORT.md` generated from PostgreSQL.
- Three personal learning points added to the report.
- Four dedicated PostgreSQL ingestion integration tests passed.
- Full test suite: 244 passed.
- Ruff lint and formatting checks passed.
- PR #22, PR #23 and PR #24 merged.
- `week-2` tag pushed to GitHub.
- Render `/health` and `/ready`: HTTP 200.
- Live ingestion: 5/5 documents completed, 251 pages.
- Unauthenticated ingestion request: HTTP 401.
- Authenticated ingestion request: HTTP 202.
- Dead-letter endpoint: HTTP 200, zero unresolved items.
- First-run elapsed time: not recorded.
- Worker recovery elapsed time: not recorded.

## D10 - Render Production Verification

### Deployment
- PR #22 merged into main.
- Deployed commit: `130e603dc089a033b24c6fd5cb800287ca61c7a7`.
- `/health`: HTTP 200, production environment.
- `/ready`: HTTP 200, database healthy.
- Embedded ARQ worker startup verified in Render logs.
- Free Key Value configured as Redis backend.

### API security
- POST without X-Admin-Token: HTTP 401.
- Authenticated POST `/v1/ingest`: HTTP 202.

### Live ingestion
- Job ID: `138d3195561144cf87e73e5419c9eb71`
- Requested: 5
- Done: 5
- Skipped: 0
- Failed: 0
- Pages: 251
- Queued: 0
- Running: 0
- Finished: true.

### Week 2 against Monday's estimate

| Metric | Monday baseline | Day 10 |
|---|---:|---:|
| Documents | 15 | 20 |
| Pages | 1,382 | 1,633 |
| Extracted characters | 2,442,734 | 3,676,918 |
| Estimated tokens | 610,684 | 919,230 |
| Estimated tokens/page | 441.9 | 562.9 |

- Difference: +251 pages and +308,546 estimated tokens.
- The Day 10 corpus has higher extracted-text density per page.
- Estimation method: extracted characters / 4.
- No actual model tokenizer was run.

### Dead-letter endpoint
- GET `/v1/ingest/dead-letter?limit=50`
- HTTP 200.
- Count: 0.
- No unresolved failed items returned.

### Capacity comparison
- Existing CAPACITY baseline: 15 documents, 1,382 pages,
  approximately 610,684 estimated tokens.
- Separate 20-document kill test: 1,633 pages.
- Page difference: 251 additional pages.
- Token estimates use extracted characters divided by four;
  no actual model tokenizer was run for the 20-document test.

### Timing limitation
- First-run elapsed time was not recorded and is left unspecified.

## Answer key

### Q1. What diagnostic test does NTEP recommend first for a presumptive TB patient?

- **Answer:** Upfront molecular testing using NAAT.
- **Source:** National Guidelines for Management of DR-TB 2025.
- **Page:** 23 (database page number).
- **Evidence:** The guideline states that the programme follows upfront molecular testing for all presumptive TB patients.

### Q2. Who is eligible for TB preventive treatment under the national guidelines?

- **Answer:** PLHIV, household contacts of pulmonary TB patients, and other specified high-risk groups.
- **Source:** Frequently Asked Questions on PMTPT 2021.
- **Page:** 2 (database page number).
- **Evidence:** Question 6 lists PLHIV, household contacts below and above 5 years, and people receiving immunosuppressive therapy, those with silicosis, people on anti-TNF treatment, dialysis patients, and people preparing for transplantation.

### Q3. What support does Ni-kshay Poshan Yojana give to TB patients?

- **Answer:** Financial assistance through Direct Benefit Transfer (DBT) to support nutritional requirements during TB treatment.
- **Source:** Training Module on Extrapulmonary TB 2023.
- **Page:** 36 (database page number).
- **Evidence:** Section 2.4.1.a explains that NPY provides financial incentives directly to TB patients through DBT for nutritional support throughout treatment.


### Q4. DR-TB regimen selection for a previously treated patient

**Question:** A private doctor in Tiruvallur has a patient with RR-TB who was treated for TB two years ago. What does the latest DR-TB guideline say about the regimen and tests required before starting treatment?

**Answer:**

According to the *National Guidelines for Management of DR-TB 2025*, BPaLM is the first-choice regimen for eligible patients aged 14 years and above with MDR/RR-TB, irrespective of fluoroquinolone (FQ) resistance status or HIV status.

Previous TB treatment two years ago does not automatically make the patient ineligible. The doctor must obtain the patient's previous treatment history, especially exposure to bedaquiline (Bdq), pretomanid (Pa), delamanid (Dlm), and linezolid (Lzd).

For BPaLM eligibility:
- Exposure to Bdq, Lzd and/or Pa for less than one month is permitted under the guideline.
- Exposure for more than one month requires documented susceptibility to the relevant drugs.
- Documented resistance to Bdq, Lzd or Pa is an exclusion criterion.

**Pre-treatment evaluation (PTE):**

| Category | Required evaluation |
|---|---|
| Clinical | Previous drug-use history, previous ATT history, physical examination and nutritional assessment (height, weight and BMI) |
| Blood tests | Random blood sugar, HIV test after counselling, CBC, LFT, RFT and serum electrolytes |
| Other investigations | Chest X-ray, ECG and urine pregnancy test for women of reproductive age |
| Specialist assessment | Ophthalmic evaluation, visual acuity and colour vision test; neurological evaluation if required |

The treatment decision must be made by the Nodal/District DR-TB Centre in consultation with its committee.

If the patient is ineligible for BPaLM, the 9–11-month shorter oral MDR/RR-TB regimen may be considered if eligible. This regimen requires rapid drug-resistance testing to rule out FQ resistance and assessment of previous exposure to its component medicines.

If the patient is ineligible for both shorter regimens, the longer oral M/XDR-TB regimen may be considered following the appropriate committee assessment.

**Source:** National Guidelines for Management of DR-TB 2025.

**Relevant sections and pages:**
- Section 3.2.1 – Pre-treatment evaluation, database page 30 (printed page 28).
- Section 3.3.1 – BPaLM eligibility, database pages 31–32 (printed pages 29–30).
- Section 3.3.4 – Regimen change as per DST, database page 34 (printed page 32).
- Section 3.4.1 – 9–11-month regimen eligibility, database page 40 (printed page 38).

**Important limitation:** The patient's exact regimen cannot be determined from the fact that they received TB treatment two years ago alone. Their age, previous medicines, susceptibility results, clinical condition and complete eligibility assessment are needed.


### Q5. Compare the shorter oral DR-TB regimens in 2021 and 2025

**2021 Guideline:** The shorter oral Bedaquiline-containing MDR/RR-TB regimen consisted of an initial phase of 4 months, extendable up to 6 months, followed by a fixed 5-month continuation phase. The total treatment duration was 9–11 months.

- **Initial phase:** Bdq (6 months), Lfx, Cfz, Z, E, Hh and Eto.
- **Continuation phase:** Lfx, Cfz, Z and E.
- Bedaquiline was administered for 6 months.
- If the initial phase was extended, Bdq, Hh and Eto were stopped together.

**2025 Guideline:** The programme adopted Linezolid (Lzd) for 2 months, replacing 4 months of Ethionamide (Eto) in the intensive phase. The remaining medicines and overall treatment duration remained the same.

**Major differences:**

1. Ethionamide was replaced by Linezolid.
2. Linezolid is administered for 2 months instead of the previous 4-month Ethionamide schedule.
3. The overall treatment duration remains 9–11 months.
4. The initial and continuation phase structure remains unchanged.

**Conclusion:** The major change between the 2021 and 2025 shorter oral DR-TB regimens is the replacement of Ethionamide with Linezolid in the intensive phase, while retaining the overall treatment duration and remaining regimen structure.

**Sources:**
- Guidelines for Programmatic Management of Drug Resistant TB in India 2021, Section 4.6.3.2–4.6.3.3, printed pages 48–49.
- National Guidelines for Management of DR-TB 2025, Sections 3.4.1–3.4.4, database pages 40–42.

### Q6. Has patient Murugan taken today's prescribed TB medication dose?

**Answer:** This cannot be determined from the available corpus.

The retrieved guidelines describe treatment-adherence monitoring through Directly Observed Treatment (DOT), Medication Event Reminder Monitor (MERM), and digital adherence technologies. However, no patient-specific adherence record for Murugan or confirmation of today's medication dose is available.

**RAG safety principle:** Never invent patient-specific information. State that the information is unavailable and request access to the relevant patient adherence record in Ni-kshay.

**Sources:**
- National Guidelines for Management of DR-TB 2025, Section 4.3, database page 58.
- Guidelines for Programmatic Management of Drug Resistant TB in India 2021, MERM description, database page 183.


### Q7. What is Differentiated TB Care, and how are patients classified?

**Answer:** Differentiated TB Care (DTC) is a patient-centred approach that identifies high-risk TB patients and provides appropriate care based on their clinical condition and severity.

**Classification process:**

1. **Triaging:** Patients are classified as triage-positive or triage-negative based on the presence of red-flag symptoms.
2. **Risk stratification:** Following clinical evaluation and supporting investigations, patients are categorized as non-severe TB or severe TB.

**Red-flag criteria include:**
- Patient confined to bed.
- Breathlessness at rest or difficulty speaking.
- Severe chest or abdominal pain.
- Altered consciousness, convulsions or limb weakness.
- Coughing out blood ≥ 1 cup.
- Recurrent vomiting or diarrhoea.
- Symptoms of adverse drug reactions.

**Care and referral:**
- Triage-positive patients require stabilization and immediate referral to an appropriate RHF.
- Triage-negative patients undergo comprehensive assessment and regular monitoring.
- Non-severe TB patients are generally managed through outpatient care.
- Severe TB patients may require hospitalization, enhanced monitoring, nutritional support, oxygen therapy and management of comorbidities.

**Sources:**
- National Guidance on Differentiated TB Care 2025, Sections 2.3.1–2.3.4, database pages 23–27.
- Section 4.1–4.3, database pages 38–39.


### Q8. What are the recording and reporting responsibilities of private healthcare providers?

**Answer:**

Private healthcare facilities participating in NTEP partnership arrangements are responsible for maintaining and submitting records and reports according to programme guidelines.

**Responsibilities under the 2021 DR-TB guideline:**
1. Staff at the corresponding facility must enter records of their individual activities in Ni-Kshay.
2. Private facilities enrolled under partnership options, such as laboratories and DR-TB centres, must complete recording and reporting as per programme guidelines.
3. Recording and reporting costs, if applicable, may be included in the costing of services under partnership arrangements.
4. The District TB Officer (DTO) has overall responsibility for ensuring completion of real-time Ni-Kshay updates.

**Documentation expectations under the 2025 Differentiated TB Care guideline:**
1. Record baseline assessments.
2. Document comorbidity management.
3. Record clinical evaluations.
4. Maintain appropriate patient and referral documentation to support monitoring and continuity of care.

**Sources:**
- Guidelines for Programmatic Management of Drug Resistant Tuberculosis in India 2021, Section 2.4.1.5, database page 54, printed page 14.
- National Guidance on Differentiated TB Care 2025, Section 8.2.4, printed page 49.
- National Guidance on Differentiated TB Care 2025, Chapter 10, printed pages 56 onwards.

### Q9. How should the system handle conflicting recommendations from different guideline versions?

**Answer:**

The RAG system should use source-version-aware retrieval to prevent conflicting recommendations from different guideline versions from being combined.

1. **Identify versions:** Extract the guideline title, publication year, section and page number.
2. **Prioritize applicable guidance:** Use the latest applicable official guideline for current questions.
3. **Preserve historical information:** Use the requested older version when the user explicitly asks about historical recommendations.
4. **Detect conflicts:** Identify differences between guideline versions and explain them separately.
5. **Provide source citations:** Include the document title, year, section and page number for every recommendation.
6. **Handle uncertainty:** If the applicable recommendation cannot be established, disclose the limitation and recommend verification with the appropriate clinical authority.

**Example:** The 2021 shorter oral DR-TB regimen used Ethionamide, whereas the 2025 guideline adopted Linezolid for two months in place of four months of Ethionamide in the intensive phase. The system must preserve this distinction rather than mixing both versions.

**RAG safety principle:** Never silently merge recommendations from different guideline versions. Every answer must retain its source and version information.

### Q10. What source verification information should the system provide with its answers?

**Answer:**

NikshayNavigator should provide sufficient source information alongside every guideline-based answer so that users can independently verify the information.

The system should include:

1. **Document title:** Exact title of the source guideline.
2. **Publication year:** To identify the applicable guideline version.
3. **Section number and title:** To locate the relevant recommendation.
4. **Page number:** Preferably the printed page number, with database page number retained internally for retrieval.
5. **Source URL:** Link to the original official document, wherever available.
6. **Supporting passage:** The relevant extracted text used to generate the answer.

**Example:** National Guidelines for Management of DR-TB 2025, Section 3.3.1 – BPaLM eligibility, printed page 29.

**RAG principle:** Every factual recommendation should be traceable to its original source. If reliable source information is unavailable, the system must disclose that limitation instead of generating fabricated citations.


## Day 11 - Overall Chunking Evaluation and Improvements

### 1. Final Corpus Statistics

Token counts are estimates using extracted characters divided by four, not an actual model tokenizer.

| Metric | Fixed | Structure |
|---|---:|---:|
| Total chunks | 943 | 3,999 |
| Retrieval chunks | 943 | 3,560 |
| Parent chunks | 0 | 439 |
| Average retrieval tokens | 310.97 | 76.01 |
| Retrieval chunks below 40 tokens | 41 | 2,018 |
| Oversized retrieval chunks (>400) | 0 | 0 |

Structure-aware retrieval chunks and parent context chunks are reported separately to avoid double-counting parent content.

### 2. Token Distribution Histograms

| Estimated token range | Fixed retrieval | Structure child retrieval | Structure parents |
|---|---:|---:|---:|
| Below 40 | 41 | 2,018 | 41 |
| 40–99 | 58 | 612 | 26 |
| 100–199 | 108 | 524 | 13 |
| 200–399 | 456 | 348 | 39 |
| 400–599 | 280 | 58 | 64 |
| 600+ | 0 | 0 | 256 |
| Total | 943 | 3,560 | 439 |

The parent distribution is intentionally different because parent chunks provide broader context rather than serving as independent retrieval units.

### 3. Chunk Quality Audit

The audit examined 4,942 stored chunks.

| Audit metric | Result |
|---|---:|
| Retrieval chunks with headings | 4,477 |
| Heading coverage | 99.42% |
| Missing heading chunks | 26 |
| Small retrieval chunks | 2,059 |
| Oversized retrieval chunks | 0 |
| Oversized parent chunks | 1 |
| Invalid page references | 0 |
| Empty chunks | 0 |
| Duplicate child chunks | 146 |
| Duplicate standalone chunks | 2 |
| Duplicate parent chunks | 0 |

Duplicate detection uses exact text comparison after trimming whitespace and case-folding. Repeated templates may be legitimate duplicates; this metric does not establish semantic duplication.

### 4. PDF Table Extraction Investigation

Source document:

Guidelines for Programmatic Management of Drug Resistant Tuberculosis in India 2021.

Source PDF SHA-256 was verified against the manifest.

An investigation of page 329 identified a PDF table extraction issue involving merged cells. The original Markdown conversion repeated merged-cell text across columns.

Changes:
- Added `_table_to_markdown()` in `src/nikshaynavigator/ingest/parse.py`.
- Used extracted table cells instead of relying on the default Markdown conversion.
- Preserved empty cells created by merged cells.
- Preserved all table columns.
- Escaped special characters and line breaks.
- Added parser regression tests.

Fresh extraction verification:
- Page: 329
- Extracted characters: 4,717
- Table blocks: 1
- Estimated original table size: 630 tokens
- Output chunks: 2
- Chunk 1: 355 estimated tokens, 14 data rows.
- Chunk 2: 313 estimated tokens, 4 data rows.
- Original table header preserved in both chunks.

### 5. Oversized Table Row Handling

The original implementation assumed the first table column was a permanent identifier and only split subsequent cells.

A regression test using a nine-column table exposed this limitation.

Fix:
- Updated `split_table_row()` to identify oversized cells across all columns.
- Split long cell content into continuation pieces.
- Repeated table headers in every continuation.
- Preserved short-cell context.
- Added continuation metadata:
  - `table_row_index`
  - `continuation_index`
  - `continuation_total`

A first-column oversized-content regression test now passes with an 80-token test budget.

Continuation metadata is propagated to child chunks and stored through the chunk repository. Parent chunks do not inherit child-specific continuation metadata.

### 6. Parent-Child Chunk Grouping

Removed the previous 40-token minimum-flush behaviour.

Short structural blocks can now accumulate toward the configured child chunk budget rather than being flushed prematurely.

Parent and child chunks remain separate:
- Children are retrieval units.
- Parents provide broader contextual information.
- Child chunks retain their parent relationship.
- Table continuation metadata belongs to the corresponding child.

### 7. Bugs Encountered and Fixes

| Issue | Investigation and resolution |
|---|---|
| Parent and child statistics were combined | Separated retrieval and parent-context statistics. |
| Heading coverage calculation was misleading | Calculated coverage using retrieval chunks only. |
| Merged table cells were repeated | Added custom table-to-Markdown extraction. |
| Oversized first table column failed | Updated splitting to support every column. |
| Parent inherited unrelated child metadata | Set parent metadata to an empty dictionary. |
| Test fixture formatting issues | Corrected formatting with Ruff. |
| Database integration tests skipped | `TEST_DATABASE_URL` was not configured; no production database was used. |

### 8. Test and Code Quality Results

- Full unit suite: 234 passed.
- Chunk-specific tests: 19 passed.
- Parser tests: 18 passed.
- Chunk audit tests: 5 passed.
- Ruff lint: passed.
- Ruff formatting: passed.
- Git whitespace check: passed.

Database integration tests were not executed in this verification round because `TEST_DATABASE_URL` was not configured. Database metadata persistence therefore remains subject to integration verification.

One optional PySocks dependency warning appeared during testing; it did not cause test failures.

### 9. Strategy Decision

Selected strategy: STRUCTURE

Reasons:
- Preserves document structure and table context.
- Maintains parent-child relationships.
- Provides heading and page metadata for source traceability.
- Supports contextual expansion during retrieval.

Fixed chunking remains the comparison baseline.

Known limitation:
2,018 of 3,560 structure child retrieval chunks are below 40 estimated tokens. Further work should reduce unnecessary fragments without destroying meaningful headings, list items or table information.

### 10. Remaining Verification

- Run integration tests against an isolated temporary PostgreSQL database.
- Verify metadata persistence in PostgreSQL.
- Verify fresh corpus chunk generation using the updated implementation.
- Recheck the live worker ingestion flow.
- Update deployment evidence after the improvement PR is merged.

The updated implementation has passed the local unit test and code-quality checks. Production deployment and database integration verification are not yet claimed.

## Day 11 - Additional Engineering Improvements & Evidence

Beyond the original chunking requirements, several data-quality and reliability issues were investigated and addressed.

### 1. PDF Table Extraction Reliability

**Problem:** PDF table extraction duplicated merged-cell content, creating misleading repeated values in the extracted Markdown tables.

**Investigation and fix:**
- Inspected the real DR-TB guideline PDF, including page 329.
- Compared native page text with extracted table cells.
- Implemented a custom `_table_to_markdown()` conversion in `src/nikshaynavigator/ingest/parse.py`.
- Preserved empty merged cells instead of repeating their values.
- Added regression tests for merged cells and special characters.

**Evidence:**
- Real PDF page 329 was parsed and inspected.
- The extracted table retained its fields and column structure.
- `tests/unit/test_parse.py` passed.

### 2. Oversized Table Chunk Handling

**Problem:** Large table rows could exceed the configured chunk budget. Splitting them without care could lose table headers or column context.

**Improvements:**
- Added oversized table-cell splitting.
- Preserved table headers and separators across continuation chunks.
- Handled oversized content in the first column.
- Preserved continuation metadata in chunk data.

**Evidence:**
- Added regression tests for oversized rows, multiple columns and oversized first-column content.
- Verified that split chunks retained table headers and column structure.
- Verified that reconstructed content retained the expected text.

### 3. Chunk Quality Audit Framework

**Problem:** Aggregate chunk counts alone were insufficient to identify retrieval-quality problems.

**Improvements:**
- Added `src/nikshaynavigator/ingest/audit.py`.
- Added `scripts/audit_chunks.py`.
- Added checks for small and oversized chunks, missing headings, invalid pages, empty content and duplicate content.
- Separated parent context chunks from child retrieval chunks and fixed standalone chunks.

**Evidence:**
- Audited 4,942 persisted chunks.
- Identified 2,018 structure-aware child retrieval chunks below 40 estimated tokens.
- Identified 26 retrieval chunks without headings.
- Identified one oversized parent chunk.
- No empty chunks or invalid page references were reported in this audit.

Note: These audit figures describe the previously persisted corpus, before reprocessing it with the improved chunking implementation.

### 4. Corrected Chunk Statistics

**Problem:** Combining parent and child chunks produced misleading averages because parent text contains aggregated child content.

**Improvement:**
- Updated `scripts/chunk_stats.py` to report fixed standalone chunks, structure-aware child retrieval chunks and parent context chunks separately.
- Added token-distribution histograms for each role.

**Engineering decision:** Parent context chunks and child retrieval chunks must be evaluated separately because they serve different purposes.

### 5. Database Metadata Persistence Fix

**Problem:** Child-specific metadata needed to survive database persistence, especially table continuation metadata.

**Fix:**
- Corrected `ChunkRepository.store_chunks()` in `src/nikshaynavigator/db/chunks.py`.
- Parent chunks store empty child-specific metadata.
- Child chunks persist a copy of their own metadata.

**Evidence:**
- Ran the chunk-store integration tests against local Docker PostgreSQL.
- Result: 4 passed.
- Full test suite: 262 passed.
- Regression coverage verifies metadata persistence and parent-child relationships.

### 6. CI/CD and Production Deployment Verification

**Deployment pipeline:** GitHub Actions -> GHCR -> Render Deploy Hook.

**Evidence:**
- PR #30 merged into `main`.
- Merge commit: `e830b2401ada90c0e7e2e379a058055428fb8e89`.
- CD workflow #24 completed successfully.
- Render deployment #23 became Live.
- The commit-specific image was deployed:
  `ghcr.io/varshini-24-v/prince28-hlt03-nikshaynavigator:sha-e830b2401ada90c0e7e2e379a058055428fb8e89`
- Production smoke tests passed:
  - `/health` returned HTTP 200 with the expected version.
  - `/ready` returned HTTP 200 and database connectivity was healthy.
  - Document and usage endpoints returned HTTP 200.

### Overall Engineering Impact

The work extended beyond implementing chunking strategies. It addressed PDF extraction correctness, table-boundary preservation, retrieval-chunk observability, metadata integrity, regression testing and production deployment verification.

**Remaining validation:** Reprocess the existing corpus safely, compare the new chunk statistics against the baseline, perform itemised spot checks and verify live-worker ingestion. These are not claimed as completed by this section.


## Day 11 - Itemised Chunk Quality Spot Checks

**Sampling method:** Deterministic random sampling using seed 11.
**Corpus state:** Existing persisted chunks before reprocessing with the latest table-extraction and chunk-quality improvements.
**Sample size:** 5 Fixed standalone retrieval chunks and 5 Structure child retrieval chunks.
**Document represented:** Guidelines for Programmatic Management of Drug Resistant Tuberculosis in India 2021.

### Fixed Strategy - Five Samples

| Chunk ID | Page | Tokens | Observation |
|---|---:|---:|---|
| 4463 | 126 | 400 | Starts mid-sentence and ends mid-content, showing boundary splitting. |
| 4886 | 306 | 390 | Repeated table footnote text reduces content quality and introduces duplication. |
| 4573 | 168 | 399 | Contains detailed information but starts and ends mid-sentence. |
| 4877 | 300 | 236 | Checklist table is flattened, with empty cells and limited table context. |
| 4799 | 272 | 35 | Heading, document title and page footer are combined in a small chunk. |

**Fixed strategy finding:** Chunk sizes are relatively consistent, but sentence boundaries, table structure and heading context are not always preserved.

### Structure-Aware Strategy - Five Samples

| Chunk ID | Kind | Page | Tokens | Observation |
|---|---|---:|---:|---|
| 2292 | heading | 143 | 12 | Contains a complete DST instruction but is isolated from surrounding context. |
| 3986 | paragraph | 332 | 59 | Form/table content is flattened into text, making its layout difficult to interpret. |
| 2732 | paragraph | 189 | 27 | Coherent introductory sentence, but short and dependent on surrounding context. |
| 3949 | table | 327 | 400 | Table content is retained, but repeated cell text indicates duplication. |
| 3639 | paragraph | 293 | 5 | Contains only "Major observation"; insufficient standalone retrieval context. |

**Structure-aware finding:** Headings, paragraphs and tables can be represented as distinct semantic blocks. However, tiny fragments and duplicated table content remain retrieval-quality limitations.

### Comparative Conclusion

Fixed chunking provides more consistent chunk sizes, but can split sentences and flatten tables. Structure-aware chunking preserves semantic block types and heading context, but can generate very small or incomplete retrieval chunks.

The samples support further improvements to short-fragment handling, table extraction and retrieval-context preservation. These observations describe the existing persisted corpus and must be compared against a newly reprocessed corpus before claiming that the improvements resolved them.


### Q1 Retrieval Evidence - Fixed vs Structure

**Question:** What diagnostic test does NTEP recommend first for a presumptive TB patient?

**Expected answer:** Upfront molecular testing using NAAT.

**Source:** National Guidelines for Management of DR-TB 2025, page 23.

| Strategy | Chunk ID | Kind | Tokens | Observation |
|---|---:|---|---:|---|
| Fixed | 4039 | text | 312 | Contains the exact upfront molecular testing statement with surrounding section content. |
| Structure | 230 | paragraph | 113 | Focused paragraph containing the NAAT recommendation and upfront molecular testing statement. |
| Structure | 23 | parent | 313 | Provides the broader section context for the retrieved paragraph. |

**Finding:** Both strategies contain the correct evidence. Structure provides a more focused retrieval child, while its parent retains the surrounding context. For this Q1 example, structure-aware chunking offers better retrieval granularity.


### PDF Table Detection Improvement

- Identified false-positive table detection on PDF page 21.
- Replaced text-overlap filtering with geometry-based noise detection.
- Rejects full-page false-positive detections and footer-only tables.
- Preserves genuine clinical tables.

Validation:

| PDF Page | Expected Tables | Actual Tables | Result |
|---|---:|---:|---|
| 21 | 0 | 0 | PASS |
| 41 | 3 | 3 | PASS |
| 75 | 1 | 1 | PASS |

- Parser tests and full test suite: 235 passed, 28 skipped.
- Ruff check and formatting passed.

# Day 12 - Embeddings, Retrieval Evaluation and Capacity

**Date:** 2 December 2026
**Branch:** `feat/day-12-embeddings`

## 1. Embedding Infrastructure

- Added `src/nikshaynavigator/ingest/embed.py`.
- Implemented API, local and fake embedder interfaces.
- Added vector normalization and cosine similarity utilities.
- Added batched chunk embedding and embedding-cache support.
- Added configurable embedding model, dimensions, batch size and API keys.
- Added `embedding_cache` database migration.
- Added `src/nikshaynavigator/ingest/project_pool.py` for multiple embedding projects, quota handling and rate-limit cooldowns.

## 2. Retrieval Infrastructure

- Added `src/nikshaynavigator/db/retrieval.py`.
- Implemented retrieval using cached vectors, model and dimensions.
- Retrieval filters to structure-aware child chunks, excluding parent chunks.
- Added unit and PostgreSQL integration tests for retrieval.

## 3. Retrieval Evaluation Dataset

- Created `eval/retrieval_set.jsonl` with 10 evaluation questions.
- Included expected source documents and page references.
- Question 6 is intentionally unanswerable and has an empty expected-result list.
- Question 10 is also treated as unanswerable because the question concerns application-level source-citation requirements rather than a specific guideline document.
- Added `src/nikshaynavigator/retrieval/evalset.py`.
- Implemented first-hit ranking, Hit@k and MRR evaluation support.

**Dataset validation:**
- Total questions: 10
- Answerable: 8
- Unanswerable: 2
- TODO placeholders: 0

## 4. Embedding Cache and Corpus Status

- Embedding model inspected: `gemini-embedding-001`.
- Dimensions: 768.
- Eligible structure child chunks: 4,233.
- Cached: 4,233.
- Missing: 0.

### Second-run cache-hit verification — 2 December 2026

Executed:

`uv run python scripts/embed_corpus.py`

Results:
- Model: `gemini-embedding-001`
- Total chunk texts: 4,233
- Cached: 4,233
- Missing: 0
- Newly embedded: 0
- Estimated tokens: 0
- Batches: 0

**Result:** Cache hit verified successfully. The second run required no new embedding requests.

### Gemini-2 comparison status and model decision

- The initial Gemini-2 embedding run encountered provider quota exhaustion (HTTP 429).
- Successfully generated vectors were retained in the embedding cache.
- The comparison was subsequently completed using the cached vectors.
- Both models were evaluated at 768 dimensions on the available answerable evaluation questions.

**Decision:** Gemini-embedding-2 @ 768 is the provisional choice because it achieved higher Hit@5 (38% versus 25%) and MRR (0.12 versus 0.07) in this benchmark.

**Limitations:**
- Multi-document Recall@5 was 0% for both models.
- Several answerable questions were not retrieved in the top 20.
- The evaluation set is small, so these results are preliminary.
- Do not treat this comparison as proof of production-ready retrieval quality.

The existing configured model is not changed solely on the basis of this preliminary benchmark.
## 5. Vector Capacity Estimate

Generated the vector-capacity report using:

`uv run python scripts/vector_capacity.py --full-pages 5000`

Measured corpus:
- Pages: 1,018
- Chunks: 4,376
- Estimated tokens: 586,885
- Average: approximately 4.3 chunks per page

Projected 5,000-page corpus:
- Estimated chunks: 21,493

| Dimensions | Current vector storage | 5,000-page target |
|---|---:|---:|
| 768 | 13.4 MB | 66.0 MB |
| 3,072 | 53.8 MB | 264.1 MB |
| 256 | 4.5 MB | 22.0 MB |

Estimated one-time embedding cost:
- Current measured corpus: Rs. 8.36
- 5,000-page target: Rs. 41.08

These are script-based estimates, not measured production storage or billing figures. Index overhead is additional.

The vectors section in `docs/CAPACITY.md` was updated.

## 6. Worker Integration

- Updated `src/nikshaynavigator/workers/ingest.py` to embed chunks during ingestion.
- Updated `src/nikshaynavigator/workers/main.py` to initialize the embedder and embedding project pool.
- Added token pacing, quota-exhaustion project switching and an embedding lock.
- Added embedder shutdown handling.

## 7. Verification

- Unit tests: 264 passed.
- Integration tests: 29 passed.
- Embedding and project-pool targeted tests: 21 passed (included in the unit-test total).
- Ingestion integration tests: 5 passed

### D12 · Exceptional contribution: Multi-project embedding resilience

**Beyond the original Day 12 implementation**, I extended the Gemini embedding infrastructure to support three independently configured API projects.

**Implemented capabilities**
- Three Gemini API project configurations with independent API keys, RPM and TPM limits.
- Automatic project switching when a project exhausts its quota.
- Rate-limit cooldown tracking and availability-aware waiting.
- Token-based pacing to reduce quota pressure.
- Batch-level database commits so completed embedding work survives interruptions.
- SHA-256-based embedding caching to avoid recomputing previously embedded texts.

**Automated validation**

- `test_pool_loads_three_projects`: verifies three-project configuration.
- `test_project_has_independent_configuration`: verifies independent project settings.
- `test_rate_limit_records_project_cooldown`: verifies rate-limit cooldown recording.
- `test_wait_until_available_waits_for_cooldown`: verifies cooldown-aware waiting.
- `test_wait_does_not_affect_other_projects`: verifies project isolation.
- `test_project_pool_and_api_embedder_cooldown_integration`: verifies API rate-limit and cooldown integration.
- `test_quota_exhaustion_switches_project_and_retries_same_batch`: simulates Project 1 returning HTTP 429, switches to Project 2, and verifies that the same request payload succeeds.

**Why this matters**

Large-corpus embedding can be interrupted by API rate limits and project quota exhaustion. Multi-project failover, cooldown management and resumable caching improve the reliability of the ingestion pipeline without requiring completed vectors to be generated again.

**Fallback clarification**
- Implemented: Gemini API project/key rotation.
- Available as explicit opt-in: `LocalEmbedder`.
- Not implemented: automatic cross-provider/model fallback.

**Evidence limitation:** Automated tests demonstrate quota failover from Project 1 to Project 2. Project 3 configuration is tested, but a complete live three-project failover sequence has not been demonstrated. No claim of live quota rotation across all three projects is made.

## D12 · Embedding models compared

<!-- embeddings:start -->
| Model @ size | Hit@5 | MRR | Multi-Doc Recall@5 | Chunks | Vectors | MB | ms per question | Best score: answerable (median) | unanswerable (max) |
|---|---|---|---|---|---|---|---|---|---|
| gemini-embedding-001 @ 768 | 22% | 0.08 | 0% | 4,376 | 4,233 | 13.00 | 159 | 0.81 | 0.74 |
| gemini-embedding-2 @ 768 | 33% | 0.11 | 0% | 4,376 | 4,233 | 13.00 | 129 | 0.83 | 0.77 |

Rank of the first right chunk for every question (- = not in the top 20):

| # | Question | gemini-embedding-001 @ 768 | gemini-embedding-2 @ 768 |
|---|---|---|---|
| 1 | What diagnostic test does NTEP recommend first for a presumptive TB pa | 5 | 5 |
| 2 | Who is eligible for TB preventive treatment under the national guideli | 10 | 4 |
| 3 | What nutritional support does Ni-kshay Poshan Yojana provide to TB pat | 5 | 2 |
| 4 | A private doctor in Tiruvallur has a patient with rifampicin-resistant | - | - |
| 5 | Compare what the 2021 and 2025 DR-TB guidelines say about shorter oral | 13 | - |
| 6 | What differentiated care recommendations are provided in the latest NT | - | - |
| 7 | What are the reporting responsibilities under the NTEP guidelines for  | - | - |
| 8 | If an older DR-TB guideline recommends a different regimen from a newe | - | - |
| 9 | When should counselling for DR-TB patients begin, how should it contin | 9 | - |
<!-- embeddings:end -->
