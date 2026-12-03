-- AI recommendation audit log (Fix #4 — Real Genie + FMAPI integration).
-- Captures every FMAPI call for an assumption-level recommendation so the committee
-- can audit which model produced which suggestion, with what latency and outcome.

CREATE TABLE IF NOT EXISTS fpa_demo_v2.gold.ai_recommendation_log (
  id STRING,
  invoked_at TIMESTAMP,
  assumption_id STRING,
  model_endpoint STRING,
  source STRING,
  urgency STRING,
  action STRING,
  reasoning STRING,
  latency_ms INT,
  persona STRING
) USING DELTA;
