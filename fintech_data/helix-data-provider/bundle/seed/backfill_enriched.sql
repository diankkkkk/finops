-- Backfill equity_universe_enriched from 40 curated mega-caps to the full 503-name
-- universe, so the /assets screener has a realistic mid-cap population (the
-- "mid-cap quality + low vol" demo flow needs more than the 40 mega-caps).
--
-- Provenance / reproducibility only: the committed seed parquet
-- (bundle/seed/data/equity_universe_enriched.parquet) already contains the 503
-- rows this produces, and install.sh loads that parquet directly. This script
-- documents HOW the 463 synthetic rows were generated and can regenerate them.
--
-- The 463 rows are the tickers present in equity_universe but missing from the
-- 40 curated enriched rows. All values are DETERMINISTIC per ticker (Spark
-- hash(ticker, salt) → uniform), so reruns are stable, and the WHERE NOT EXISTS
-- guard makes it idempotent. Distributions follow the documented design:
--   mkt cap $2–80B (skewed to mid), Irwin-Hall-ish factor z-scores (value +0.15,
--   low_vol −0.05 tilt), ESG AA→CCC (~3/6/26/30/25/10%), sector-driven carbon,
--   holders rotated through the same 10 institutions as the curated rows.
--
-- Run (against the flat schema; defaults to e2-demo-west):
--   python bundle/seed/run_sql.py bundle/seed/backfill_enriched.sql \
--     --profile e2-demo-west --warehouse 75fd8278393d07eb

INSERT INTO __CATALOG__.__SCHEMA__.equity_universe_enriched (
  ticker, name, sector, sub_industry, mkt_cap_usd_b, employees_k, hq_city, hq_country,
  founded, factor_quality, factor_momentum, factor_value, factor_low_vol,
  esg_letter, esg_score, climate_letter, carbon_intensity_t_per_m_rev, last_close,
  pct_chg_1d, pct_chg_1w, pct_chg_1m, pct_chg_ytd,
  top_holder_1, top_holder_1_pct, top_holder_2, top_holder_2_pct, top_holder_3, top_holder_3_pct
)
WITH src AS (
  SELECT
    u.ticker, u.name, u.sector, u.sub_industry, u.headquarters,
    pmod(hash(u.ticker,  11), 100000) / 100000.0 AS a,
    pmod(hash(u.ticker,  22), 100000) / 100000.0 AS b,
    pmod(hash(u.ticker,  33), 100000) / 100000.0 AS c,
    pmod(hash(u.ticker,  44), 100000) / 100000.0 AS d,
    pmod(hash(u.ticker,  55), 100000) / 100000.0 AS e,
    pmod(hash(u.ticker,  66), 100000) / 100000.0 AS f,
    pmod(hash(u.ticker,  77), 100000) / 100000.0 AS g,
    pmod(hash(u.ticker,  88), 100000) / 100000.0 AS h,
    pmod(hash(u.ticker,  99), 100000) / 100000.0 AS i,
    pmod(hash(u.ticker, 111), 100000) / 100000.0 AS j,
    pmod(hash(u.ticker,   7), 10)                 AS hidx
  FROM __CATALOG__.__SCHEMA__.equity_universe u
  WHERE NOT EXISTS (
    SELECT 1 FROM __CATALOG__.__SCHEMA__.equity_universe_enriched e WHERE e.ticker = u.ticker
  )
),
holders AS (
  SELECT array(
    'Vanguard Group','BlackRock','State Street','Fidelity Management','Geode Capital',
    'T. Rowe Price','Capital Research','Northern Trust','Wellington Management','Bank of America'
  ) AS hr
)
SELECT
  src.ticker,
  src.name,
  src.sector,
  src.sub_industry,
  -- mkt cap $2–80B, skewed toward mid-cap (median ~$15B)
  round(CASE WHEN a < 0.227 THEN 2  + (a / 0.227) * 8
             WHEN a < 0.711 THEN 10 + ((a - 0.227) / 0.484) * 40
             ELSE                52 + ((a - 0.711) / 0.289) * 28 END, 1)            AS mkt_cap_usd_b,
  round(5 + a * 800, 1)                                                            AS employees_k,
  trim(split(src.headquarters, ',')[0])                                            AS hq_city,
  'US'                                                                             AS hq_country,
  cast(1880 + floor(b * 135) AS int)                                               AS founded,
  -- Irwin-Hall (sum of 4 uniforms) → bell-ish z-score, scaled to ~[-1.6,1.6]
  round((b + c + d + e - 2.0) * 0.8, 2)                                            AS factor_quality,
  round((c + d + e + f - 2.0) * 0.8, 2)                                            AS factor_momentum,
  round((d + e + f + g - 2.0) * 0.8 + 0.15, 2)                                     AS factor_value,
  round((e + f + g + h - 2.0) * 0.8 - 0.05, 2)                                     AS factor_low_vol,
  CASE WHEN f < 0.03 THEN 'AA' WHEN f < 0.09 THEN 'A' WHEN f < 0.35 THEN 'BBB'
       WHEN f < 0.65 THEN 'BB' WHEN f < 0.90 THEN 'B'  ELSE 'CCC' END              AS esg_letter,
  CASE WHEN f < 0.03 THEN round(18 + g * 7, 0)  WHEN f < 0.09 THEN round(22 + g * 8, 0)
       WHEN f < 0.35 THEN round(28 + g * 8, 0)  WHEN f < 0.65 THEN round(33 + g * 9, 0)
       WHEN f < 0.90 THEN round(40 + g * 8, 0)  ELSE round(45 + g * 10, 0) END     AS esg_score,
  CASE WHEN g < 0.16 THEN 'A' WHEN g < 0.46 THEN 'B' WHEN g < 0.74 THEN 'C'
       WHEN g < 0.90 THEN 'D' ELSE 'F' END                                         AS climate_letter,
  round(CASE WHEN src.sector IN ('Energy','Utilities','Materials') THEN 150 + h * 495
             WHEN src.sector IN ('Information Technology','Financials','Communication Services') THEN 3 + h * 60
             ELSE 40 + h * 160 END, 0)                                             AS carbon_intensity_t_per_m_rev,
  round(15 + i * 385, 2)                                                           AS last_close,
  round((d - 0.5) * 8, 1)                                                          AS pct_chg_1d,
  round((c - 0.5) * 16, 1)                                                         AS pct_chg_1w,
  round((b - 0.5) * 30, 1)                                                         AS pct_chg_1m,
  round(-35 + j * 95, 1)                                                           AS pct_chg_ytd,
  element_at(holders.hr, src.hidx + 1)                                             AS top_holder_1,
  round(7 + a * 2, 2)                                                              AS top_holder_1_pct,
  element_at(holders.hr, pmod(src.hidx + 1, 10) + 1)                               AS top_holder_2,
  round(5 + b * 2, 2)                                                              AS top_holder_2_pct,
  element_at(holders.hr, pmod(src.hidx + 2, 10) + 1)                               AS top_holder_3,
  round(3 + c * 2, 2)                                                              AS top_holder_3_pct
FROM src CROSS JOIN holders;
