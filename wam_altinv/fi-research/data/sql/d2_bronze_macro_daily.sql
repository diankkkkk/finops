-- ============================================================================
-- D2 · bronze_macro_daily — REAL market & macro context (keyless FRED).
-- Source CSV staged at /Volumes/.../fi_demo/staging/macro.csv (data/fetch_fred.py).
-- One row per business day {{start_date}}..{{demo_as_of}}. OAS in bps; yields/slope as
-- noted. MOVE is a synthesized proxy (FRED has no MOVE). Idempotent CTAS.
-- NOTE: ICE BofA OAS series (BBB/AAA/HY) returned only ~3yr keyless, so
-- 2023-01..2023-06 OAS values are back-filled flat (before the Boeing arcs).
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.bronze_macro_daily
COMMENT 'Daily market & macro context from FRED (real): IG/HY credit OAS, UST 2y/10y, 2s10s slope, VIX, and a synthesized MOVE proxy. Join key date_key -> dim_date.'
AS
SELECT
  CAST(observation_date AS DATE)   AS date_key,
  CAST(bbb_oas_bps   AS DOUBLE)    AS bbb_oas_bps,
  CAST(aaa_oas_bps   AS DOUBLE)    AS aaa_oas_bps,
  CAST(hy_oas_bps    AS DOUBLE)    AS hy_oas_bps,
  CAST(ust_2y_pct    AS DOUBLE)    AS ust_2y_pct,
  CAST(ust_10y_pct   AS DOUBLE)    AS ust_10y_pct,
  CAST(slope_2s10s_bps AS DOUBLE)  AS slope_2s10s_bps,
  CAST(vix           AS DOUBLE)    AS vix,
  CAST(move_proxy    AS DOUBLE)    AS move_proxy
FROM read_files(
  '{{vol}}/staging/macro.csv',
  format => 'csv', header => 'true'
);

ALTER TABLE {{ns}}.bronze_macro_daily ALTER COLUMN date_key COMMENT 'Business day — FK to dim_date.date_key.';
ALTER TABLE {{ns}}.bronze_macro_daily ALTER COLUMN bbb_oas_bps COMMENT 'ICE BofA US Corp BBB option-adjusted spread (bps). FRED BAMLC0A4CBBB.';
ALTER TABLE {{ns}}.bronze_macro_daily ALTER COLUMN aaa_oas_bps COMMENT 'ICE BofA US Corp AAA OAS (bps). FRED BAMLC0A1CAAA.';
ALTER TABLE {{ns}}.bronze_macro_daily ALTER COLUMN hy_oas_bps COMMENT 'ICE BofA US High Yield OAS (bps). FRED BAMLH0A0HYM2.';
ALTER TABLE {{ns}}.bronze_macro_daily ALTER COLUMN ust_2y_pct COMMENT 'UST 2Y constant-maturity yield (pct). FRED DGS2.';
ALTER TABLE {{ns}}.bronze_macro_daily ALTER COLUMN ust_10y_pct COMMENT 'UST 10Y constant-maturity yield (pct). FRED DGS10.';
ALTER TABLE {{ns}}.bronze_macro_daily ALTER COLUMN slope_2s10s_bps COMMENT '10Y-2Y curve slope (bps). FRED T10Y2Y.';
ALTER TABLE {{ns}}.bronze_macro_daily ALTER COLUMN vix COMMENT 'CBOE VIX index level. FRED VIXCLS.';
ALTER TABLE {{ns}}.bronze_macro_daily ALTER COLUMN move_proxy COMMENT 'SYNTHESIZED MOVE proxy = 80 + 750*rolling-20d stdev of daily 10Y yield change. MOVE is proprietary / not on FRED.';
