-- Optional: semantic search over scheme_sections with pgvector.
-- Run after schema.sql. Choose the dimension of YOUR multilingual embedding model (e.g. 768 or 1024).
-- No vectors are shipped: embed embedding_input.jsonl with your model and insert the results.
SET search_path = schemesense, public;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE scheme_embeddings (
  section_id     text NOT NULL REFERENCES scheme_sections(section_id) ON DELETE CASCADE,
  model_name     text NOT NULL,          -- e.g. 'intfloat/multilingual-e5-large'
  model_version  text,
  embedded_text_hash text NOT NULL,      -- sha256 of the 'text' field that was embedded
  embedding      vector(1024) NOT NULL,  -- change 1024 to your model's dimension
  created_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (section_id, model_name)
);
CREATE INDEX scheme_embeddings_hnsw ON scheme_embeddings USING hnsw (embedding vector_cosine_ops);
