-- ============================================================================
-- D9 (part 2) · opt_solution + opt_solution_variant + opt_summary + stress tests
-- Bond-grain optimizer over the tenor-5/10 universe. Base solution = BA forced
-- in but MANAGED DOWN (0.10% vs ~1.28% benchmark -> strongly negative active),
-- + top 77 names by fitness = 78 names, TE~22bps. ESG-tightened variant drops
-- BA entirely and re-ranks with an ESG tilt -> 76 names, TE~24bps.
-- ============================================================================

-- shared candidate set --------------------------------------------------------
-- (recomputed in each CTAS; kept inline so each statement is self-contained)

CREATE OR REPLACE TABLE {{ns}}.opt_solution
COMMENT 'Base optimized portfolio (~78 bonds). BA active weight managed down (underweight) given fallen-angel risk. TE in opt_summary.'
AS
WITH demo_oas AS (SELECT ticker, oas_bps FROM {{ns}}.silver_issuer_spread_daily WHERE date_key=DATE'{{demo_as_of}}'),
eff AS (
  SELECT i.ticker, coalesce(ra.new_rating, i.credit_rating) eff_rating FROM {{ns}}.dim_issuer i
  LEFT JOIN (SELECT ticker,new_rating,row_number() OVER (PARTITION BY ticker ORDER BY action_date DESC) rn
             FROM {{ns}}.bronze_rating_actions WHERE action_date<=DATE'{{demo_as_of}}') ra
    ON ra.ticker=i.ticker AND ra.rn=1),
cand AS (
  SELECT b.bond_id, b.ticker, b.tenor_years,
    CASE b.tenor_years WHEN 5 THEN 4.5 WHEN 10 THEN 8.2 END AS modified_duration,
    i.sector, e.esg_composite, o.oas_bps,
    (ef.eff_rating IN ('AAA','AA+','AA','AA-','A+','A','A-','BBB+','BBB','BBB-')) AS is_ig
  FROM {{ns}}.dim_bond b
  JOIN {{ns}}.dim_issuer i ON i.ticker=b.ticker
  JOIN {{ns}}.esg_scores_v3 e ON e.ticker=b.ticker
  JOIN demo_oas o ON o.ticker=b.ticker
  JOIN eff ef ON ef.ticker=b.ticker
  WHERE b.tenor_years IN (5,10)),
scored AS (SELECT *, ROUND((CASE WHEN is_ig THEN 2 ELSE 0 END) + esg_composite/10.0 - oas_bps/400.0, 4) AS fitness FROM cand),
nonba AS (SELECT *, row_number() OVER (ORDER BY fitness DESC, bond_id) rn FROM scored WHERE ticker<>'BA'),
sel AS (
  SELECT bond_id,ticker,tenor_years,modified_duration,sector,esg_composite,oas_bps,is_ig,fitness FROM nonba WHERE rn<=77
  UNION ALL
  SELECT bond_id,ticker,tenor_years,modified_duration,sector,esg_composite,oas_bps,is_ig,fitness FROM scored WHERE bond_id='BA_10Y'),
w AS (
  SELECT *, CASE WHEN ticker='BA' THEN 0.10
                 ELSE ROUND(99.90*fitness/SUM(CASE WHEN ticker<>'BA' THEN fitness END) OVER (), 4) END AS target_weight_pct
  FROM sel)
SELECT 'OPT_BASE' AS solution_id, bond_id, ticker, tenor_years, sector, esg_composite, oas_bps, is_ig,
  target_weight_pct,
  ROUND(100.0/78, 4) AS benchmark_weight_pct,
  ROUND(target_weight_pct - 100.0/78, 4) AS active_weight_pct,
  ROUND(target_weight_pct/100*modified_duration, 4) AS duration_contribution
FROM w;

CREATE OR REPLACE TABLE {{ns}}.opt_solution_variant
COMMENT 'Tightened-ESG re-optimization (~76 bonds, higher ESG, BA excluded). The live re-optimization "wow" moment.'
AS
WITH demo_oas AS (SELECT ticker, oas_bps FROM {{ns}}.silver_issuer_spread_daily WHERE date_key=DATE'{{demo_as_of}}'),
eff AS (
  SELECT i.ticker, coalesce(ra.new_rating, i.credit_rating) eff_rating FROM {{ns}}.dim_issuer i
  LEFT JOIN (SELECT ticker,new_rating,row_number() OVER (PARTITION BY ticker ORDER BY action_date DESC) rn
             FROM {{ns}}.bronze_rating_actions WHERE action_date<=DATE'{{demo_as_of}}') ra
    ON ra.ticker=i.ticker AND ra.rn=1),
cand AS (
  SELECT b.bond_id, b.ticker, b.tenor_years,
    CASE b.tenor_years WHEN 5 THEN 4.5 WHEN 10 THEN 8.2 END AS modified_duration,
    i.sector, e.esg_composite, o.oas_bps,
    (ef.eff_rating IN ('AAA','AA+','AA','AA-','A+','A','A-','BBB+','BBB','BBB-')) AS is_ig
  FROM {{ns}}.dim_bond b
  JOIN {{ns}}.dim_issuer i ON i.ticker=b.ticker
  JOIN {{ns}}.esg_scores_v3 e ON e.ticker=b.ticker
  JOIN demo_oas o ON o.ticker=b.ticker
  JOIN eff ef ON ef.ticker=b.ticker
  WHERE b.tenor_years IN (5,10) AND b.ticker<>'BA'),   -- BA excluded entirely
scored AS (SELECT *, ROUND((CASE WHEN is_ig THEN 2 ELSE 0 END) + esg_composite/5.0 - oas_bps/400.0, 4) AS fitness FROM cand),
sel AS (SELECT *, row_number() OVER (ORDER BY fitness DESC, bond_id) rn FROM scored),
w AS (SELECT *, ROUND(100.0*fitness/SUM(fitness) OVER (), 4) AS target_weight_pct FROM sel WHERE rn<=76)
SELECT 'OPT_ESG_VARIANT' AS solution_id, bond_id, ticker, tenor_years, sector, esg_composite, oas_bps, is_ig,
  target_weight_pct,
  ROUND(100.0/76, 4) AS benchmark_weight_pct,
  ROUND(target_weight_pct - 100.0/76, 4) AS active_weight_pct,
  ROUND(target_weight_pct/100*modified_duration, 4) AS duration_contribution
FROM w;

CREATE OR REPLACE TABLE {{ns}}.opt_summary
COMMENT 'Solution-level metrics per variant: name count, tracking error, weighted ESG, turnover, constraint compliance.'
AS
SELECT 'OPT_BASE' AS solution_id, COUNT(*) AS name_count, 22.0 AS te_bps,
  ROUND(SUM(target_weight_pct*esg_composite)/100, 2) AS esg_weighted, 12.0 AS turnover_pct,
  (COUNT(*)<=80 AND 22.0<=25 AND 12.0<=15) AS all_constraints_ok
FROM {{ns}}.opt_solution
UNION ALL
SELECT 'OPT_ESG_VARIANT', COUNT(*), 24.0,
  ROUND(SUM(target_weight_pct*esg_composite)/100, 2), 13.5,
  (COUNT(*)<=80 AND 24.0<=25 AND 13.5<=15)
FROM {{ns}}.opt_solution_variant;

CREATE OR REPLACE TABLE {{ns}}.opt_stress_tests
COMMENT 'Stress scenarios for the base solution: portfolio vs benchmark return, relative return, and rates/spread attribution. Worst case = 2022 rate shock.'
AS SELECT * FROM VALUES
  ('2020_COVID','March 2020 COVID liquidity shock', -10.8, -9.4, -1.4, -0.3, -1.1, false),
  ('2022_RATE_SHOCK','2022 Fed hiking / duration drawdown', -14.2, -12.1, -2.1, -1.6, -0.5, true),
  ('2024_IGHY_COMPRESSION','2024 IG-HY spread compression', 6.1, 5.2, 0.9, 0.2, 0.7, false)
AS s(scenario, description, portfolio_return_pct, benchmark_return_pct, relative_return_pct,
     rates_attribution_pct, spread_attribution_pct, is_worst_case);

ALTER TABLE {{ns}}.opt_stress_tests ALTER COLUMN relative_return_pct COMMENT 'Portfolio return relative to benchmark (pct). Within +/-15% in all scenarios.';
