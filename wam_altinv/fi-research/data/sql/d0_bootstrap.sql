-- D0 · Bootstrap the UC schema + managed volumes the rest of the pipeline fills.
--
-- Mirrors resources/uc.yml so setup.sh is self-contained: a fresh workspace no
-- longer requires a prior `databricks bundle deploy` for the schema/volumes to
-- exist before the step-1 fetchers write into them. The catalog ({{cat}}) is
-- the one remaining external prerequisite — it is assumed to already exist.
--
-- Idempotent: every statement is IF NOT EXISTS, so this is safe to re-run.
CREATE SCHEMA IF NOT EXISTS {{ns}}
  COMMENT 'fi-research demo — Delta tables backing the FI Research Intelligence app.';

CREATE VOLUME IF NOT EXISTS {{ns}}.filings
  COMMENT 'EDGAR / FOMC / synthetic source documents fetched by the data-build job.';

CREATE VOLUME IF NOT EXISTS {{ns}}.staging
  COMMENT 'CSV/parquet handoff for the external-data fetchers.';
