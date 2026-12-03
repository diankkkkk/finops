-- Beacon CFO Pulse — Lakebase Postgres DDL
-- Run against the beacon-cfo-pulse-db instance.

CREATE SCHEMA IF NOT EXISTS beacon_cfo;

-- Pending pricing-action / renewal-strategy approvals.
-- Each row is a recommendation generated from the gold layer that needs
-- human sign-off before becoming a forecasted financial commitment.
CREATE TABLE IF NOT EXISTS beacon_cfo.pricing_approval_workflow (
  approval_id         SERIAL PRIMARY KEY,
  client_id           TEXT      NOT NULL,
  client_name         TEXT      NOT NULL,
  product_id          TEXT,
  product_name        TEXT,
  current_acv_usd     NUMERIC(14,2),
  proposed_action     TEXT      NOT NULL,   -- right_size / activation_push / overage_credit / renew_at_list / churn_acceptance
  proposed_acv_usd    NUMERIC(14,2),
  revenue_at_risk_usd NUMERIC(14,2),
  churn_probability   NUMERIC(5,4),
  rationale           TEXT,
  requested_by        TEXT      NOT NULL,
  requested_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  decision            TEXT      NOT NULL DEFAULT 'pending',  -- pending / approved / denied
  decided_by          TEXT,
  decided_at          TIMESTAMPTZ,
  decision_note       TEXT,
  source_model_run_id TEXT
);

CREATE INDEX IF NOT EXISTS idx_pricing_decision ON beacon_cfo.pricing_approval_workflow(decision);
CREATE INDEX IF NOT EXISTS idx_pricing_client   ON beacon_cfo.pricing_approval_workflow(client_id);
