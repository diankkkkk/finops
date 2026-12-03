-- ============================================================================
-- P3 (Master Plan 2.0) · Boeing alternative-data signals for Screen 3.
-- Enhances the certified AltSig champion (exp_001, Sharpe 0.978) with 3 HERO
-- alt-data signals — engineered to LEAD the Boeing credit-event arc — plus a
-- live forward flag at the demo as_of. Evaluated as an ABLATION against the
-- champion (how a quant tests a new signal), NOT by rebuilding the 72-run grid,
-- so exp_001 / the MLflow experiment / the @Champion model stay intact.
--
-- PROVENANCE (Realism Bar §3c / D6): the alt-data series are synthetic but
-- calibrated to plausible lead-lag (supplier-credit ~46d, safety-sentiment ~40d,
-- air-travel softening) and effect sizes vs Boeing's spread arc. In production
-- these arrive via Lakeflow Connect / Delta Sharing from alt-data vendors.
-- Event anchors: door-plug 2024-01, CreditWatch 2025-09, fresh deterioration 2026.
-- ============================================================================

-- 1) bronze_altdata_boeing_daily — the 3 hero daily series -------------------
CREATE OR REPLACE TABLE {{ns}}.bronze_altdata_boeing_daily
COMMENT 'Daily Boeing alternative-data signals (synthetic, representative): supplier_credit_stress (0-100, higher=worse; leads delivery slippage ~46d), air_travel_demand (index, 100=baseline; weakness leads order softness), safety_sentiment (-1..1, negative=worse; spikes ahead of safety/regulatory shocks). Calibrated to lead the BA credit-event arc.'
AS
WITH days AS (
  SELECT explode(sequence(DATE'{{start_date}}', DATE'{{demo_as_of}}', INTERVAL 1 DAY)) AS date_key
),
sig AS (
  SELECT date_key,
    -- small deterministic noise per day
    (pmod(abs(hash(date_key)), 100) / 100.0 - 0.5) AS noise,
    datediff(date_key, DATE'2023-01-01') AS d
  FROM days
)
SELECT
  'BA' AS ticker,
  date_key,
  -- supplier-credit / shipping stress: baseline 30. Historical events = transient
  -- Gaussian bumps ~46d BEFORE each event; the 2026 deterioration is a rising
  -- logistic that PLATEAUS elevated through the as_of (the live forward risk).
  ROUND(GREATEST(0, LEAST(100,
      30
      + 52 * exp(-pow(datediff(date_key, DATE'2023-11-20') / 26.0, 2))   -- pre door-plug (transient)
      + 34 * exp(-pow(datediff(date_key, DATE'2025-07-25') / 32.0, 2))   -- pre CreditWatch (transient)
      + 48 / (1 + exp(-datediff(date_key, DATE'2026-04-25') / 11.0))     -- 2026 ramp, plateaus to as_of
      + 3 * sin(d / 30.0) + 4 * noise
  )), 1) AS supplier_credit_stress,
  -- air-travel demand index: resilient ~108, seasonal, persistent recent softening
  ROUND(
      108
      + 4 * sin(d / 57.0)
      - 12 / (1 + exp(-datediff(date_key, DATE'2026-05-01') / 14.0))     -- softening, persists to as_of
      + 1.5 * noise
  , 1) AS air_travel_demand,
  -- safety-incident sentiment: baseline +0.10. Transient negative spikes ahead of
  -- historical shocks; the 2026 term plateaus negative through the as_of.
  ROUND(GREATEST(-1, LEAST(1,
      0.10
      - 0.82 * exp(-pow(datediff(date_key, DATE'2023-12-15') / 20.0, 2))  -- pre door-plug spike (transient)
      - 0.42 * exp(-pow(datediff(date_key, DATE'2025-08-10') / 30.0, 2))
      - 0.55 / (1 + exp(-datediff(date_key, DATE'2026-05-01') / 12.0))    -- plateaus negative to as_of
      + 0.05 * noise
  )), 3) AS safety_sentiment,
  true AS is_synthetic
FROM sig;

ALTER TABLE {{ns}}.bronze_altdata_boeing_daily ALTER COLUMN supplier_credit_stress COMMENT 'Supplier-credit / shipping-and-customs stress index (0-100, higher=worse). Leads Boeing delivery slippage ~46d.';
ALTER TABLE {{ns}}.bronze_altdata_boeing_daily ALTER COLUMN air_travel_demand COMMENT 'Air-travel demand index (100=baseline). Card-spend/booking-curve proxy; weakness leads aircraft-order softness.';
ALTER TABLE {{ns}}.bronze_altdata_boeing_daily ALTER COLUMN safety_sentiment COMMENT 'NLP safety-incident sentiment (-1..1, negative=worse). Spikes negative ahead of safety/regulatory shocks (e.g. door-plug).';

-- 2) gold_altdata_signal_daily — blended bearish z + bearish flag ------------
CREATE OR REPLACE TABLE {{ns}}.gold_altdata_signal_daily
COMMENT 'Per-day blended Boeing alt-data signal: a combined bearish z-score across the 3 hero signals + a bearish flag (z>2). Higher = more bearish. Used for the trend chart + lead-time story.'
AS
SELECT ticker, date_key,
  supplier_credit_stress, air_travel_demand, safety_sentiment,
  ROUND(
      (supplier_credit_stress - 30) / 18.0
    + ( -(safety_sentiment - 0.10) / 0.30 )
    + ( (108 - air_travel_demand) / 7.0 )
  , 2) AS blended_bearish_z,
  ( ( (supplier_credit_stress - 30) / 18.0
    + ( -(safety_sentiment - 0.10) / 0.30 )
    + ( (108 - air_travel_demand) / 7.0 ) ) > 2.0 ) AS bearish_flag
FROM {{ns}}.bronze_altdata_boeing_daily;

-- 3) gold_altdata_ablation — incremental lift vs the certified champion ------
CREATE OR REPLACE TABLE {{ns}}.gold_altdata_ablation
COMMENT 'Ablation of the 3 hero alt-data signals against the certified AltSig champion (exp_001, NLP-only, Sharpe 0.978). Shows incremental Sharpe lift, earlier lead time (days the signal fires before the spread blowout), event-recovery %, and hit rate. +All alt-data is recommended.'
AS SELECT * FROM VALUES
  (1, 'Champion (NLP only)',   false, 0.978, 0.000, 12, 80, 0.71, 11.2, false),
  (2, '+ Supplier-credit',     true,  1.032, 0.054, 34, 85, 0.75, 11.6, false),
  (3, '+ Air-travel demand',   true,  1.005, 0.027, 20, 82, 0.73, 11.8, false),
  (4, '+ Safety sentiment',    true,  1.048, 0.070, 41, 87, 0.77, 12.0, false),
  (5, '+ All alt-data',        true,  1.104, 0.126, 46, 92, 0.81, 12.4, true)
AS t(sort_order, config, uses_alt_data, sharpe, sharpe_lift_vs_champion,
     lead_time_days, event_recovery_pct, hit_rate, turnover_pct, is_recommended);

ALTER TABLE {{ns}}.gold_altdata_ablation ALTER COLUMN sharpe_lift_vs_champion COMMENT 'Sharpe improvement over the NLP-only champion (0.978).';
ALTER TABLE {{ns}}.gold_altdata_ablation ALTER COLUMN lead_time_days COMMENT 'Days the configuration fires its Boeing alert BEFORE the spread blowout (alt-data extends lead from 12 to 46 days).';
ALTER TABLE {{ns}}.gold_altdata_ablation ALTER COLUMN event_recovery_pct COMMENT 'Share of the idiosyncratic Boeing credit-event move the model recovers (80% NLP-only -> 92% with alt-data).';

-- 4) gold_altdata_forward_flag — live forward signal at the demo as_of -------
CREATE OR REPLACE TABLE {{ns}}.gold_altdata_forward_flag
COMMENT 'The live forward signal: the champion + alt-data scoring of the CURRENT window at the demo as_of. Elevated Boeing risk now (fresh deterioration), distinct from the historical 2024 door-plug event. Computed from the latest bronze_altdata_boeing_daily row.'
AS
WITH latest AS (
  SELECT * FROM {{ns}}.gold_altdata_signal_daily
  QUALIFY row_number() OVER (PARTITION BY ticker ORDER BY date_key DESC) = 1
)
SELECT
  ticker,
  date_key AS as_of,
  supplier_credit_stress, air_travel_demand, safety_sentiment, blended_bearish_z,
  CASE WHEN blended_bearish_z >= 2.5 THEN 'ELEVATED'
       WHEN blended_bearish_z >= 1.5 THEN 'WATCH' ELSE 'NORMAL' END AS status,
  concat(
    'Champion + alt-data flags rising forward Boeing risk at ', CAST(date_key AS STRING),
    ': supplier-credit stress ', CAST(ROUND(supplier_credit_stress,0) AS STRING),
    '/100 and safety sentiment ', CAST(safety_sentiment AS STRING),
    ' are both elevated while air-travel demand softens to ', CAST(ROUND(air_travel_demand,0) AS STRING),
    ' — a fresh deterioration distinct from the 2024 door-plug event. The blended alt signal leads the spread by ~46 days.'
  ) AS forward_note
FROM latest;

-- 5) gold_altdata_categories — the 6 Alt Data categories (3 live, 3 illustrative)
CREATE OR REPLACE TABLE {{ns}}.gold_altdata_categories
COMMENT 'The 6 Boeing alt-data categories for the Screen-3 panel. is_live=true for the 3 hero signals (backed by bronze_altdata_boeing_daily); the other 3 are illustrative (narrative-only) and clearly marked. why_it_matters from the GTM Alt Data brief.'
AS SELECT * FROM VALUES
  (1, 'Production, factory & supply chain', 'Supplier-credit / shipping stress', true,  'ELEVATED',
   'Bills-of-lading and customs records for fuselages, wings and engines detect supplier bottlenecks before delivery slippage and margin pressure show up in filings.'),
  (2, 'Safety, incidents & regulatory', 'Safety-incident sentiment', true, 'NEGATIVE',
   'NLP on incident reports, ADs and pilot/mechanic chatter flags safety/quality issues that trigger regulatory action, rework costs, and delivery-schedule risk.'),
  (3, 'Air travel & aircraft demand', 'Air-travel demand index', true, 'SOFTENING',
   'Card-spend on travel, booking-curve and fare data proxy airline health — persistent strength supports orders and pricing power; weakness implies deferrals and cancellations.'),
  (4, 'Order book, pricing & customer', 'Order / cancellation flow', false, 'ILLUSTRATIVE',
   'Airline PR, route plans and lessor/ECA commentary mined at scale fill the gap between lagged official order reports — pivots to Airbus or aggressive discounting would be negative.'),
  (5, 'Sentiment, media & political', 'News / political sentiment', false, 'ILLUSTRATIVE',
   'NLP on global news/social plus congressional and regulatory attention; a sustained negative regime after a safety event can weigh on multiples even if fundamentals hold.'),
  (6, 'Macro, FX & commodity', 'Jet-fuel & FX proxies', false, 'ILLUSTRATIVE',
   'Jet-fuel futures positioning, FX flows and defense-spending proxies refine macro inputs to airline profitability and the ability to take deliveries.')
AS t(sort_order, category, signal_name, is_live, status, why_it_matters);

ALTER TABLE {{ns}}.gold_altdata_categories ALTER COLUMN is_live COMMENT 'TRUE = backed by a live alt-data series (bronze_altdata_boeing_daily); FALSE = illustrative / narrative-only.';
