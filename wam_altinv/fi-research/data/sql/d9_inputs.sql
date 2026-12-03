-- ============================================================================
-- D9 (part 1) · esg_scores_v3 + live_holdings — certified construction inputs.
-- Both carry certified flags + UC lineage references (the "show me the data
-- behind this" / certified-badge moment on Screen 4).
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.esg_scores_v3
COMMENT 'Per-issuer ESG scores (E/S/G + composite, 0-10), certified. Drives the ESG-overlay optimization on Screen 4.'
AS
SELECT
  i.ticker, i.sector,
  ROUND(CASE i.sector WHEN 'Energy' THEN 3.8 WHEN 'Utilities' THEN 5.2 WHEN 'Industrials' THEN 5.5
             WHEN 'Financials' THEN 6.4 WHEN 'TMT' THEN 7.3 ELSE 5.8 END
        + (pmod(abs(hash(i.ticker)),20)-10)/20.0, 2)                         AS env_score,
  ROUND(CASE i.sector WHEN 'TMT' THEN 7.0 WHEN 'Financials' THEN 6.2 ELSE 6.0 END
        + (pmod(abs(hash(concat(i.ticker,'s'))),20)-10)/20.0, 2)             AS soc_score,
  ROUND(CASE WHEN i.ticker='BA' THEN 4.2 ELSE 6.5 END
        + (pmod(abs(hash(concat(i.ticker,'g'))),16)-8)/20.0, 2)              AS gov_score,
  ROUND(CASE i.sector WHEN 'Energy' THEN 4.2 WHEN 'Utilities' THEN 5.4 WHEN 'Industrials' THEN 5.6
             WHEN 'Financials' THEN 6.3 WHEN 'TMT' THEN 7.1 ELSE 5.9 END
        + CASE WHEN i.ticker='BA' THEN -1.1 ELSE 0 END
        + (pmod(abs(hash(i.ticker)),24)-12)/20.0, 2)                         AS esg_composite,
  true                              AS is_certified,
  'ESG Data Committee'              AS certified_by,
  DATE'{{demo_as_of}}'              AS certified_date,
  '{{ns}}.esg_scores_v3'            AS lineage_source
FROM {{ns}}.dim_issuer i;

ALTER TABLE {{ns}}.esg_scores_v3 ALTER COLUMN esg_composite COMMENT 'Weighted ESG composite (0-10). BA depressed by governance (post-events). Energy lowest.';
ALTER TABLE {{ns}}.esg_scores_v3 ALTER COLUMN is_certified COMMENT 'Certified-data badge for the construction inputs.';

CREATE OR REPLACE TABLE {{ns}}.live_holdings
COMMENT 'Current construction-book holdings (the optimizer input / "before" state), bond grain, with certified + UC lineage references.'
AS
WITH cand AS (
  SELECT b.bond_id, b.ticker, b.tenor_years,
         CASE b.tenor_years WHEN 2 THEN 1.9 WHEN 5 THEN 4.5 WHEN 10 THEN 8.2 ELSE 17.5 END AS modified_duration,
         i.sector
  FROM {{ns}}.dim_bond b JOIN {{ns}}.dim_issuer i ON i.ticker=b.ticker
  WHERE b.tenor_years IN (5,10)
)
SELECT
  bond_id, ticker, tenor_years, modified_duration, sector,
  ROUND(100.0/COUNT(*) OVER (), 4)                       AS current_weight_pct,
  true                                                   AS is_certified,
  'UC lineage: dim_bond → bronze_bond_pricing_daily'     AS lineage_ref,
  DATE'{{demo_as_of}}'                                   AS as_of_date
FROM cand;

ALTER TABLE {{ns}}.live_holdings ALTER COLUMN lineage_ref COMMENT 'UC lineage reference for the construction input book.';
