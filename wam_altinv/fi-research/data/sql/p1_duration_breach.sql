-- ============================================================================
-- P1 (Master Plan 2.0) · Strategy Sentinel dual breach — the DURATION-drift card.
-- Adds a second flagged strategy (STRAT_DUR "Active Duration — Govt/Rates") with
-- a duration-band breach, ALONGSIDE the untouched STRAT_ACTDUR Boeing IG-only
-- credit breach. Per §3a: this duration card is the "autonomous ops closes a
-- routine breach in-screen" proof (demoed first); the Boeing credit card is the
-- spine launcher. STRAT_ACTDUR / BA / the live MAS chat are NOT modified.
--
-- COHERENCE (Realism Bar §3c): the talk track says "+0.41 above benchmark" yet
-- "buy $42M 10Y UST" — those conflict (buying USTs ADDS duration). We make it
-- coherent: 3 Treasuries rolled off 2026-05-18 without replacement -> the sleeve
-- runs 0.41y SHORT (outside the ±0.30y band) -> the $42M 10Y UST purchase
-- restores duration within band. (0.33y rolloff + 0.08y benchmark rebalance.)
-- Idempotent: DELETE+INSERT for the shared tables; CREATE OR REPLACE for new.
-- ============================================================================

-- A) dim_strategy — add the duration sleeve ----------------------------------
DELETE FROM {{ns}}.dim_strategy WHERE strategy_id = 'STRAT_DUR';
INSERT INTO {{ns}}.dim_strategy
  (strategy_id, strategy_name, strategy_type, benchmark_id, aum_musd, mandate_summary, holds_boeing)
VALUES
  ('STRAT_DUR', 'Active Duration — Govt/Rates', 'Active Duration', 'BENCH_AGG', 3100.0,
   'Active government/rates duration sleeve; effective duration within +/-0.30y of benchmark.', false);

-- B) strategy_metrics_daily — the as_of row (RED, running short -0.41y) -------
DELETE FROM {{ns}}.strategy_metrics_daily WHERE strategy_id = 'STRAT_DUR';
INSERT INTO {{ns}}.strategy_metrics_daily
  (strategy_id, date_key, benchmark_id, aum_musd, duration_yrs, duration_vs_bench_yrs, tracking_error_bps, esg_drift, rag_status)
VALUES
  ('STRAT_DUR', DATE'{{demo_as_of}}', 'BENCH_AGG', 3100.0, 5.80, -0.41, 48.0, 0.0, 'RED');

-- C) client_ips_table — the duration mandate --------------------------------
DELETE FROM {{ns}}.client_ips_table WHERE strategy_id = 'STRAT_DUR';
INSERT INTO {{ns}}.client_ips_table
  (strategy_id, constraint_type, description, threshold_value, unit, operator)
VALUES
  ('STRAT_DUR', 'DURATION_BAND', 'Effective duration within +/-0.30y of benchmark', 0.30, 'years', '<='),
  ('STRAT_DUR', 'TE_MAX', 'Tracking error ceiling', 60.0, 'bps', '<='),
  ('STRAT_DUR', 'TURNOVER_MAX', 'Annualized turnover ceiling', 20.0, 'pct', '<=');

-- D) gold_duration_breach_positions — the 3 rolled-off Treasuries ------------
CREATE OR REPLACE TABLE {{ns}}.gold_duration_breach_positions
COMMENT 'The 3 Treasury positions that rolled off 2026-05-18 on STRAT_DUR without replacement, driving the duration-band breach. duration_contribution_yrs = duration removed when each rolled off; the three sum to 0.33y (the rolloff component of the 0.41y gap).'
AS SELECT * FROM VALUES
  ('DUR_POS_1', 'STRAT_DUR', 'UST 2.875% Aug-2031 (5Y)',  42.0, 4.6, 0.17, DATE'2026-05-18', 'Matured — not replaced', 1),
  ('DUR_POS_2', 'STRAT_DUR', 'UST 3.125% May-2033 (7Y)',  30.0, 6.2, 0.13, DATE'2026-05-18', 'Matured — not replaced', 2),
  ('DUR_POS_3', 'STRAT_DUR', 'UST 3.375% May-2036 (10Y)', 18.0, 8.4, 0.03, DATE'2026-05-18', 'Matured — not replaced', 3)
AS p(position_id, strategy_id, instrument, par_musd, modified_duration, duration_contribution_yrs,
     rolled_off_date, replacement_status, sort_order);

ALTER TABLE {{ns}}.gold_duration_breach_positions ALTER COLUMN duration_contribution_yrs COMMENT 'Duration (yrs) removed from the sleeve when this position rolled off without replacement. The three sum to 0.33y.';

-- E) gold_duration_breach_detail — the breach + root cause + $42M fix --------
CREATE OR REPLACE TABLE {{ns}}.gold_duration_breach_detail
COMMENT 'Duration-band breach detail for STRAT_DUR: 0.41y outside the +/-0.30y band (running short) after the 2026-05-18 Treasury roll-off (0.33y) + the 2026-05-15 benchmark rebalance (0.08y). Recommended fix: buy $42M 10Y UST by EOD to restore duration within band.'
AS SELECT * FROM VALUES
  ('DRIFT_DUR_BAND', 'STRAT_DUR', 'DURATION_BAND', true, 0.41, 0.30, 'short',
   TIMESTAMP'{{demo_as_of}} 09:32:00',
   '3 Treasury positions rolled off 2026-05-18 without replacement trades executing — the sleeve ran 0.33y short of the duration target.',
   'Benchmark rebalance on 2026-05-15 shifted the duration target a further 0.08y.',
   'Execute $42M 10Y UST purchase by EOD to close the gap.', 42.0, 'HIGH',
   'Effective duration is 0.41y outside the +/-0.30y IPS band (running short after the 2026-05-18 Treasury roll-off plus the 2026-05-15 benchmark rebalance). Recommended: buy $42M 10Y UST by EOD to restore duration within band.')
AS d(drift_id, strategy_id, constraint_type, breach_flag, gap_years, threshold_years, direction,
     breach_ts, primary_cause, secondary_cause, recommended_action, recommended_size_musd, severity, rationale);

ALTER TABLE {{ns}}.gold_duration_breach_detail ALTER COLUMN gap_years COMMENT 'Magnitude of the duration gap vs benchmark (0.41y), outside the +/-0.30y band.';
ALTER TABLE {{ns}}.gold_duration_breach_detail ALTER COLUMN recommended_action COMMENT 'The pre-drafted fix: buy $42M 10Y UST by EOD.';
