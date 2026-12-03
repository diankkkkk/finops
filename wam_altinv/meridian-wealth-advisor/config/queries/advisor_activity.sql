-- @param advisor_id STRING
-- Advisor action log: latest AI-drafted household outreach per (household, signal),
-- newest first (re-themed to relationship-intelligence 2026-07-21).
-- Cache-bust 2026-07-21b: ADV002 (Sarah/Marcus book) comms backfilled upstream.
-- cache-bust: 2026-07-22 r3 firm-wide ALL scope
-- cache-bust: 2026-07-23 r5 expose advisor_id for leader FA-grouped view
WITH latest AS (
  SELECT
    client_id,
    client_name,
    advisor_id,
    signal_id,
    signal_type,
    symbol,
    status,
    generated_at,
    ROW_NUMBER() OVER (
      PARTITION BY client_id, signal_id
      ORDER BY generated_at DESC
    ) AS rn
  FROM {{SCHEMA_FQN}}.app_client_communications
  WHERE ('ALL' = :advisor_id OR advisor_id = :advisor_id)
)
SELECT client_id, client_name, advisor_id, signal_id, signal_type, symbol, status, generated_at
FROM latest
WHERE rn = 1
ORDER BY generated_at DESC
