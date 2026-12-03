-- Phase 3: chunked side-letter source for Vector Search.
-- Delta Sync indexes require CDF on the source table.
CREATE OR REPLACE TABLE {{SCHEMA}}.side_letter_chunks (
  chunk_id       STRING,
  side_letter_id STRING,
  account_id     STRING,
  fund_id        STRING,
  investor_id    STRING,
  investor_name  STRING,
  clause_ref     STRING,
  chunk_text     STRING
)
TBLPROPERTIES (delta.enableChangeDataFeed = true)
COMMENT 'Side-letter text chunked by clause, for Vector Search retrieval. Scoped per LP at query time via account_id filter -- governance is designed in, not bolted on.';
