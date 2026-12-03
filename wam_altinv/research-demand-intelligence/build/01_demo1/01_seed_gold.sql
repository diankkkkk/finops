-- ACME AI Demo Suite — Phase 1 (Demo 1): gold seed + Honeywell hero scenario
-- Idempotent (INSERT OVERWRITE). company_id convention: CO_<ticker>.
-- Hero: Honeywell (CO_HON) — covenant headroom 0.8x->0.5x + 3 consecutive net-sell sessions.
-- Hero analyst: AN001 covers the 3 real-filing names (HON/EMR/PH) -> "three reports already drafted".

-- ---------------------------------------------------------------------
-- covered_universe
-- ---------------------------------------------------------------------
INSERT OVERWRITE ${catalog}.${schema}.covered_universe VALUES
  ('CO_HON','HON','Honeywell International','AN001','Industrials',           date_sub(current_date(), 74),'Buy'),
  ('CO_EMR','EMR','Emerson Electric',      'AN001','Industrials',           date_sub(current_date(), 53),'Hold'),
  ('CO_PH', 'PH', 'Parker Hannifin',       'AN001','Industrials',           date_sub(current_date(), 60),'Buy'),
  ('CO_GE', 'GE', 'GE Aerospace',          'AN002','Aerospace & Defense',   date_sub(current_date(), 31),'Buy'),
  ('CO_MMM','MMM','3M Company',             'AN002','Industrials',           date_sub(current_date(), 22),'Hold'),
  ('CO_ITW','ITW','Illinois Tool Works',   'AN002','Industrials',           date_sub(current_date(), 40),'Hold'),
  ('CO_ETN','ETN','Eaton Corporation',     'AN003','Electrical Equipment',  date_sub(current_date(), 18),'Buy'),
  ('CO_DOV','DOV','Dover Corporation',     'AN003','Industrials',           date_sub(current_date(), 27),'Hold'),
  ('CO_ROK','ROK','Rockwell Automation',   'AN003','Industrials',           date_sub(current_date(), 35),'Sell'),
  ('CO_PNR','PNR','Pentair plc',           'AN003','Industrials',           date_sub(current_date(), 44),'Hold');

-- ---------------------------------------------------------------------
-- client_portfolio_exposure — hero CL0001 long Honeywell + random book
-- ---------------------------------------------------------------------
INSERT OVERWRITE ${catalog}.${schema}.client_portfolio_exposure
SELECT 'CL0001' AS client_id, 'CO_HON' AS company_id, 120.0 AS position_size_mm,
       'Long' AS direction, date_sub(current_date(), 95) AS entry_date
UNION ALL
SELECT c.client_id, u.company_id,
       round(rand() * 180 + 15, 1)                              AS position_size_mm,
       CASE WHEN rand() < 0.7 THEN 'Long' ELSE 'Short' END      AS direction,
       date_sub(current_date(), cast(rand() * 400 + 10 AS int)) AS entry_date
FROM ${catalog}.${schema}.client_master c
CROSS JOIN ${catalog}.${schema}.covered_universe u
WHERE rand() < 0.04
  AND NOT (c.client_id = 'CL0001' AND u.company_id = 'CO_HON');

-- ---------------------------------------------------------------------
-- internal_flow_signal — aggregate from client flow; inject HON net-sell streak
--   rn=1 is most recent. Hero HON: 3 consecutive net-sell sessions, escalating.
-- ---------------------------------------------------------------------
INSERT OVERWRITE ${catalog}.${schema}.internal_flow_signal
WITH base AS (
  SELECT concat('CO_', ticker)                                          AS company_id,
         cast(exec_ts AS date)                                          AS date,
         round(sum(CASE WHEN side = 'Sell' THEN -notional_mm ELSE notional_mm END), 2) AS net,
         count(*)                                                       AS n
  FROM ${catalog}.${schema}.client_flow_executions
  WHERE ticker IS NOT NULL
    AND concat('CO_', ticker) IN (SELECT company_id FROM ${catalog}.${schema}.covered_universe)
    AND cast(exec_ts AS date) >= date_sub(current_date(), 45)
  GROUP BY 1, 2
),
ranked AS (
  SELECT *, row_number() OVER (PARTITION BY company_id ORDER BY date DESC) AS rn FROM base
)
SELECT company_id, date,
  CASE WHEN company_id = 'CO_HON' AND rn <= 3 THEN -1 * (40 + (3 - rn) * 15)
       ELSE net END                                                     AS net_client_flow_mm,
  CASE WHEN company_id = 'CO_HON' AND rn <= 3 THEN (4 - rn)
       WHEN net < 0 THEN 1 ELSE 0 END                                   AS session_count
FROM ranked;

-- ---------------------------------------------------------------------
-- materiality_flags — HON covenant headroom breach is the trigger
--   threshold expressed as % magnitude that makes a change "material".
-- ---------------------------------------------------------------------
INSERT OVERWRITE ${catalog}.${schema}.materiality_flags VALUES
  ('CO_HON','covenant_headroom',         0.80, 0.50, -37.5, 20.0),
  ('CO_HON','net_leverage_debt_ebitda',  2.10, 2.80,  33.3, 20.0),
  ('CO_HON','gross_margin_pct',         38.40,37.10,  -3.4, 20.0),
  ('CO_EMR','organic_sales_growth_pct',  5.20, 6.10,  17.3, 20.0),
  ('CO_EMR','covenant_headroom',         1.10, 1.05,  -4.5, 20.0),
  ('CO_PH', 'segment_operating_margin', 25.30,26.10,   3.2, 20.0),
  ('CO_PH', 'backlog_bn',               10.40,10.90,   4.8, 20.0);

-- ---------------------------------------------------------------------
-- style_guide_examples — house tone/format reference for the LLM
-- ---------------------------------------------------------------------
INSERT OVERWRITE ${catalog}.${schema}.style_guide_examples VALUES
  ('SG1','Initiation: Diversified Industrial — Buy',
   'EXECUTIVE SUMMARY. We initiate coverage with a Buy. The franchise screens attractively on through-cycle margin durability and disciplined capital return. FINANCIAL HIGHLIGHTS. Organic growth of mid-single digits, segment margins expanding ~80bps, free cash flow conversion above 95%. RISK FLAGS. Short-cycle demand softness; FX translation; supply normalization. RECOMMENDATION RATIONALE. Valuation undemanding versus peers given the margin trajectory; we see balanced risk/reward with an asymmetric setup into the next print.'),
  ('SG2','Earnings Update — Hold',
   'EXECUTIVE SUMMARY. We maintain Hold post-print. Results were in line; guidance language was incrementally cautious. FINANCIAL HIGHLIGHTS. Revenue in line, EPS modest beat on buybacks, book-to-bill below 1.0x. RISK FLAGS. Order deceleration; destocking; mix headwinds. RECOMMENDATION RATIONALE. We stay sidelined pending evidence of order stabilization; estimates trimmed modestly.'),
  ('SG3','Credit-Aware Equity Note — Sell',
   'EXECUTIVE SUMMARY. We move to Sell on deteriorating covenant headroom and weakening client flow. FINANCIAL HIGHLIGHTS. Net leverage rising toward covenant thresholds; interest coverage compressing. RISK FLAGS. Covenant headroom compression; refinancing wall; soft end-markets. RECOMMENDATION RATIONALE. Balance-sheet risk is underappreciated; we see downside to consensus as financing costs bite.');
