-- ============================================================================
-- D6 · gold_daily_watchlist + alert backtest (Screen 1 ranked table, Screen 3
-- backtest evidence). Watchlist ranks issuers by conviction_score/day -> BA
-- rises to the top approaching DEMO_AS_OF. Backtest shows the AltSig alert fired
-- N days before each BA spread blowout peak (positive lead time).
-- ============================================================================

-- 1) Daily watchlist (top 15 by conviction) ----------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_daily_watchlist
COMMENT 'Top-15 issuers per day by conviction_score (oas z-score + covenant stress). BA rises to the top approaching DEMO_AS_OF.'
AS
SELECT
  f.date_key, f.ticker, i.issuer_name, i.sector, i.credit_rating,
  f.conviction_score, f.oas_zscore_60d, f.covenant_zscore, f.oas_bps,
  RANK() OVER (PARTITION BY f.date_key ORDER BY f.conviction_score DESC) AS conviction_rank
FROM {{ns}}.silver_signal_features_daily f
JOIN {{ns}}.dim_issuer i ON i.ticker = f.ticker
QUALIFY conviction_rank <= 15;

-- 2) Case-study alert timeline ------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_case_study_timeline
COMMENT 'Per BA case study: when the AltSig alert fired vs the spread-blowout peak, lead time, and % of the move still ahead at the alert (captured early).'
AS
WITH cs AS (
  SELECT case_id, ticker, event_type, start_date, peak_date, spread_move_bps
  FROM {{ns}}.bronze_case_studies WHERE ticker='BA' AND start_date IS NOT NULL
),
af AS (
  SELECT cs.case_id,
         MIN(CASE WHEN f.oas_zscore_60d >= 1.5 THEN f.date_key END) AS alert_fired
  FROM cs JOIN {{ns}}.silver_signal_features_daily f
    ON f.ticker = cs.ticker AND f.date_key BETWEEN date_sub(cs.start_date,10) AND cs.peak_date
  GROUP BY cs.case_id
)
SELECT
  cs.case_id, cs.ticker, cs.event_type, cs.start_date, cs.peak_date, cs.spread_move_bps,
  af.alert_fired                                                 AS alert_fired_date,
  datediff(cs.peak_date, af.alert_fired)                         AS lead_time_days,
  sp_a.oas_bps AS oas_at_alert, sp_s.oas_bps AS oas_at_start, sp_p.oas_bps AS oas_at_peak,
  ROUND(100.0*(sp_p.oas_bps - sp_a.oas_bps)/NULLIF(sp_p.oas_bps - sp_s.oas_bps,0)) AS pct_move_captured,
  (af.alert_fired IS NOT NULL AND datediff(cs.peak_date, af.alert_fired) > 0)      AS captured
FROM cs
JOIN af ON af.case_id = cs.case_id
LEFT JOIN {{ns}}.silver_issuer_spread_daily sp_a ON sp_a.ticker=cs.ticker AND sp_a.date_key=af.alert_fired
LEFT JOIN {{ns}}.silver_issuer_spread_daily sp_s ON sp_s.ticker=cs.ticker AND sp_s.date_key=cs.start_date
LEFT JOIN {{ns}}.silver_issuer_spread_daily sp_p ON sp_p.ticker=cs.ticker AND sp_p.date_key=cs.peak_date;

-- 3) Alert backtest summary ---------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_alert_backtest_summary
COMMENT 'Rollup of the AltSig alert backtest over the BA credit arcs: hit rate, average lead time, average % of move captured.'
AS
SELECT
  'BA_credit_arcs'                                  AS scope,
  COUNT(*)                                          AS n_events,
  SUM(CASE WHEN captured THEN 1 ELSE 0 END)         AS n_captured,
  ROUND(100.0*SUM(CASE WHEN captured THEN 1 ELSE 0 END)/COUNT(*), 0) AS hit_rate_pct,
  ROUND(AVG(lead_time_days), 1)                     AS avg_lead_time_days,
  ROUND(AVG(pct_move_captured), 0)                  AS avg_pct_move_captured
FROM {{ns}}.gold_case_study_timeline;
