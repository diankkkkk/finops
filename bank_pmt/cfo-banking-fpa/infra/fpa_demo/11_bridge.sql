-- Waterfall bridge contributions (Fix #5 — real "vs Key Assumptions" bridge).
-- Each row is a step in the waterfall: Plan baseline → +/- driver bucket → Actual.

CREATE OR REPLACE TABLE fpa_demo_v2.gold.bridge_contributions (
  kpi_name STRING,
  step_label STRING,
  step_kind STRING,
  contribution_usd DOUBLE,
  driver_detail STRING,
  display_order INT
) USING DELTA;

-- Fix #8 — Driver-bucketed waterfall (replaces abstract category bucketing).
-- Each delta bar names the specific driver, not the FP&A taxonomy. Math ties:
--   $117M Plan + $10M favorable + $3M favorable − $6M − $6M − $3M − $4M = $111M Actual.
-- Total absolute movement = $32M; each delta carries its share of variance in the caption.
TRUNCATE TABLE fpa_demo_v2.gold.bridge_contributions;
INSERT INTO fpa_demo_v2.gold.bridge_contributions VALUES
  ('Net income ($)', 'Plan',                                  'baseline',  117000000,  'Annual budget / 12 = $117M MTD. Net Revenue $625M − OpEx $267M − Risk $241M.',                                                       1),
  ('Net income ($)', 'Rate-driven revenue lift',              'delta',      10000000,  'Interest income +$5M (yield up 10bps) + Interchange +$3M + Fee income +$2M. Premium-mix and travel-MCC tailwind on the revenue side.', 2),
  ('Net income ($)', 'Rewards & COF (deposit beta shock)',    'delta',     -12000000,  'Rewards accrual −$6M (holiday partner true-up) + COF −$6M (competitor CD reset moved market beta). Largest single bucket of variance.', 3),
  ('Net income ($)', 'Marketing CPA drift',                   'delta',      -3000000,  'Digital SEM premium-SKU bid inflation; channel funnel −9% vs plan. SEM-cohort issue, not a structural marketing cost change.',     4),
  ('Net income ($)', 'Risk (NCO + Fraud)',                    'delta',      -4000000,  'NCO −$3M (thin-file vintage migration) + Fraud −$1M (first-party scams in 2 metros). Cohort-specific, not systemic.',              5),
  ('Net income ($)', 'CECL provision release',                'delta',       3000000,  'Provision $79M actual vs $82M plan — $3M release as late-vintage roll rates came within tolerance.',                                  6),
  ('Net income ($)', 'Actual',                                'final',     111000000,  'Net Revenue $623M − OpEx $270M − Risk $242M = $111M MTD (−5.13% vs plan).',                                                          99);

CREATE OR REPLACE VIEW fpa_demo_v2.gold.v_bridge_waterfall AS
SELECT * FROM fpa_demo_v2.gold.bridge_contributions
ORDER BY kpi_name, display_order;
