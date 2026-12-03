-- ============================================================================
-- D8 · strategy_holdings + client_ips_table (Screens 2 + 4).
-- BA is held ONLY in the flagged STRAT_ACTDUR (IG-only mandate) across 3 lots
-- (~2.6%). Each holding's effective rating is taken AS OF DEMO_AS_OF from the
-- latest rating action -> BA reads BB+ (HY) on demo day, breaching IG-only.
-- ============================================================================

-- effective rating per issuer as of DEMO_AS_OF (latest rating action, else static)
-- holdings -----------------------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.strategy_holdings
COMMENT 'Positions per strategy. BA is held only in STRAT_ACTDUR (flagged, IG-only) across 3 lots. eff_rating = rating as of DEMO_AS_OF; is_ig=false for BA on demo day (fallen angel) -> drives the IG-only breach.'
AS
WITH eff AS (
  SELECT i.ticker, i.sector,
         coalesce(ra.new_rating, i.credit_rating) AS eff_rating
  FROM {{ns}}.dim_issuer i
  LEFT JOIN (
    SELECT ticker, new_rating,
           row_number() OVER (PARTITION BY ticker ORDER BY action_date DESC) rn
    FROM {{ns}}.bronze_rating_actions WHERE action_date <= DATE'{{demo_as_of}}'
  ) ra ON ra.ticker = i.ticker AND ra.rn = 1
),
raw AS (
  -- STRAT_ACTDUR: BA as 3 explicit lots (2.6% total)
  SELECT 'STRAT_ACTDUR' strategy_id, 'BA' ticker, 'BA_5Y'  bond_id, 1 lot_seq, 1.10 weight_pct FROM (SELECT 1)
  UNION ALL SELECT 'STRAT_ACTDUR','BA','BA_10Y',2, 0.90 FROM (SELECT 1)
  UNION ALL SELECT 'STRAT_ACTDUR','BA','BA_30Y',3, 0.60 FROM (SELECT 1)
  -- STRAT_ACTDUR: 27 other corporates, equal share of remaining 97.4%
  UNION ALL SELECT 'STRAT_ACTDUR', ticker, NULL, NULL, ROUND(97.4/27, 4)
            FROM {{ns}}.dim_issuer WHERE is_bdc=false AND ticker<>'BA'
  -- STRAT_PC: 16 BDCs
  UNION ALL SELECT 'STRAT_PC', ticker, NULL, NULL, ROUND(100.0/16, 4)
            FROM {{ns}}.dim_issuer WHERE is_bdc=true
  -- STRAT_INDEX: everything except BA
  UNION ALL SELECT 'STRAT_INDEX', ticker, NULL, NULL, ROUND(100.0/43, 4)
            FROM {{ns}}.dim_issuer WHERE ticker<>'BA'
  -- STRAT_TGTDATE: corporates except BA
  UNION ALL SELECT 'STRAT_TGTDATE', ticker, NULL, NULL, ROUND(100.0/27, 4)
            FROM {{ns}}.dim_issuer WHERE is_bdc=false AND ticker<>'BA'
  -- STRAT_ESG: corporates except BA and Energy (screened out)
  UNION ALL SELECT 'STRAT_ESG', ticker, NULL, NULL, ROUND(100.0/24, 4)
            FROM {{ns}}.dim_issuer WHERE is_bdc=false AND ticker<>'BA' AND sector<>'Energy'
)
SELECT
  concat(r.strategy_id,'_',r.ticker,'_',coalesce(CAST(r.lot_seq AS STRING),'0')) AS holding_id,
  r.strategy_id, r.ticker, r.bond_id, r.lot_seq, r.weight_pct,
  ROUND(s.aum_musd * r.weight_pct/100, 3)        AS par_musd,
  ROUND(s.aum_musd * r.weight_pct/100 * 0.99, 3) AS market_value_musd,
  e.sector, e.eff_rating,
  (e.eff_rating IN ('AAA','AA+','AA','AA-','A+','A','A-','BBB+','BBB','BBB-')) AS is_ig
FROM raw r
JOIN {{ns}}.dim_strategy s ON s.strategy_id = r.strategy_id
JOIN eff e ON e.ticker = r.ticker;

ALTER TABLE {{ns}}.strategy_holdings ALTER COLUMN strategy_id COMMENT 'FK to dim_strategy.';
ALTER TABLE {{ns}}.strategy_holdings ALTER COLUMN eff_rating COMMENT 'Issuer rating as of DEMO_AS_OF (latest rating action). BA=BB+ on demo day.';
ALTER TABLE {{ns}}.strategy_holdings ALTER COLUMN is_ig COMMENT 'TRUE if eff_rating is investment grade. FALSE for BA on demo day -> IG-only breach.';

-- IPS / mandate rules --------------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.client_ips_table
COMMENT 'Per-strategy mandate constraints (IPS). STRAT_ACTDUR carries the IG-only mandate that BA breaches; all strategies have duration band / TE / turnover / name caps.'
AS SELECT * FROM VALUES
  ('STRAT_ACTDUR','IG_ONLY','No sub-investment-grade holdings permitted', 0.0, 'pct_hy', '<='),
  ('STRAT_ACTDUR','DURATION_BAND','Effective duration within +/-0.30y of benchmark', 0.30, 'years', '<='),
  ('STRAT_ACTDUR','TE_MAX','Tracking error ceiling', 60.0, 'bps', '<='),
  ('STRAT_ACTDUR','NAME_CAP','Max single-issuer active weight', 5.0, 'pct', '<='),
  ('STRAT_ACTDUR','TURNOVER_MAX','Annualized turnover ceiling', 15.0, 'pct', '<='),
  ('STRAT_INDEX','TE_MAX','Tracking error ceiling (index)', 25.0, 'bps', '<='),
  ('STRAT_INDEX','DURATION_BAND','Duration within +/-0.10y of Agg', 0.10, 'years', '<='),
  ('STRAT_TGTDATE','DURATION_BAND','Glidepath duration band', 0.50, 'years', '<='),
  ('STRAT_ESG','ESG_MIN','Minimum weighted ESG score', 6.0, 'score', '>='),
  ('STRAT_ESG','IG_ONLY','No sub-investment-grade holdings permitted', 0.0, 'pct_hy', '<='),
  ('STRAT_PC','NAME_CAP','Max single-BDC weight', 8.0, 'pct', '<=')
AS c(strategy_id, constraint_type, description, threshold_value, unit, operator);

ALTER TABLE {{ns}}.client_ips_table ALTER COLUMN constraint_type COMMENT 'Constraint kind: IG_ONLY, DURATION_BAND, TE_MAX, NAME_CAP, TURNOVER_MAX, ESG_MIN.';
