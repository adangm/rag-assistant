# Project 1 spec · Hybrid RAG assistant

v1.1 · Dec 10, 2026 · @Adán Guevara

## Changes since v1.0

| # | Area | Change |
| --- | --- | --- |
| 1 | Data rule, ingestion | Ingestion reads only from a hand-curated `approved/` folder. Every scan or image is screened by local OCR before any external call; identity documents go to `quarantine/` and are never sent to an external model. |
| 2 | CI gate | The public sample of 10 questions is a smoke test with no thresholds. The gate runs on the full private golden set against a database dump, both fetched from S3 through OIDC. |
| 3 | Migrations | Migration 001 (M0) creates the `vector` extension, `documents` and `queries`. `chunks` moves to migration 002 (M1), with the dimension of the embedding model chosen then. |
| 4 | Data model | `documents.source_path` is unique; `sha256` is indexed, not unique. Re-ingest rules are spelled out per case. |
| 5 | Stack | Python 3.12+, uv, ruff, pytest, FastAPI, pydantic-settings, psycopg 3 with hand-written SQL, numbered SQL migrations. |

## Goal and scope

Build a question-answering assistant for a small travel agency that answers staff questions from the agency's own documents, cites the source page, and proves its quality with a measured evaluation.

- **User.** Agency staff who today answer client questions by searching itineraries, supplier quotes, price lists and policies by hand.
- **Languages.** Documents, questions and answers are in Spanish. Code, comments, commit messages and repository docs are in English.
- **Success.** By 10 January 2027 the service runs on AWS, at least one staff member uses it in daily work, and the repository publishes retrieval and answer-quality numbers for three retrieval configurations.
- **In scope.** Ingestion of PDF, DOCX, XLSX and image files; hybrid retrieval; answers with citations; an evaluation harness that runs in CI; a minimal web UI; usage and feedback logging.
- **Out of scope.** Multi-tenant accounts, a WhatsApp channel, an LLM gateway (project 2), agents and tool use (project 4), fine-tuning.
- **Data rule.** No client personal data enters the system: no passports, IDs or payment details. Two layers enforce it:
  1. Ingestion reads only from `approved/`, a folder curated by hand.
  2. Every scan or image is screened by local OCR before any external call; a match on an identity or payment pattern moves the file to `quarantine/` and nothing is sent (see [Personal-data screen](#personal-data-screen)).
- **Private material.** Source documents, the full golden set and the evaluation database dump never go into the public repository, CI logs or CI artifacts.

## Stack and tooling

| Concern | Choice |
| --- | --- |
| Runtime | Python 3.12 or later |
| Environment and lockfile | uv (`pyproject.toml`, `uv.lock`) |
| Lint and format | ruff |
| Tests | pytest; `httpx` as a test dependency for FastAPI's `TestClient` |
| Web framework and server | FastAPI, uvicorn |
| Settings | pydantic-settings, read from environment variables |
| Database access | psycopg 3 with its connection pool; SQL written by hand, no ORM |
| Migrations | Numbered SQL files in `migrations/`, applied in order by `python -m app.migrate`, recorded in a `schema_migrations` table |
| Local database | PostgreSQL with pgvector through `docker-compose.yml` |
| Web UI | Next.js; Biome for lint and format, Vitest for tests |
| Infrastructure | Terraform |

## Architecture

&#91;embedded content: architecture · ingestion, query and evaluation paths\]

Ingestion writes chunks with an embedding and a full-text index into one PostgreSQL database. The query path reads both indexes, fuses and reranks the results, and answers with citations. The evaluation path sends every golden-set question through the same query code, so what is measured is what runs in production.

The service is a single FastAPI application. The LLM, embedding and reranker providers are called through thin client classes so they can be swapped by configuration.

## Repository layout

One public repository holds the service, the evaluation harness and the infrastructure code.

```text
rag-assistant/
  app/
    api.py            FastAPI routes
    retrieval.py      vector, full-text, fusion, rerank (written by hand)
    generation.py     prompt assembly and LLM call
    db.py             connection pool and queries
    config.py         settings from environment variables
    migrate.py        applies migrations/ in order: python -m app.migrate
    ingest/
      parsers.py      PDF, DOCX, XLSX, image
      screen.py       local OCR personal-data screen and quarantine
      chunker.py
      embedder.py
      cli.py          python -m app.ingest.cli <path>
  evals/
    golden/           sanitized sample of the golden set (JSONL) and invented fixture documents
    run_eval.py       metrics per configuration (written by hand)
    judge.py          LLM judge for faithfulness
    calibration/      human ratings and agreement report
  migrations/         SQL migrations, numbered: 001_init.sql, 002_chunks.sql, ...
  infra/              Terraform
  web/                Next.js minimal UI
  tests/
  docs/
    SPEC.md           this document
    RESULTS.md        evaluation tables, updated by CI
  .github/workflows/
    ci.yml            lint, tests
    eval.yml          smoke run and evaluation gate on pull requests
    deploy.yml        build, push, deploy
  docker-compose.yml  local PostgreSQL with pgvector
  Dockerfile
  pyproject.toml
  uv.lock
  README.md
```

Git-ignored: `data/` (holds `data/approved/` and `data/quarantine/` locally), the full golden set and any database dump.

## Data model

One PostgreSQL database stores documents, chunks with both indexes, and the query log. The schema arrives in two migrations.

```sql
-- migrations/001_init.sql (M0)
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE documents (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  source_path  text NOT NULL UNIQUE,  -- relative to approved/, stable across machines
  title        text NOT NULL,
  doc_type     text NOT NULL,         -- itinerary | supplier_quote | price_list | policy | visa | other
  sha256       text NOT NULL,
  ingested_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX documents_sha256_idx ON documents (sha256);

CREATE TABLE queries (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  asked_at    timestamptz NOT NULL DEFAULT now(),
  question    text NOT NULL,
  answer      text,
  retrieved   jsonb NOT NULL,         -- chunk ids and scores at each stage
  config      text NOT NULL,          -- vector | hybrid | hybrid_rerank
  latency_ms  int,
  cost_usd    numeric(10,6),
  feedback    smallint                -- 1 up, -1 down, null none
);
```

```sql
-- migrations/002_chunks.sql (M1, once the embedding model is chosen)
CREATE TABLE chunks (
  id           bigserial PRIMARY KEY,
  document_id  uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  page         int,                   -- page or sheet number, for citations
  ordinal      int NOT NULL,          -- position inside the document
  content      text NOT NULL,
  tsv          tsvector GENERATED ALWAYS AS (to_tsvector('spanish', content)) STORED,
  embedding    vector(<DIM>) NOT NULL -- <DIM> = output dimension of EMBEDDING_MODEL
);

CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);
CREATE INDEX chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);
```

- The embedding dimension is fixed in migration 002. Changing the embedding model later means a new migration and a full re-embed.
- Deleting a document removes its chunks.
- Migrations are plain SQL, applied once each and in file-name order; the same files run locally and on RDS.

## Ingestion

Ingestion is a command-line job that turns the `approved/` folder into chunks with embeddings, and is safe to run repeatedly. It never reads from any other folder.

| Format | Parsing | Chunk unit |
| --- | --- | --- |
| PDF with text | Text extraction per page | Paragraph groups within a page |
| Scanned PDF or image | Personal-data screen first; then OCR through a multimodal model, one call per page | Paragraph groups within a page |
| DOCX | Paragraphs and tables in reading order | Paragraph groups under the nearest heading |
| XLSX | One sheet at a time | One row per chunk, with the header row repeated |

- **Chunk size.** Target 300 to 500 tokens with a 50-token overlap. Never split a table row or a price line.
- **Metadata.** Every chunk keeps its document, page or sheet, and position, so answers can cite a page.
- **Embeddings.** The model name comes from `EMBEDDING_MODEL`. It must be multilingual, because the content is Spanish. Batch the calls and retry with backoff. Embeddings are computed before the database transaction opens; no external call runs inside a transaction.
- **Failures.** A file that fails to parse is logged with its path and reason, and the job continues with the rest.
- **Raw files.** Originals are stored in a private S3 bucket in production and in the ignored `data/approved/` folder locally.

### Idempotency

Each file is identified by its path relative to `approved/` and by its SHA-256.

| Case | Action |
| --- | --- |
| Same path, same hash | Skip |
| Same path, new hash | Replace in one transaction: update the document row (hash, title, `ingested_at`), delete its chunks, insert the new chunks |
| New path, hash already stored under another path | Skip, and log a warning naming both paths |
| New path, new hash | Insert the document and its chunks in one transaction |

### Personal-data screen

Every scanned PDF page and every image passes a local screen before any external call.

1. Run local OCR (Tesseract with Spanish language data, or an equivalent that runs on the same machine).
2. Match the text against these pattern classes: passport number, INE (clave de elector and CIC), CURP, machine-readable zone (MRZ) lines, and payment card numbers that pass the Luhn check.
3. On any match, move the file to `quarantine/`, log the file path and the matched pattern class, and send nothing to an external model. The log never contains the matched text.
4. Without a match, continue to the multimodal OCR call.

The screen has a test with an invented identity-document scan as fixture: it must land in `quarantine/` and no external client may be called. The screen is implemented in M1.

## Retrieval and answer generation

Retrieval supports three configurations behind one function, so the evaluation can compare them on the same questions.

| Configuration | Steps |
| --- | --- |
| `vector` | Embed the question, take the top 20 chunks by cosine distance, keep the top 5 |
| `hybrid` | Vector top 20 plus full-text top 20, fused with reciprocal rank fusion (k = 60), keep the top 5 |
| `hybrid_rerank` | The fused top 20 re-scored by a cross-encoder reranker, keep the top 5 |

1. **Full-text query.** Use `websearch_to_tsquery('spanish', question)` ranked with `ts_rank_cd`.
2. **Fusion.** Each chunk scores the sum of `1 / (k + rank)` over the lists it appears in.
3. **Rerank.** The reranker is behind an interface with two implementations: a hosted API and a local model. `RERANKER` selects one.
4. **Generation.** The prompt contains the question and the top 5 chunks, each labeled with document title and page. The model must answer in Spanish, use only those chunks, and cite every claim as `[title, p. N]`.
5. **Refusal.** When the chunks do not support an answer, the model replies that the documents do not contain it and names the closest document. It never answers from general knowledge.
6. **Logging.** Every call writes a `queries` row with the chunks retrieved at each stage, the configuration, latency and cost.

The default configuration in production is whichever one wins the evaluation, set through `RETRIEVAL_CONFIG`.

## Evaluation

Every retrieval or prompt change is scored against a golden set of real staff questions before it merges.

### Golden set

One JSON object per line; the line below is an invented example of the format. Questions come from the agency; each has the answer staff actually gave and where they found it.

```json
{"id": "q001", "question": "¿Cuál es la política de cancelación del circuito de 8 días?", "expected_answer": "Sin cargo hasta 30 días antes de la salida.", "expected_sources": [{"document": "politicas-2026.pdf", "page": 3}], "tags": ["policy"]}
```

- Version 0 has 30 questions; the target is 60 or more.
- The full set lives in private storage (S3).
- A sanitized sample of at least 10 questions is committed, together with invented fixture documents that answer them, so the harness runs end to end for anyone who clones the repository.
- A question that fails in production (thumbs down) is added to the set with its corrected answer.

### Metrics

| Metric | Measures | How |
| --- | --- | --- |
| Recall@5 | Whether an expected source is among the 5 chunks used | Match on document and page |
| MRR@10 | How high the first correct chunk ranks | Reciprocal rank, averaged |
| Faithfulness | Whether the answer is supported by the retrieved chunks | LLM judge, 1 to 5 |
| Correctness | Whether the answer agrees with the expected answer | LLM judge, 1 to 5 |
| Latency p95 | Response time | From the query log |
| Cost per query | Spend | Token usage times price |

`run_eval.py` reports every metric for `vector`, `hybrid` and `hybrid_rerank` and writes the table to `docs/RESULTS.md`.

### Judge calibration

The LLM judge is trusted only after it is compared with a person. Rate 30 answers by hand for faithfulness and correctness, run the judge on the same 30, and report the agreement rate and the cases where they differ. Adjust the rubric until the disagreements are explainable.

### CI evaluation

The `eval.yml` workflow runs on every pull request that touches `app/` or `evals/`, in two jobs.

| Job | Data | Thresholds |
| --- | --- | --- |
| Smoke | Public sample and its fixture documents, ingested fresh | None: it only proves the harness runs end to end |
| Gate | Full private golden set, plus a `pg_dump` of the evaluation database, both downloaded from private S3 with an IAM role assumed through OIDC and restored into a pgvector service container | Fails when recall@5 drops more than 3 points or mean faithfulness drops more than 0.2 against the numbers stored on the main branch |

- The pull request gets a comment with the before and after table of aggregate numbers.
- The gate never prints questions, answers or chunk text to the log and never uploads them as artifacts.
- The dump fixes the corpus the gate measures. A change to parsing, chunking or embeddings regenerates the dump before its gate result counts.

## API

The service exposes four endpoints; everything except the health check requires an API key in the `X-API-Key` header.

| Method and path | Request | Response |
| --- | --- | --- |
| `POST /ask` | `question`, optional `config` | `answer`, `citations` (title, page, chunk id), `query_id`, `latency_ms` |
| `POST /feedback` | `query_id`, `value` (1 or -1), optional `comment` | 204 |
| `POST /ingest` | A file upload, admin key only; passes the same personal-data screen | `document_id`, `chunks` created |
| `GET /healthz` | None | 200 when the database answers |

The web UI is one page: a question box, the answer with clickable citations, and thumbs up and down.

## Infrastructure on AWS

Everything is defined in Terraform under `infra/`, so the whole stack can be created and destroyed with one command.

| Piece | AWS service | Notes |
| --- | --- | --- |
| API container | ECS on Fargate, behind an Application Load Balancer | One task; HTTPS with a certificate from ACM |
| Database | RDS for PostgreSQL with the pgvector extension | Smallest instance class; automated backups on |
| Images | ECR | Built and pushed by GitHub Actions |
| Secrets | Secrets Manager | API keys and database credentials; nothing in the repository |
| Raw documents | S3, private bucket | Versioning on; also holds the full golden set and the evaluation dump |
| Logs and alarms | CloudWatch | Alarm on 5xx rate and on task restarts |
| Deploys | GitHub Actions with OIDC | No long-lived AWS keys in GitHub |
| Web UI | Vercel | Calls the API over HTTPS |

- **Budget.** Create an AWS Budgets alert before any other resource. Record the real monthly cost in the README.
- **Local parity.** `docker-compose.yml` runs PostgreSQL with pgvector, and the same migrations apply locally and on RDS. The local PostgreSQL major version matches the RDS one.
- **Teardown.** `terraform destroy` must leave no billable resource behind. Verify this once before the first real deploy.
- **Versions.** Pin provider and runtime versions at implementation time and check current service documentation; this spec names services, not versions.

## Milestones and acceptance criteria

Six milestones end on 10 January 2027; each one is done only when every box under it can be demonstrated.

### M0 · Foundations

Due Dec 20, 2026

- [ ] Public repository with README, license, lint (ruff) and test (pytest) workflow passing
- [ ] `docker compose up` starts PostgreSQL with pgvector and migration 001 applies cleanly
- [ ] AWS account with a budget alert
- [ ] Terraform creates the network, RDS, ECR and a Fargate service that serves `GET /healthz` over HTTPS
- [ ] `terraform destroy` verified once

### M1 · Vector baseline

Due Dec 27, 2026

- [ ] Embedding model chosen; migration 002 creates `chunks` with its dimension
- [ ] Ingestion reads only from `approved/` and handles PDF, DOCX, XLSX and images; a second run on the same folder creates no duplicates
- [ ] Personal-data screen quarantines an invented identity-document scan without any external call, proven by a test
- [ ] `POST /ask` answers with citations using the `vector` configuration
- [ ] Golden set version 0 with 30 questions
- [ ] First recall@5 and MRR@10 numbers in `docs/RESULTS.md`

### M2 · Hybrid and rerank

Due Jan 3, 2027

- [ ] `hybrid` and `hybrid_rerank` implemented behind the same retrieval function
- [ ] Golden set at 60 questions or more
- [ ] Results table comparing the three configurations on retrieval metrics, latency and cost

### M3 · Judge and CI gate

Due Jan 6, 2027

- [ ] Faithfulness and correctness judge with a written rubric
- [ ] Calibration report: 30 human ratings against the judge, with agreement rate and disagreements
- [ ] Smoke job runs on the public sample without thresholds
- [ ] Gate job runs on the full private set and the S3 dump through OIDC, and fails a pull request that lowers quality past the thresholds, shown with a deliberately worse prompt

### M4 · In production with a user

Due Jan 8, 2027

- [ ] Service deployed on AWS through the deploy workflow
- [ ] Web UI live, with feedback buttons writing to the query log
- [ ] At least one agency staff member has asked real questions during their normal work
- [ ] Every thumbs-down reviewed and added to the golden set

### M5 · Published

Due Jan 10, 2027

- [ ] README in English: problem, architecture diagram, results table, monthly cost, known limitations, how to run
- [ ] Three-minute demo video linked from the README
- [ ] Usage numbers for the first week: queries, thumbs up and down

## Working rules for the coding agents

- **Hand-written modules.** `app/retrieval.py` and `evals/run_eval.py` are written by the human author. Agents may review them and write their tests, and must not generate or rewrite them.
- **One milestone per branch.** Each pull request states which acceptance boxes it closes and how to verify them.
- **Tests first for parsing, fusion and screening.** Chunking boundaries, idempotent ingestion, the fusion scores and the personal-data screen each have unit tests with small fixtures.
- **No secrets and no agency data in the repository.** Keys come from environment variables; `data/`, the full golden set and database dumps are git-ignored. Fixtures use invented travel documents and invented identity documents.
- **Configuration over constants.** Model names, top-k values, the fusion constant and thresholds live in `app/config.py`.
- **Every external call is measured.** Log tokens, latency and cost for embedding, rerank and generation calls.
- **Ask before adding a dependency or a paid service** that this spec does not name.

## Open questions

- [ ] Which document formats does the agency actually use, and roughly how many files? The ingestion table assumes PDF, DOCX, XLSX and images.
- [ ] Which embedding, reranker and generation models? Choose at M1 and M2, record the choice and its cost in `docs/RESULTS.md`.
- [ ] Do staff ask from a computer or a phone? This decides how much the web UI needs to do.
- [ ] Text from text PDFs, DOCX and XLSX also leaves the machine, in the embedding call. Should the same pattern screen run on extracted text before embedding?
- [ ] `POST /ingest` takes uploads that never pass through `approved/`. Is the admin upload itself the act of approval, or should the endpoint be dropped in favour of the CLI?
- [ ] Which PostgreSQL major version does RDS offer with pgvector at deploy time? M0 pins the local image to match it.
