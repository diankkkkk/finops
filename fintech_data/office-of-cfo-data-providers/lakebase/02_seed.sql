-- Beacon CFO Pulse — Lakebase seed data
-- Idempotent: clears then inserts a curated set of pending approvals,
-- including the Stratus Asset Management Group case that anchors the demo.

DELETE FROM beacon_cfo.pricing_approval_workflow;

INSERT INTO beacon_cfo.pricing_approval_workflow
  (client_id, client_name, product_id, product_name, current_acv_usd,
   proposed_action, proposed_acv_usd, revenue_at_risk_usd, churn_probability,
   rationale, requested_by, decision, source_model_run_id)
VALUES
  -- THE DEMO ANCHOR — Stratus AM ESGView right-size
  ('C0258', 'Stratus Asset Management Group',
   'PRD12', 'ESGView',
   2166467.46,
   'right_size',
   500000.00,
   1666467.46,
   0.8775,
   'Tier 1 APAC asset manager with $10.6B AUM, ESGView contract signed 2026-02 ($2.17M ACV / 145 seats / 2.74M API calls/mo entitled) has 0% utilization across 24 months observed. Peer cohort Tier 1 APAC asset managers heavily use ESGView for SFDR disclosure. Recommend right-sizing to 25 seats / $500K ACV to defend the relationship through next renewal cycle. Risk band: Critical.',
   'Lina Hassan (AM)',
   'pending',
   '<replaced at seed time with actual mlflow run_id>'),

  -- Stratus AM alternate path — activation push
  ('C0258', 'Stratus Asset Management Group',
   'PRD12', 'ESGView',
   2166467.46,
   'activation_push',
   2166467.46,
   0.00,
   0.8775,
   'Alternative to right-size: invest ~$60K in dedicated CS + onboarding bootcamp to drive activation. Aim to keep full $2.17M ACV. Risk-adjusted expected value ~$1.6M (vs $500K certain under right-size).',
   'Lina Hassan (AM)',
   'pending',
   NULL),

  -- A second high-margin Tier-1 client right-size
  ('C0095', 'Northwind Capital',
   'PRD01', 'RatingsView',
   1480000.00,
   'right_size',
   620000.00,
   860000.00,
   0.71,
   'Tier 1 bank, RatingsView utilization 18% trailing 12 months. Peer Tier 1 banks at 60-90%. Right-size to 40 seats from 120. Saves the renewal.',
   'Devin Park (AM)',
   'pending',
   NULL),

  -- A renew-at-list happy-path case
  ('C0144', 'Crestline Investments',
   'PRD03', 'RatingsBulk',
   980000.00,
   'renew_at_list',
   1078000.00,
   0.00,
   0.18,
   'Tier 2 asset manager, 94% utilization on RatingsBulk, low churn risk. Renewal expected at +10% list. No CFO intervention needed but logging for audit.',
   'Eve Anderson (AM)',
   'approved',
   NULL),

  -- An overage credit (when our overage data starts showing real cases)
  ('C0072', 'Sigma Bank Holdings',
   'PRD07', 'DefaultGauge',
   2350000.00,
   'overage_credit',
   2350000.00,
   125000.00,
   0.22,
   'Tier 1 bank consistently exceeded entitlement by 25% over last 4 months ($125K cumulative leakage). Recommend overage credit + uplift to next tier at renewal. Maintains relationship; CFO gets cleaner P&L.',
   'Alex Romero (AM)',
   'pending',
   NULL),

  -- A churn acceptance case
  ('C0512', 'Triton Strategies',
   'PRD18', 'QuantRisk Analytics',
   420000.00,
   'churn_acceptance',
   0.00,
   420000.00,
   0.94,
   'Tier 3 hedge fund, QuantRisk Analytics 5% utilization, no engagement responses. Recommend accepting churn at renewal vs. spending CS hours. CFO acknowledges $420K forecast reduction.',
   'Vikram Reddy (AM)',
   'pending',
   NULL);
