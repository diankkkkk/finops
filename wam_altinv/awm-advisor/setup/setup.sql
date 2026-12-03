-- ============================================================================
-- AWM Advisor — Idempotent demo setup
-- ============================================================================
-- Rebuilds every Unity Catalog object the app reads, seeded with SYNTHETIC data
-- (no real customers or PII — issuer/ticker names are public market reference
-- data). Safe to re-run: catalog/schema use IF NOT EXISTS and every table uses
-- CREATE OR REPLACE, so a second run simply rebuilds from scratch.
--
-- Target location `ahtsa.awm` matches the table references hardcoded in
-- config/queries/*.sql. If you relocate the data, update those queries too.
--
-- Prereqs: privilege to CREATE CATALOG on the metastore (or pre-create `ahtsa`
-- and grant CREATE SCHEMA), and a running SQL warehouse.
-- Run via the bundle job `awm_advisor_setup` (resources/setup_teardown.yml)
-- or paste into a SQL editor / statement-execution runner.
-- ============================================================================

CREATE CATALOG IF NOT EXISTS ahtsa;
CREATE SCHEMA  IF NOT EXISTS ahtsa.awm;

-- ---------------------------------------------------------------------------
-- Advisors — sidebar picker
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.advisors AS
SELECT * FROM VALUES
  ('ADV001','Jordan Avery','Managing Director, AWM','Jordan','Avery',1),
  ('ADV002','Morgan Ellis','Director, AWM','Morgan','Ellis',2)
AS t(advisor_id, full_name, title, first_name, last_name, rank_order);

-- ---------------------------------------------------------------------------
-- Clients — synthetic UHNW/HNW book (used for AUM joins)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.clients AS
SELECT
  client_id, client_name, tier, risk_profile, advisor_id,
  CAST(total_aum AS DOUBLE) AS total_aum
FROM VALUES
  ('C001','Robert Weinstein','UHNW','Growth',  'ADV001', 48200000),
  ('C002','Sarah Chen',      'UHNW','Balanced','ADV001', 31500000),
  ('C003','James Park',      'HNW', 'Income',  'ADV001', 22100000),
  ('C004','Elena Vasquez',   'HNW', 'Growth',  'ADV001', 18700000),
  ('C005','David Kim',       'HNW', 'Balanced','ADV001', 15300000),
  ('C051','Alan Whitfield',  'HNW', 'Growth',  'ADV002', 12400000)
AS t(client_id, client_name, tier, risk_profile, advisor_id, total_aum);

-- ---------------------------------------------------------------------------
-- Portfolio summary — 4 KPI stat cards
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_app_portfolio_summary AS
SELECT
  advisor_id,
  CAST(total_aum AS DOUBLE)          AS total_aum,
  CAST(perf_vs_bench_pct AS DOUBLE)  AS perf_vs_bench_pct,
  CAST(drift_count AS INT)           AS drift_count,
  CAST(clients_at_risk AS INT)       AS clients_at_risk,
  CAST(qtd_aum_change AS DOUBLE)     AS qtd_aum_change
FROM VALUES
  -- query negates perf_vs_bench_pct, so store -1.8 to display +1.8
  ('ADV001', 2420000000, -1.8, 3, 2, 1.4),
  ('ADV002',  310000000, -0.6, 1, 1, 0.9)
AS t(advisor_id, total_aum, perf_vs_bench_pct, drift_count, clients_at_risk, qtd_aum_change);

-- ---------------------------------------------------------------------------
-- Asset allocation — donut chart
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_app_asset_allocation AS
SELECT advisor_id, asset_class, CAST(pct_of_portfolio AS DOUBLE) AS pct_of_portfolio
FROM VALUES
  ('ADV001','Private Equity',   32.0),
  ('ADV001','High Yield',       24.0),
  ('ADV001','Public Equities',  20.0),
  ('ADV001','Private Credit',   18.0),
  ('ADV001','ETFs',              6.0),
  ('ADV002','Public Equities',  55.0),
  ('ADV002','ETFs',             25.0),
  ('ADV002','High Yield',       20.0)
AS t(advisor_id, asset_class, pct_of_portfolio);

-- ---------------------------------------------------------------------------
-- Performance vs benchmark — daily cumulative return area chart (~9 months)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_app_performance_timeseries AS
WITH days AS (
  SELECT posexplode(sequence(DATE'2025-05-05', DATE'2026-02-06', INTERVAL 1 DAY)) AS (n, d)
)
SELECT
  'ADV001' AS advisor_id,
  d        AS date,
  CAST(ROUND(0.067 * (n / 278.0) + 0.006 * sin(n / 21.0), 5) AS DOUBLE) AS portfolio_return,
  CAST(ROUND(0.085 * (n / 278.0) + 0.008 * sin(n / 19.0), 5) AS DOUBLE) AS benchmark_return
FROM days;

-- ---------------------------------------------------------------------------
-- Top 10 holdings table
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_app_top_holdings AS
SELECT
  advisor_id, holding_id, name, asset_class,
  CAST(aum AS DOUBLE) AS aum,
  CAST(pct_of_portfolio AS DOUBLE) AS pct_of_portfolio,
  CAST(ytd_return AS DOUBLE) AS ytd_return
FROM VALUES
  ('ADV001','blackstone-pe-sc4','Blackstone PE Strategic Capital IV','Private Equity', 312.0, 12.9,  8.4),
  ('ADV001','kkr-infra-iv',     'KKR Infrastructure IV',             'Private Equity', 268.0, 11.1, 10.2),
  ('ADV001','ares-direct-lend', 'Ares Capital Direct Lending',       'Private Credit', 221.0,  9.1,  6.7),
  ('ADV001','owl-rock-tech',    'Owl Rock Technology Finance',       'Private Credit', 176.0,  7.3,  5.9),
  ('ADV001','apollo-hybrid-val','Apollo Hybrid Value',               'Private Credit', 151.0,  6.2,  7.1),
  ('ADV001','hca-hlt-hy',       'HCA Healthcare HY Notes',           'High Yield',     143.0,  5.9,  4.3),
  ('ADV001','ford-motor-hy',    'Ford Motor Credit HY',              'High Yield',     118.0,  4.9,  3.1),
  ('ADV001','nvda-eq',          'NVIDIA Corp.',                      'Public Equities',209.0,  8.6, 41.2),
  ('ADV001','aapl-eq',          'Apple Inc.',                        'Public Equities',167.0,  6.9, 14.7),
  ('ADV001','spy-etf',          'SPDR S&P 500 ETF',                  'ETFs',           145.0,  6.0, 12.3)
AS t(advisor_id, holding_id, name, asset_class, aum, pct_of_portfolio, ytd_return);

-- ---------------------------------------------------------------------------
-- Holdings list — Documents left panel
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_app_holdings_list AS
SELECT
  advisor_id, holding_id, name, asset_class, strategy,
  CAST(aum AS DOUBLE) AS aum, risk_flag
FROM VALUES
  ('ADV001','blackstone-pe-sc4','Blackstone PE Strategic Capital IV','Private Equity','Buyout / Secondaries', 312.0,'alert'),
  ('ADV001','ford-motor-hy',    'Ford Motor Credit HY',              'High Yield',    'Corporate HY',         118.0,'watch'),
  ('ADV001','kkr-infra-iv',     'KKR Infrastructure IV',             'Private Equity','Core Infrastructure',  268.0,'none'),
  ('ADV001','ares-direct-lend', 'Ares Capital Direct Lending',       'Private Credit','Direct Lending',       221.0,'none'),
  ('ADV001','owl-rock-tech',    'Owl Rock Technology Finance',       'Private Credit','Tech Direct Lending',  176.0,'none'),
  ('ADV001','apollo-hybrid-val','Apollo Hybrid Value',               'Private Credit','Hybrid Capital',       151.0,'none'),
  ('ADV001','hca-hlt-hy',       'HCA Healthcare HY Notes',           'High Yield',    'Corporate HY',         143.0,'none'),
  ('ADV001','nvda-eq',          'NVIDIA Corp.',                      'Public Equities','Large Cap Growth',    209.0,'none'),
  ('ADV001','aapl-eq',          'Apple Inc.',                        'Public Equities','Large Cap Core',      167.0,'none'),
  ('ADV001','spy-etf',          'SPDR S&P 500 ETF',                  'ETFs',          'Passive Index',        145.0,'none')
AS t(advisor_id, holding_id, name, asset_class, strategy, aum, risk_flag);

-- ---------------------------------------------------------------------------
-- Account-level IPS drift (backs Drift Analysis + concentration heatmap)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_account_ips_drift AS
SELECT
  advisor_id, client_id, client_name, account_id, account_name,
  CAST(total_account_value AS DOUBLE)   AS total_account_value,
  asset_class,
  CAST(actual_market_value AS DOUBLE)   AS actual_market_value,
  CAST(actual_allocation_pct AS DOUBLE) AS actual_allocation_pct,
  CAST(target_allocation_pct AS DOUBLE) AS target_allocation_pct,
  CAST(min_allocation_pct AS DOUBLE)    AS min_allocation_pct,
  CAST(max_allocation_pct AS DOUBLE)    AS max_allocation_pct,
  CAST(target_market_value AS DOUBLE)   AS target_market_value,
  CAST(min_market_value AS DOUBLE)      AS min_market_value,
  CAST(max_market_value AS DOUBLE)      AS max_market_value,
  CAST(drift_from_target_pct AS DOUBLE) AS drift_from_target_pct,
  drift_status,
  CAST(band_distance_pct AS DOUBLE)     AS band_distance_pct,
  CAST(rebalance_to_band AS DOUBLE)     AS rebalance_to_band,
  CAST(rebalance_to_target AS DOUBLE)   AS rebalance_to_target,
  risk_profile, drift_severity
FROM VALUES
  -- Robert Weinstein — overweight Private Credit (two accounts)
  ('ADV001','C001','Robert Weinstein','A-3821','Weinstein — Growth Trust', 24000000,'Private Credit',  5760000, 24.0,15.0,10.0,20.0, 3600000,2400000,4800000,  9.0,'Over Band',  4.0, 960000, 2160000,'Growth','high'),
  ('ADV001','C001','Robert Weinstein','A-3821','Weinstein — Growth Trust', 24000000,'Public Equities', 7680000, 32.0,40.0,35.0,50.0, 9600000,8400000,12000000,-8.0,'Under Band', 3.0, 720000,-1920000,'Growth','medium'),
  ('ADV001','C001','Robert Weinstein','A-7104','Weinstein — Family LP',    24200000,'Private Credit',  5566000, 23.0,15.0,10.0,20.0, 3630000,2420000,4840000,  8.0,'Over Band',  3.0, 726000, 1936000,'Growth','high'),
  ('ADV001','C001','Robert Weinstein','A-7104','Weinstein — Family LP',    24200000,'High Yield',      4356000, 18.0,20.0,15.0,25.0, 4840000,3630000,6050000, -2.0,'Within Band',0.0,      0,-484000,'Growth','low'),
  -- Sarah Chen — overweight High Yield
  ('ADV001','C002','Sarah Chen','A-4410','Chen — Balanced',               31500000,'High Yield',      9450000, 30.0,20.0,15.0,25.0, 6300000,4725000,7875000, 10.0,'Over Band',  5.0,1575000, 3150000,'Balanced','high'),
  ('ADV001','C002','Sarah Chen','A-4410','Chen — Balanced',               31500000,'Public Equities', 8820000, 28.0,35.0,30.0,45.0,11025000,9450000,14175000,-7.0,'Under Band', 2.0, 630000,-2205000,'Balanced','medium'),
  -- James Park — mild equities drift
  ('ADV001','C003','James Park','A-5567','Park — Income',                 22100000,'Public Equities', 5083000, 23.0,20.0,15.0,25.0, 4420000,3315000,5525000,  3.0,'Within Band',0.0,      0, 663000,'Income','low'),
  ('ADV001','C003','James Park','A-5567','Park — Income',                 22100000,'High Yield',      6188000, 28.0,25.0,20.0,30.0, 5525000,4420000,6630000,  3.0,'Within Band',0.0,      0, 663000,'Income','low'),
  -- Elena Vasquez — overweight PE
  ('ADV001','C004','Elena Vasquez','A-6689','Vasquez — Growth',           18700000,'Private Equity',  6919000, 37.0,30.0,25.0,35.0, 5610000,4675000,6545000,  7.0,'Over Band',  2.0, 374000, 1309000,'Growth','medium'),
  ('ADV001','C004','Elena Vasquez','A-6689','Vasquez — Growth',           18700000,'Private Credit',  2618000, 14.0,15.0,10.0,20.0, 2805000,1870000,3740000, -1.0,'Within Band',0.0,      0,-187000,'Growth','low'),
  -- David Kim — within band
  ('ADV001','C005','David Kim','A-7790','Kim — Balanced',                 15300000,'Public Equities', 5814000, 38.0,40.0,35.0,45.0, 6120000,5355000,6885000, -2.0,'Within Band',0.0,      0,-306000,'Balanced','low'),
  ('ADV001','C005','David Kim','A-7790','Kim — Balanced',                 15300000,'High Yield',      3060000, 20.0,20.0,15.0,25.0, 3060000,2295000,3825000,  0.0,'Within Band',0.0,      0,      0,'Balanced','none')
AS t(advisor_id, client_id, client_name, account_id, account_name, total_account_value, asset_class,
     actual_market_value, actual_allocation_pct, target_allocation_pct, min_allocation_pct, max_allocation_pct,
     target_market_value, min_market_value, max_market_value, drift_from_target_pct, drift_status,
     band_distance_pct, rebalance_to_band, rebalance_to_target, risk_profile, drift_severity);

-- ---------------------------------------------------------------------------
-- Unified signals — full rationale text (joined by alerts.sql)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_unified_signals AS
SELECT * FROM VALUES
  ('SIG-TCPC-001','BlackRock TCP Capital (TCPC) reported an 18.8% NAV per share decline in Q4 2025 to $7.07, driven by realized and unrealized losses across six issuers. Non-accruals rose to 9.7% of the portfolio at cost and net regulatory leverage climbed to 1.41x. The board cut the Q1 2026 dividend to $0.17.'),
  ('SIG-AMT-001','American Tower (AMT) raised its full-year AFFO and EBITDA outlook on strong operational performance, favorable FX, and straight-line tailwinds. Positive signal; no advisor action required.'),
  ('SIG-UNH-001','UnitedHealth Group (UNH) Q3 2025 diluted EPS fell 60% year over year to $2.59 as the medical care ratio surged 470 bps to 89.9%. Consolidated earnings from operations declined 50%.')
AS t(signal_id, rationale);

-- ---------------------------------------------------------------------------
-- App alerts — Active Alerts feed + Agent Orchestration
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_app_alerts AS
SELECT
  signal_id, symbol, company_name,
  CAST(signal_date AS DATE) AS signal_date,
  source_type, source_description, sentiment,
  CAST(severity_score AS DOUBLE) AS severity_score,
  CAST(advisor_action_needed AS BOOLEAN) AS advisor_action_needed,
  signal_type, signal,
  CAST(signal_value AS DOUBLE) AS signal_value,
  CAST(total_exposure AS DOUBLE) AS total_exposure,
  rationale, advisor_id
FROM VALUES
  ('SIG-TCPC-001','TCPC','BlackRock TCP Capital Corp.','2026-02-27','sec_filing_8-K','8-K — NAV Collapse & Credit Event','Negative',0.94,true, 'Credit Event','NAV per share -18.8% QoQ', -18.8, 41200000,'NAV per share fell 18.8% in Q4 2025; non-accruals at 9.7%.','ADV001'),
  ('SIG-AMT-001', 'AMT', 'American Tower Corp.',        '2026-04-28','earnings_transcript','Earnings Call — Guidance Raise','Positive',0.62,false,'Guidance Raise','FY AFFO/EBITDA outlook raised', 3.5, 28600000,'Full-year AFFO and EBITDA outlook raised.','ADV001'),
  ('SIG-UNH-001', 'UNH', 'UnitedHealth Group Inc.',     '2025-10-28','sec_filing_10-Q','10-Q — Earnings Miss & MCR Surge','Negative',0.88,true, 'Earnings Miss','Diluted EPS -60% YoY', -60.0, 19800000,'Q3 2025 EPS fell 60% YoY; MCR surged 470 bps.','ADV001')
AS t(signal_id, symbol, company_name, signal_date, source_type, source_description, sentiment,
     severity_score, advisor_action_needed, signal_type, signal, signal_value, total_exposure, rationale, advisor_id);

-- ---------------------------------------------------------------------------
-- Client communications — Agent Orchestration drafts (+ IPS drift alerts)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.app_client_communications AS
SELECT
  client_id, client_name, advisor_id, signal_id, signal_type, symbol,
  status, email_draft,
  CAST(generated_at AS TIMESTAMP) AS generated_at
FROM VALUES
  ('C001','Robert Weinstein','ADV001','SIG-TCPC-001','Credit Event','TCPC','success',
   '**Dear Robert,**\n\nI wanted to proactively flag a development in one of your private credit positions. BlackRock TCP Capital (TCPC) reported a sharp NAV decline this quarter alongside rising non-accruals. Your exposure is modest and diversified, and I have already modeled a rebalancing option to bring the sleeve back within your IPS bands. Happy to walk through it this week.\n\nBest,\nJordan','2026-02-27T07:15:00'),
  ('C002','Sarah Chen','ADV001','SIG-TCPC-001','Credit Event','TCPC','success',
   '**Dear Sarah,**\n\nA quick note on a credit event affecting a small position in your portfolio. I have reviewed the impact and your overall risk posture remains well within plan. I will follow up with a short summary and a proposed adjustment.\n\nBest,\nJordan','2026-02-27T07:16:00'),
  ('C001','Robert Weinstein','ADV001','A-3821','IPS Drift','IPS','success',
   '**Dear Robert,**\n\nYour Growth Trust account has drifted above its private credit target. I recommend a modest rebalance to return the allocation to your Investment Policy Statement band. I will send a proposal shortly.\n\nBest,\nJordan','2026-05-01T06:40:00')
AS t(client_id, client_name, advisor_id, signal_id, signal_type, symbol, status, email_draft, generated_at);

-- ---------------------------------------------------------------------------
-- Company fundamentals — Documents KPI table (display strings)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_app_company_fundamentals AS
SELECT
  symbol, CAST(sort_order AS INT) AS sort_order, kpi_name,
  prior_value, current_value, change_pct, flag, covenant_value, prior_period, current_period
FROM VALUES
  ('blackstone-pe-sc4',1,'EBITDA',            '$242M','$228M','-5.8%', 'down', NULL,   'Q2 2025','Q3 2025'),
  ('blackstone-pe-sc4',2,'Covenant Headroom', '0.7x', '0.3x', '-57%',  'alert','1.0x', 'Q2 2025','Q3 2025'),
  ('blackstone-pe-sc4',3,'Leverage Ratio',    '4.2x', '4.8x', '+14.3%','down', NULL,   'Q2 2025','Q3 2025'),
  ('blackstone-pe-sc4',4,'Revenue Growth',    '+12%', '+7%',  '-41.7%','down', NULL,   'Q2 2025','Q3 2025'),
  ('blackstone-pe-sc4',5,'Interest Coverage', '3.1x', '2.4x', '-22.6%','alert','2.0x', 'Q2 2025','Q3 2025'),
  ('aapl-eq',1,'Revenue',       '$391B','$416B','+6.4%', 'up',   NULL,'FY2024','FY2025'),
  ('aapl-eq',2,'Gross Margin',  '46.2%','46.9%','+0.7pp','up',   NULL,'FY2024','FY2025'),
  ('aapl-eq',3,'Services Growth','+13%','+14%','+1pp',   'up',   NULL,'FY2024','FY2025'),
  ('nvda-eq',1,'Revenue',       '$60B', '$130B','+117%', 'up',   NULL,'FY2024','FY2025'),
  ('nvda-eq',2,'Data Center Rev','$47B', '$115B','+142%', 'up',   NULL,'FY2024','FY2025')
AS t(symbol, sort_order, kpi_name, prior_value, current_value, change_pct, flag, covenant_value, prior_period, current_period);

-- ---------------------------------------------------------------------------
-- BDC quarterly fundamentals — appended below company fundamentals for BDCs
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_app_bdc_fundamentals_quarterly AS
SELECT
  symbol, CAST(sort_order AS INT) AS sort_order, kpi_name,
  prior_value, current_value, change_pct, flag, covenant_value, prior_period, current_period
FROM VALUES
  ('ares-direct-lend',1,'NAV / Share',   '$19.24','$19.31','+0.4%', 'up',   NULL,'Q2 2025','Q3 2025'),
  ('ares-direct-lend',2,'Non-Accruals',  '0.9%',  '0.8%',  '-0.1pp','up',   NULL,'Q2 2025','Q3 2025'),
  ('ares-direct-lend',3,'Net Leverage',  '1.04x', '1.06x', '+1.9%', 'neutral',NULL,'Q2 2025','Q3 2025'),
  ('owl-rock-tech',1,'NAV / Share',      '$15.10','$15.02','-0.5%', 'down', NULL,'Q2 2025','Q3 2025'),
  ('owl-rock-tech',2,'Non-Accruals',     '1.1%',  '1.4%',  '+0.3pp','down', NULL,'Q2 2025','Q3 2025')
AS t(symbol, sort_order, kpi_name, prior_value, current_value, change_pct, flag, covenant_value, prior_period, current_period);

-- ---------------------------------------------------------------------------
-- Documents — Documents left-panel document list
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_app_documents AS
SELECT * FROM VALUES
  ('blackstone-pe-sc4','10-K 2025',            'sec_filing_10-K'),
  ('blackstone-pe-sc4','Q3 2025 Earnings Call','earnings_transcript'),
  ('blackstone-pe-sc4','8-K — Covenant Notice','sec_filing_8-K'),
  ('ares-direct-lend', 'Annual Report 2025',   'sec_filing_10-K'),
  ('ares-direct-lend', 'Q3 2025 Supplement',   'earnings_transcript'),
  ('aapl-eq',          '10-K 2025',            'sec_filing_10-K'),
  ('aapl-eq',          'Q3 2025 Earnings Call','earnings_transcript'),
  ('nvda-eq',          '10-K 2025',            'sec_filing_10-K')
AS t(symbol, doc_name, source_type);

-- ---------------------------------------------------------------------------
-- Management tone — Documents stacked bar (section-level, by quarter)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.gold_app_management_tone AS
SELECT
  holding_id, source_type, section, CAST(section_order AS INT) AS section_order,
  CAST(positive_pct AS DOUBLE) AS positive_pct,
  CAST(neutral_pct AS DOUBLE)  AS neutral_pct,
  CAST(negative_pct AS DOUBLE) AS negative_pct,
  sentiment, section_note,
  CAST(earnings_date AS DATE) AS earnings_date,
  CAST(year AS INT) AS year, CAST(quarter AS INT) AS quarter,
  quarter_label, prior_quarter_label, source_description
FROM VALUES
  ('blackstone-pe-sc4','earnings_transcript','Prepared Remarks',1,35.0,30.0,35.0,'Negative','More cautious tone on leverage','2025-08-14',2025,3,'Q3 2025','Q2 2025','Q3 2025 Earnings Call'),
  ('blackstone-pe-sc4','earnings_transcript','Q&A',            2,30.0,28.0,42.0,'Negative','Analysts pressed on covenant headroom','2025-08-14',2025,3,'Q3 2025','Q2 2025','Q3 2025 Earnings Call'),
  ('aapl-eq','earnings_transcript','Prepared Remarks',1,64.0,26.0,10.0,'Positive','Confident on services and pipeline','2025-07-31',2025,3,'Q3 2025','Q2 2025','Q3 2025 Earnings Call'),
  ('nvda-eq','earnings_transcript','Prepared Remarks',1,70.0,22.0, 8.0,'Positive','Supply-constrained, strong backlog','2025-08-27',2025,3,'Q3 2025','Q2 2025','Q3 2025 Earnings Call')
AS t(holding_id, source_type, section, section_order, positive_pct, neutral_pct, negative_pct,
     sentiment, section_note, earnings_date, year, quarter, quarter_label, prior_quarter_label, source_description);

-- ---------------------------------------------------------------------------
-- Morning briefings — sidebar Morning Briefing Bell (latest briefing_date)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE ahtsa.awm.app_morning_briefings AS
SELECT
  CAST(section_id AS INT) AS section_id, section_key, section_name, content, status,
  CAST(generated_at AS TIMESTAMP) AS generated_at,
  CAST(briefing_date AS DATE) AS briefing_date,
  advisor_id
FROM VALUES
  (0,'executive_summary', 'Executive Summary',    '3 items need review this morning: a credit event in **TCPC**, an IPS drift breach for **Robert Weinstein**, and a positive guidance raise from **AMT**.','Action','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (1,'portfolio_alerts',  'Portfolio Alerts',     'Private credit exposure is above IPS target in 2 of Robert Weinstein''s accounts.','Action','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (2,'bdc_surveillance',  'BDC Surveillance',     'TCPC NAV fell 18.8% QoQ; non-accruals at 9.7%. Owl Rock non-accruals ticked up to 1.4%.','Watch','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (3,'credit_events',     'Credit Events',        'One new credit event (TCPC) affecting $41.2M of client exposure.','Action','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (4,'earnings_highlights','Earnings Highlights',  'AMT raised full-year AFFO/EBITDA guidance. NVIDIA data-center revenue up 142% YoY.','FYI','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (5,'ai_signals',        'AI Signals',           '3 actionable signals generated overnight across filings and transcripts.','FYI','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (6,'recommended_actions','Recommended Actions',  'Review the TCPC credit event and approve the drafted client communications; rebalance Weinstein Growth Trust.','Action','2026-05-04T06:30:00','2026-05-04','ADV001')
AS t(section_id, section_key, section_name, content, status, generated_at, briefing_date, advisor_id);

-- Done. All app-facing tables rebuilt in ahtsa.awm.
