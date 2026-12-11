# rag-assistant

A question-answering assistant for a small travel agency. It answers staff questions in Spanish from the agency's own documents, cites the source page, and measures its retrieval and answer quality with an evaluation harness.

Status: **M0 · Foundations** in progress. The full plan, data rules and milestones are in [docs/SPEC.md](docs/SPEC.md).

Infrastructure: see [infra/README.md](infra/README.md) for AWS setup and teardown.

## Run locally

Requirements: [uv](https://docs.astral.sh/uv/), Docker.

```sh
uv sync                          # create .venv with runtime and dev dependencies
cp .env.example .env
docker compose up -d             # PostgreSQL 17 with pgvector, on host port 5434
uv run python -m app.migrate     # apply migrations/ in order
uv run uvicorn --factory app.api:create_app --reload
curl http://localhost:8000/healthz
```

## Checks

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest                    # integration tests run when TEST_DATABASE_URL is set
```

## Data

No agency documents, client personal data or the full golden set are ever committed. Local documents go in the git-ignored `data/approved/` folder; see the data rule in the spec.

## License

MIT
