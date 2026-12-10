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
