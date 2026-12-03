-- Append-only audit of app mutations (create / lock / unlock assumptions).
-- Idempotent: safe to run on existing `fpa_demo_v2` catalogs without re-seeding other gold tables.

CREATE TABLE IF NOT EXISTS fpa_demo_v2.gold.app_interaction_log (
  event_id STRING,
  occurred_at TIMESTAMP,
  event_type STRING,
  assumption_id STRING,
  actor_name STRING,
  payload STRING
) USING DELTA;
