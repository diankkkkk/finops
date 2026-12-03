-- ============================================================================
-- AWM Advisor — Idempotent demo setup
-- ============================================================================
-- Rebuilds every Unity Catalog object the app reads, seeded with SYNTHETIC data
-- (no real customers or PII — issuer/ticker names are public market reference
-- data). Safe to re-run: catalog/schema use IF NOT EXISTS and every table uses
-- CREATE OR REPLACE, so a second run simply rebuilds from scratch.
--
-- Target location `{{SCHEMA_FQN}}` (configured via deploy config / deploy.sh)
-- matches the table references hardcoded in config/queries/*.sql. If you
-- relocate the data, update those queries too.
-- This script only adds the demo schema (configured via {{SCHEMA_FQN}} / deploy
-- config) and its tables (teardown drops the schema only, never the catalog).
--
-- Catalog: `scripts/deploy.sh` creates the catalog automatically (its `catalog`
-- step handles the Default-Storage MANAGED LOCATION fallback). This SQL file only
-- creates the schema + tables, so when run directly (outside deploy.sh) the
-- catalog must already exist (see setup/README.md or DEPLOYMENT.md). You also
-- need CREATE SCHEMA on the catalog and a running warehouse.
-- Run via: bash scripts/deploy.sh --config <deploy.config> --only data --data-source setup-sql
-- or paste into a SQL editor / statement-execution runner.
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS {{SCHEMA_FQN}};

-- ---------------------------------------------------------------------------
-- Advisors — sidebar picker
-- ---------------------------------------------------------------------------
-- 4 personas across 3 PRD roles (advisor | trust_officer | leader). The two
-- Financial Advisors keep their books; Jennifer Taylor is the Trust
-- Officer already named on the Miller/Nakamura/Whitfield households, and Marcus
-- Chen is the Head of Wealth Management (Leadership Dashboard). The `role` column
-- drives the role-filtered left nav + route guards (see client/src/roles.ts).
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.advisors AS
SELECT * FROM VALUES
  ('ADV001','Alex Smith','Financial Advisor','Alex','Smith',1,'advisor'),
  ('ADV002','Sarah Johnson','Financial Advisor','Sarah','Johnson',2,'advisor'),
  ('ADV003','Jennifer Taylor','Trust Officer','Jennifer','Taylor',3,'trust_officer'),
  ('ADV004','Marcus Chen','Head of Wealth Management','Marcus','Chen',4,'leader')
AS t(advisor_id, full_name, title, first_name, last_name, rank_order, role);

-- ---------------------------------------------------------------------------
-- Households — the 6-family roster (2 advisors x 3). est_total_wealth is the
-- full family fortune; managed_assets is Meridian's mandate (drives wallet share).
-- Miller figures are screenshot-fixed. Castellano is access_tier='restricted'.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_households AS
SELECT
  household_id, advisor_id, name, tier, location,
  CAST(family_members AS INT)      AS family_members,
  trust_officer,
  CAST(relationship_since AS INT)  AS relationship_since,
  next_review,
  CAST(est_total_wealth AS DOUBLE) AS est_total_wealth,
  CAST(managed_assets AS DOUBLE)   AS managed_assets,
  CAST(held_away_assets AS DOUBLE) AS held_away_assets,
  CAST(wallet_share AS DOUBLE)     AS wallet_share,
  attrition_level,
  CAST(trust_entities AS INT)      AS trust_entities,
  access_tier
FROM VALUES
  -- Alex Smith (ADV001)
  ('HH_MILLER','ADV001','The Miller Family','UHNW','Chicago, Illinois, USA',5,'Jennifer Taylor',2007,'Jun 30, 2025', 498000000, 312400000, 185700000, 62, 'Elevated', 8, 'standard'),
  ('HH_NAKAMURA','ADV001','The Nakamura Family','UHNW','Palo Alto, California, USA',4,'Jennifer Taylor',2021,'Jul 15, 2025', 4200000000, 820000000, 3380000000, 20, 'Moderate', 1, 'standard'),
  ('HH_WHITFIELD','ADV001','The Whitfield Family','UHNW','Greenwich, Connecticut, USA',9,'Jennifer Taylor',1998,'Aug 04, 2025', 18500000000, 6100000000, 12400000000, 33, 'Low', 14, 'standard'),
  -- Sarah Johnson (ADV002)
  ('HH_DELGADO','ADV002','The Delgado Family','HNW','Austin, Texas, USA',6,'Marcus Reed',2015,'Jun 22, 2025', 50000000, 34000000, 16000000, 68, 'Low', 2, 'standard'),
  ('HH_ABERNATHY','ADV002','The Abernathy Family','UHNW','Boston, Massachusetts, USA',4,'Marcus Reed',2019,'Jul 08, 2025', 640000000, 410000000, 230000000, 64, 'Moderate', 5, 'standard'),
  ('HH_CASTELLANO','ADV002','The Castellano Family','Tycoon','Undisclosed',12,'Marcus Reed',1962,'Sep 01, 2025', 240000000000, 3100000000, 236900000000, 1.3, 'Elevated', 22, 'restricted')
AS t(household_id, advisor_id, name, tier, location, family_members, trust_officer, relationship_since, next_review, est_total_wealth, managed_assets, held_away_assets, wallet_share, attrition_level, trust_entities, access_tier);

-- ---------------------------------------------------------------------------
-- Per-family bespoke AI-insight signals — Opportunities AI Insights card, the
-- Insights feed, and the Talking Points sub-page. One row per household. All
-- STRING (engagement_score is a display-ready "NN / 100" string) so the client
-- renders directly without any math.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_household_signals AS
SELECT household_id, responsiveness_narrative, engagement_score, financial_complexity,
       propensity_to_expand, liquidity_signal, nextgen_signal, philanthropic_signal
FROM VALUES
  ('HH_MILLER',
   'The Millers respond quickly to estate and trust matters but have gone quiet on portfolio reviews; recent probate activity is an opening to re-engage on the irrevocable trust.',
   '74 / 100','High','High',
   'Liquidity Event Possible — ~$28M moved to a competitor; inheritance liquidity in motion',
   'Next-gen Engagement — 2nd-generation heirs newly active in trust decisions',
   'Philanthropic Interest Rising — recurring gifting to family foundation'),
  ('HH_NAKAMURA',
   'The Nakamuras are highly engaged but reactive — every volatile session prompts inbound questions about the concentrated position; they welcome proactive diversification guidance.',
   '81 / 100','High','High',
   'Liquidity Event Possible — post-IPO lockup expiry unlocks ~$3.38B',
   'Next-gen Engagement — founders exploring first-generation wealth education',
   'Philanthropic Interest Rising — donor-advised fund under consideration'),
  ('HH_WHITFIELD',
   'The Whitfields engage across two generations on a stable family-council cadence; blended-family dynamics make the QTIP restructure a timely, welcome conversation.',
   '88 / 100','Very High','High',
   'Liquidity Event Possible — $2.1B marital-trust restructure frees planning capacity',
   'Next-gen Engagement — next-gen governance mandate actively forming',
   'Philanthropic Interest Rising — multi-generational foundation expanding grants'),
  ('HH_DELGADO',
   'The Delgados are consistently engaged and lean on the advisor for elder-care coordination, deepening dependence on the relationship and openness to lending solutions.',
   '69 / 100','Moderate','Moderate',
   'Liquidity Event Possible — property sale funding elder-care reserve',
   'Next-gen Engagement — adult children joining planning conversations',
   'Philanthropic Interest Rising — church and community giving increasing'),
  ('HH_ABERNATHY',
   'The Abernathys are steady but consumed by probate logistics; the estate settlement is a transition point where proactive reinvestment guidance keeps assets from walking.',
   '72 / 100','High','High',
   'Liquidity Event Possible — ~$55M inherited liquidity awaiting reinvestment',
   'Next-gen Engagement — heirs re-evaluating advisory relationships',
   'Philanthropic Interest Rising — bequest intentions in estate documents'),
  ('HH_CASTELLANO',
   'The Castellano relationship requires discreet, need-to-know handling; headline sensitivity means outreach is measured, but brand-equity diversification is a priority topic.',
   '63 / 100','Very High','Moderate',
   'Liquidity Event Possible — staged diversification of concentrated brand equity',
   'Next-gen Engagement — dynasty-trust governance for multi-generational control',
   'Philanthropic Interest Rising — private foundation seeking structure')
AS t(household_id, responsiveness_narrative, engagement_score, financial_complexity, propensity_to_expand, liquidity_signal, nextgen_signal, philanthropic_signal);

-- ---------------------------------------------------------------------------
-- Holdings list — Managed Assets drill-down "Top Holdings" table
-- ---------------------------------------------------------------------------
-- Keyed by household_id (was advisor_id — only ADV001 had rows). Representative
-- top holdings per family (a top-N, NOT a full reconciliation of managed_assets);
-- `aum` is in $millions. risk_flag (alert/watch/none) drives the row chips and the
-- alt-manager-oversight Agentic Insight on the Managed Assets page. Reseeded
-- 2026-07-24 for the drill-down feature.
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_holdings_list AS
SELECT
  household_id, holding_id, name, asset_class, strategy,
  CAST(aum AS DOUBLE) AS aum, risk_flag
FROM VALUES
  -- Whitfield — $6.1B in-custody; blended-family, generational, illiquid-heavy
  ('HH_WHITFIELD','wf-blackstone-pe-sc4','Blackstone PE Strategic Capital IV','Private Equity',  'Buyout / Secondaries', 512.0,'alert'),
  ('HH_WHITFIELD','wf-kkr-infra-iv',     'KKR Infrastructure IV',             'Real Assets',     'Core Infrastructure',  438.0,'none'),
  ('HH_WHITFIELD','wf-ares-direct-lend', 'Ares Capital Direct Lending',       'Private Credit',  'Direct Lending',       396.0,'none'),
  ('HH_WHITFIELD','wf-owl-rock-tech',    'Owl Rock Technology Finance',       'Private Credit',  'Tech Direct Lending',  274.0,'watch'),
  ('HH_WHITFIELD','wf-nvda-eq',          'NVIDIA Corp.',                      'Public Equities', 'Large Cap Growth',     521.0,'none'),
  ('HH_WHITFIELD','wf-aapl-eq',          'Apple Inc.',                        'Public Equities', 'Large Cap Core',       402.0,'none'),
  ('HH_WHITFIELD','wf-msft-eq',          'Microsoft Corp.',                   'Public Equities', 'Large Cap Core',       358.0,'none'),
  ('HH_WHITFIELD','wf-agg-etf',          'iShares Core U.S. Aggregate Bond',  'Fixed Income',    'Core Bond ETF',        486.0,'none'),
  ('HH_WHITFIELD','wf-muni-ladder',      'Meridian Partners Municipal Ladder',   'Fixed Income',    'Tax-Exempt Muni',      512.0,'none'),
  ('HH_WHITFIELD','wf-spy-etf',          'SPDR S&P 500 ETF',                  'ETFs',            'Passive Index',        445.0,'none'),
  ('HH_WHITFIELD','wf-re-fund',          'Whitfield Commercial RE Holdings',  'Real Assets',     'Direct Real Estate',   604.0,'none'),
  -- Nakamura — $820M in-custody; concentrated single-stock founder wealth
  ('HH_NAKAMURA','nk-founder-stock',     'Nakamura Robotics (founder stock)', 'Concentrated Single-Stock','Restricted Equity',560.0,'alert'),
  ('HH_NAKAMURA','nk-nvda-eq',           'NVIDIA Corp.',                      'Public Equities', 'Large Cap Growth',      74.0,'none'),
  ('HH_NAKAMURA','nk-tsm-eq',            'Taiwan Semiconductor ADR',          'Public Equities', 'Large Cap Growth',      48.0,'none'),
  ('HH_NAKAMURA','nk-agg-etf',           'iShares Core U.S. Aggregate Bond',  'Fixed Income',    'Core Bond ETF',         62.0,'none'),
  ('HH_NAKAMURA','nk-vc-fund',           'Sequoia Venture Growth Fund',       'Private Equity',  'Venture Growth',        38.0,'watch'),
  ('HH_NAKAMURA','nk-tbill-etf',         'US T-Bill 1-3 Month ETF',           'Fixed Income',    'Cash Equivalent',       38.0,'none'),
  -- Miller — $312M in-custody; balanced multi-asset
  ('HH_MILLER','ml-spy-etf',             'SPDR S&P 500 ETF',                  'ETFs',            'Passive Index',         42.0,'none'),
  ('HH_MILLER','ml-aapl-eq',             'Apple Inc.',                        'Public Equities', 'Large Cap Core',        28.0,'none'),
  ('HH_MILLER','ml-agg-etf',             'iShares Core U.S. Aggregate Bond',  'Fixed Income',    'Core Bond ETF',         34.0,'none'),
  ('HH_MILLER','ml-muni-ladder',         'Meridian Partners Municipal Ladder',   'Fixed Income',    'Tax-Exempt Muni',       31.0,'none'),
  ('HH_MILLER','ml-kkr-infra',           'KKR Infrastructure IV',             'Real Assets',     'Core Infrastructure',   26.0,'none'),
  ('HH_MILLER','ml-ares-direct',         'Ares Capital Direct Lending',       'Private Credit',  'Direct Lending',        22.0,'watch'),
  ('HH_MILLER','ml-re-fund',             'Miller Commercial RE Partnership',  'Real Assets',     'Direct Real Estate',    29.0,'none'),
  ('HH_MILLER','ml-pe-sc',               'Blackstone PE Strategic Capital IV','Private Equity',  'Buyout / Secondaries',  24.0,'none'),
  -- Delgado — $34M in-custody; closely-held-business owner
  ('HH_DELGADO','dg-spy-etf',            'SPDR S&P 500 ETF',                  'ETFs',            'Passive Index',          6.2,'none'),
  ('HH_DELGADO','dg-agg-etf',            'iShares Core U.S. Aggregate Bond',  'Fixed Income',    'Core Bond ETF',          5.4,'none'),
  ('HH_DELGADO','dg-muni',               'Meridian Partners Municipal Ladder',   'Fixed Income',    'Tax-Exempt Muni',        4.8,'none'),
  ('HH_DELGADO','dg-aapl-eq',            'Apple Inc.',                        'Public Equities', 'Large Cap Core',         3.9,'none'),
  ('HH_DELGADO','dg-msft-eq',            'Microsoft Corp.',                   'Public Equities', 'Large Cap Core',         3.4,'none'),
  ('HH_DELGADO','dg-direct-lend',        'Ares Capital Direct Lending',       'Private Credit',  'Direct Lending',         3.1,'none'),
  ('HH_DELGADO','dg-tbill',              'US T-Bill 1-3 Month ETF',           'Fixed Income',    'Cash Equivalent',        2.8,'none'),
  -- Abernathy — $410M in-custody; estate-distribution posture
  ('HH_ABERNATHY','ab-agg-etf',          'iShares Core U.S. Aggregate Bond',  'Fixed Income',    'Core Bond ETF',         58.0,'none'),
  ('HH_ABERNATHY','ab-muni-ladder',      'Meridian Partners Municipal Ladder',   'Fixed Income',    'Tax-Exempt Muni',       52.0,'none'),
  ('HH_ABERNATHY','ab-spy-etf',          'SPDR S&P 500 ETF',                  'ETFs',            'Passive Index',         46.0,'none'),
  ('HH_ABERNATHY','ab-aapl-eq',          'Apple Inc.',                        'Public Equities', 'Large Cap Core',        38.0,'none'),
  ('HH_ABERNATHY','ab-kkr-infra',        'KKR Infrastructure IV',             'Real Assets',     'Core Infrastructure',   34.0,'none'),
  ('HH_ABERNATHY','ab-re-fund',          'Abernathy Commercial RE Holdings',  'Real Assets',     'Direct Real Estate',    41.0,'none'),
  ('HH_ABERNATHY','ab-pe-sc',            'Blackstone PE Strategic Capital IV','Private Equity',  'Buyout / Secondaries',  33.0,'watch'),
  ('HH_ABERNATHY','ab-direct-lend',      'Ares Capital Direct Lending',       'Private Credit',  'Direct Lending',        29.0,'none'),
  -- Castellano — $3.1B in-custody; founding-brand-equity concentration
  ('HH_CASTELLANO','cs-brand-equity',    'Castellano Brands (founding stake)','Concentrated Single-Stock','Restricted Equity',1360.0,'alert'),
  ('HH_CASTELLANO','cs-nvda-eq',         'NVIDIA Corp.',                      'Public Equities', 'Large Cap Growth',     212.0,'none'),
  ('HH_CASTELLANO','cs-spy-etf',         'SPDR S&P 500 ETF',                  'ETFs',            'Passive Index',        188.0,'none'),
  ('HH_CASTELLANO','cs-agg-etf',         'iShares Core U.S. Aggregate Bond',  'Fixed Income',    'Core Bond ETF',        224.0,'none'),
  ('HH_CASTELLANO','cs-muni-ladder',     'Meridian Partners Municipal Ladder',   'Fixed Income',    'Tax-Exempt Muni',      196.0,'none'),
  ('HH_CASTELLANO','cs-kkr-infra',       'KKR Infrastructure IV',             'Real Assets',     'Core Infrastructure',  248.0,'none'),
  ('HH_CASTELLANO','cs-ares-direct',     'Ares Capital Direct Lending',       'Private Credit',  'Direct Lending',       176.0,'watch'),
  ('HH_CASTELLANO','cs-re-fund',         'Castellano Commercial RE Holdings', 'Real Assets',     'Direct Real Estate',   296.0,'none')
AS t(household_id, holding_id, name, asset_class, strategy, aum, risk_flag);

-- ---------------------------------------------------------------------------
-- Managed performance — light YTD/QTD return strip on the Managed Assets page
-- (scalars only; the sparkline is drawn client-side from these — no array column,
-- which avoids the appkit array-JSON serialization gotcha). Seeded 2026-07-24.
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_managed_performance AS
SELECT household_id,
  CAST(ytd_return AS DOUBLE)    AS ytd_return,
  CAST(qtd_return AS DOUBLE)    AS qtd_return,
  CAST(benchmark_ytd AS DOUBLE) AS benchmark_ytd,
  as_of
FROM VALUES
  ('HH_WHITFIELD', 11.8, 3.6, 10.4,'May 16, 2025'),
  ('HH_NAKAMURA',  18.2, 5.1, 10.4,'May 16, 2025'),
  ('HH_MILLER',     9.4, 2.7,  9.1,'May 16, 2025'),
  ('HH_DELGADO',    7.6, 2.1,  8.3,'May 16, 2025'),
  ('HH_ABERNATHY',  8.1, 2.4,  9.1,'May 16, 2025'),
  ('HH_CASTELLANO',14.3, 4.2, 10.4,'May 16, 2025')
AS t(household_id, ytd_return, qtd_return, benchmark_ytd, as_of);

-- ---------------------------------------------------------------------------
-- Unified signals — full rationale text (joined by agent_insights.sql)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_unified_signals AS
SELECT * FROM VALUES
  ('SIG-TCPC-001','BlackRock TCP Capital (TCPC) reported an 18.8% NAV per share decline in Q4 2025 to $7.07, driven by realized and unrealized losses across six issuers. Non-accruals rose to 9.7% of the portfolio at cost and net regulatory leverage climbed to 1.41x. The board cut the Q1 2026 dividend to $0.17.'),
  ('SIG-AMT-001','American Tower (AMT) raised its full-year AFFO and EBITDA outlook on strong operational performance, favorable FX, and straight-line tailwinds. Positive signal; no advisor action required.'),
  ('SIG-UNH-001','UnitedHealth Group (UNH) Q3 2025 diluted EPS fell 60% year over year to $2.59 as the medical care ratio surged 470 bps to 89.9%. Consolidated earnings from operations declined 50%.'),
  ('SIG-AAPL-001','Apple (AAPL) FY2025 fundamentals remain strong — revenue rose to about $416B, gross margin near 46.9%, and Services growth around 14%. The FY2025 10-K also disclosed a CEO succession plan (Tim Cook to successor Ternus), and the Q3 2025 earnings call struck a confident tone on services and the AI pipeline. Positive signal.'),
  ('SIG-NVDA-001','NVIDIA (NVDA) FY2025 revenue roughly doubled to about $130B, with data center revenue up about 142% year over year to roughly $115B. Management described a supply-constrained environment with a strong backlog. Fundamentals are exceptional; monitored for large-cap tech regulatory risk.'),
  ('SIG-BXPESC4-001','Blackstone PE Strategic Capital IV (BXPESC4) filed a Q3 2025 covenant-notice 8-K: covenant headroom compressed from 0.7x to 0.3x against a 1.0x covenant, interest coverage fell from about 3.1x to 2.4x, and net leverage rose to about 4.8x. Management struck a more cautious tone on leverage; the Q&A pressed on covenant headroom. Advisor action flagged.'),
  ('SIG-ARCC-001','Ares Capital (ARCC) is the healthiest direct-lending BDC in the book. NAV per share was stable to slightly higher, non-accruals stayed under 1% of the portfolio, and net investment income comfortably covered the dividend. No advisor action required.'),
  ('SIG-GBDC-001','Golub Capital BDC (GBDC) shows contained stress: dividend coverage slipped to about 90%, and adding one borrower to non-accrual status lifted the non-accrual rate to roughly 1.6% in Q1 2025, nudging NAV per share down about 1% sequentially to about $16.63. Monitor.'),
  ('SIG-FSK-001','FS KKR Capital (FSK) is flagged for private-credit income quality: payment-in-kind (PIK) income rose to roughly one-third of net investment income (about 33%), and dividend coverage slipped to about 83.6%, leaving the payout undercovered by cash earnings. Watch-list credits elevated versus peers.'),
  ('SIG-OBDC-001','Blue Owl Capital (OBDC), held as the Owl Rock Technology Finance sleeve, warrants monitoring rather than action. NAV per share was roughly flat between Q2 and Q3 2025 (about $15.10 to $15.02), while non-accruals ticked up from about 1.1% to 1.4% of the portfolio. Q&A referenced selective forbearance.'),
  ('SIG-AINV-001','Apollo Investment Corp. (AINV) reported that portfolio-company loan amendments tied to covenant violations, PIK toggling, and forbearance were roughly flat quarter over quarter in Q1 2025 — elevated workout activity but not deteriorating. Monitor.'),
  ('SIG-CSWC-001','Capital Southwest (CSWC) is a constructive lower-middle-market lender in the book: net investment income per share covered the dividend, NAV per share held steady, and credit quality remained sound. No advisor action required.')
AS t(signal_id, rationale);

-- Vector Search Delta Sync needs Change Data Feed + a non-null primary key.
ALTER TABLE {{SCHEMA_FQN}}.gold_unified_signals SET TBLPROPERTIES (delta.enableChangeDataFeed = true);
ALTER TABLE {{SCHEMA_FQN}}.gold_unified_signals ALTER COLUMN signal_id SET NOT NULL;
ALTER TABLE {{SCHEMA_FQN}}.gold_unified_signals ADD CONSTRAINT gold_unified_signals_pk PRIMARY KEY (signal_id);

-- ---------------------------------------------------------------------------
-- App alerts — Active Alerts feed + Agent Orchestration
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_alerts AS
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
-- Client communications — AI-drafted relationship outreach (Activities log) +
-- the household allocation-review row surfaced on Insights via agent_insights.
-- signal_type 'Allocation Review' is the marker agent_insights.sql UNIONs in.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.app_client_communications AS
SELECT
  client_id, client_name, advisor_id, signal_id, signal_type, symbol,
  status, email_draft,
  CAST(generated_at AS TIMESTAMP) AS generated_at
FROM VALUES
  ('HH_MILLER','The Miller Family','ADV001','SIG-MILLER-TRUST','Trust Review','','success',
   '**Dear Mr. Miller,**\n\nI wanted to reach out about the family''s irrevocable trust, which has not been reviewed recently, and the roughly $28M held away from Meridian Partners. I would welcome the opportunity to convene a joint session with our trust officer to refresh the distribution strategy and explore consolidating those assets. Happy to find time this week.\n\nBest,\nAlex Smith','2026-05-03T07:15:00'),
  ('HH_NAKAMURA','The Nakamura Family','ADV001','SIG-NAKAMURA-EST','Estate Planning','','success',
   '**Dear Mr. Nakamura,**\n\nCongratulations again on funding the new grantor trust. A few estate documents are still nascent, and I''d like to propose a short working session to close the formation gaps and position the family for tax-efficient wealth transfer.\n\nBest,\nAlex Smith','2026-05-02T07:16:00'),
  ('HH_MILLER','The Miller Family','ADV001','SIG-MILLER-ALLOC','Allocation Review','IPS','success',
   '**Dear Mr. Miller,**\n\nOne of the family trust accounts has drifted outside its target allocation bands. I recommend a modest rebalance to bring it back in line with the family''s policy. I''ll send a proposal shortly.\n\nBest,\nAlex Smith','2026-05-01T06:40:00'),
  ('HH_WHITFIELD','The Whitfield Family','ADV001','SIG-WHITFIELD-QTIP','Trust Review','','success',
   '**Dear Mr. Whitfield,**\n\nI''ve been reviewing the marital QTIP structure and, given the blended-family dynamics, I''d like to convene a joint session with our trust officer to revisit the distribution provisions and next-gen governance. Happy to find time this week.\n\nBest,\nAlex Smith','2026-04-30T07:20:00'),
  -- Sarah Johnson (ADV002) outreach — so the ADV002 book's Activities log is not
  -- empty for the Financial Advisor (Sarah) or the Head persona (Marcus,
  -- who borrows the ADV002 book). Mirrors the ADV001 rows above.
  ('HH_DELGADO','The Delgado Family','ADV002','SIG-DELGADO-ELDER','Elder Care Planning','','success',
   '**Dear Ms. Delgado,**\n\nFollowing our elder-care planning session, I''ve outlined a gifting and liquidity plan to support your parents'' care while preserving the family''s long-term goals. I''d welcome a short call this week to walk through the funding options.\n\nBest,\nSarah Johnson','2026-05-11T08:05:00'),
  ('HH_ABERNATHY','The Abernathy Family','ADV002','SIG-ABERNATHY-EST','Estate Settlement','','success',
   '**Dear Mr. Abernathy,**\n\nWe''ve reached the next probate milestone in the estate settlement, and inherited liquidity is now positioned for reinvestment. I''d like to propose a working session to align the reinvestment strategy with the family''s objectives.\n\nBest,\nSarah Johnson','2026-05-09T09:20:00'),
  ('HH_ABERNATHY','The Abernathy Family','ADV002','SIG-ABERNATHY-ALLOC','Allocation Review','IPS','success',
   '**Dear Mr. Abernathy,**\n\nAs inherited assets settle in, one account has drifted from its target allocation. I recommend a measured rebalance and will circulate a proposal shortly.\n\nBest,\nSarah Johnson','2026-05-07T07:10:00'),
  ('HH_CASTELLANO','The Castellano Family','ADV002','SIG-CASTELLANO-BRAND','Diversification Review','','success',
   '**Dear Mr. Castellano,**\n\nWith discretion in mind, I''d like to walk through a staged diversification of the concentrated brand equity so we can manage headline sensitivity while protecting the family''s long-term position. I''ll propose a private working session at your convenience.\n\nBest,\nSarah Johnson','2026-05-05T08:30:00')
AS t(client_id, client_name, advisor_id, signal_id, signal_type, symbol, status, email_draft, generated_at);

-- ---------------------------------------------------------------------------
-- Company fundamentals — Documents KPI table (display strings)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_company_fundamentals AS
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
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_bdc_fundamentals_quarterly AS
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
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_documents AS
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
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_management_tone AS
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
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.app_morning_briefings AS
SELECT
  CAST(section_id AS INT) AS section_id, section_key, section_name, content, status,
  CAST(generated_at AS TIMESTAMP) AS generated_at,
  CAST(briefing_date AS DATE) AS briefing_date,
  advisor_id
FROM VALUES
  (0,'executive_summary', 'Executive Summary',    '3 households need attention this morning: the **Miller Family** has $28M actively held away and an unreviewed irrevocable trust, the **Nakamura Family** has trust-formation gaps on a newly funded IDGT, and the **Whitfield Family** marital (QTIP) trust is flagged for review.','Action','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (1,'trust_estate_alerts', 'Trust & Estate Alerts', 'The **Whitfield Family** marital (QTIP) trust is flagged **Review Needed** — post-remarriage beneficiary interests require rebalancing.','Action','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (2,'wallet_share',      'Wallet-Share Opportunity', 'The **Miller Family** has **$28M actively held away** — a consolidation opportunity across the trust and investment mandate.','Watch','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (3,'estate_events',     'Estate Events',        'The **Nakamura Family** newly funded grantor trust (IDGT) has nascent estate documents — formation gaps to close.','Action','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (4,'clause_intelligence','Clause Intelligence',  'The Trust Clause Intelligence Agent extracted distribution, spendthrift, and trustee-powers clauses from the **Miller Family** 56-page irrevocable trust.','FYI','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (5,'ai_signals',        'AI Signals',           '3 relationship signals generated overnight across trust documents and household reviews.','FYI','2026-05-04T06:30:00','2026-05-04','ADV001'),
  (6,'recommended_actions','Recommended Actions',  'Convene a joint advisor / trust-officer meeting with the **Miller Family** to consolidate held-away assets and refresh the distribution strategy.','Action','2026-05-04T06:30:00','2026-05-04','ADV001')
AS t(section_id, section_key, section_name, content, status, generated_at, briefing_date, advisor_id);

-- ---------------------------------------------------------------------------
-- Relationship Hub — asset categories (radial map), wallet-share opportunity,
-- attrition drivers, activity timeline, next-best actions.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_household_assets AS
SELECT household_id, category,
  CAST(managed_value AS DOUBLE)   AS managed_value,
  CAST(held_away_value AS DOUBLE) AS held_away_value
FROM VALUES
  ('HH_MILLER','Investment Management',312400000,0),
  ('HH_MILLER','Trust & Estate',0,0),
  ('HH_MILLER','Banking',18600000,0),
  ('HH_MILLER','Lending',32100000,0),
  ('HH_MILLER','Philanthropy',48200000,0),
  ('HH_MILLER','Family Office Services',0,185700000),
  ('HH_NAKAMURA','Investment Management',820000000,0),
  ('HH_NAKAMURA','Banking',40000000,0),
  ('HH_NAKAMURA','Family Office Services',0,3380000000),
  ('HH_WHITFIELD','Investment Management',6100000000,0),
  ('HH_WHITFIELD','Trust & Estate',0,0),
  ('HH_WHITFIELD','Family Office Services',0,12400000000),
  ('HH_DELGADO','Investment Management',34000000,0),
  ('HH_DELGADO','Banking',4000000,0),
  ('HH_DELGADO','Family Office Services',0,16000000),
  ('HH_ABERNATHY','Investment Management',410000000,0),
  ('HH_ABERNATHY','Family Office Services',0,230000000),
  ('HH_CASTELLANO','Investment Management',3100000000,0),
  ('HH_CASTELLANO','Family Office Services',0,236900000000)
AS t(household_id, category, managed_value, held_away_value);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_wallet_share AS
SELECT household_id, opportunity_area,
  CAST(current_value AS DOUBLE)     AS current_value,
  CAST(opportunity_value AS DOUBLE) AS opportunity_value,
  CAST(conversion_prob AS DOUBLE)   AS conversion_prob
FROM VALUES
  ('HH_MILLER','Investment Management',312400000,48700000,62),
  ('HH_MILLER','Private Markets',0,27300000,55),
  ('HH_MILLER','Cash & Liquidity',18900000,18900000,70),
  ('HH_MILLER','Lending Solutions',10200000,10200000,48),
  ('HH_MILLER','Other',7500000,7500000,40),
  ('HH_NAKAMURA','Concentrated Stock Mgmt',0,1200000000,58),
  ('HH_NAKAMURA','Trust & Estate Formation',0,320000000,64),
  ('HH_NAKAMURA','Private Markets',0,180000000,52),
  ('HH_DELGADO','Elder Care Planning',0,6000000,72),
  ('HH_DELGADO','Lending Solutions',0,3500000,60),
  ('HH_ABERNATHY','Estate Settlement',0,90000000,66),
  ('HH_ABERNATHY','Investment Management',410000000,55000000,61),
  ('HH_WHITFIELD','Marital Trust Restructure',0,2100000000,49),
  ('HH_WHITFIELD','Next-Gen Governance',0,640000000,57),
  ('HH_CASTELLANO','Brand-Equity Diversification',0,42000000000,22),
  ('HH_CASTELLANO','Family Office Buildout',0,3800000000,44)
AS t(household_id, opportunity_area, current_value, opportunity_value, conversion_prob);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_attrition_risk AS
SELECT household_id, risk_level, CAST(score AS DOUBLE) AS score, risk_factors, evidence_tags
FROM VALUES
  ('HH_MILLER','High', 78, ARRAY('No client meetings in 6+ months','$28M held with external firms','Competitor meeting detected','Portfolio underperformance'), ARRAY('CRM Activity','Market Data','External Signals')),
  ('HH_NAKAMURA','Moderate', 44, ARRAY('First-year relationship','Single-stock concentration anxiety'), ARRAY('CRM Activity','Portfolio')),
  ('HH_WHITFIELD','Low', 19, ARRAY('Multi-generational engagement','Stable cadence'), ARRAY('CRM Activity')),
  ('HH_DELGADO','Low', 22, ARRAY('Consistent engagement','Elder-care coordination active'), ARRAY('CRM Activity')),
  ('HH_ABERNATHY','Moderate', 51, ARRAY('Estate in settlement','Inheritance liquidity in motion'), ARRAY('Estate Workflow','CRM Activity')),
  ('HH_CASTELLANO','Elevated', 66, ARRAY('Reputational/headline exposure','Extreme concentration in brand equity','Restricted advisory access'), ARRAY('News Sentiment','Market Data'))
AS t(household_id, risk_level, score, risk_factors, evidence_tags);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_relationship_activity AS
SELECT household_id, activity_date, event, actor, icon_type
FROM VALUES
  ('HH_MILLER','May 14','Client meeting completed','Alex Smith','meeting'),
  ('HH_MILLER','May 12','Portfolio rebalancing executed','System','system'),
  ('HH_MILLER','May 08','Trust document updated','Jessica Brown','document'),
  ('HH_MILLER','May 05','External account activity detected','System','system'),
  ('HH_MILLER','Apr 28','Philanthropic grant recommendation shared','Michael Chen','philanthropy'),
  ('HH_NAKAMURA','May 13','Onboarding review completed','Alex Smith','meeting'),
  ('HH_NAKAMURA','May 02','Concentration risk flagged','System','system'),
  ('HH_DELGADO','May 11','Elder-care planning session','Sarah Johnson','meeting'),
  ('HH_ABERNATHY','May 09','Estate settlement milestone reached','Marcus Reed','document'),
  ('HH_WHITFIELD','May 06','Family council briefing','Sarah Johnson','meeting'),
  ('HH_CASTELLANO','May 15','Reputational-risk signal reviewed','System','system')
AS t(household_id, activity_date, event, actor, icon_type);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_next_best_actions AS
SELECT household_id, title, body, priority, CAST(agent_generated AS BOOLEAN) AS agent_generated
FROM VALUES
  ('HH_MILLER','Reconcile beneficiary — new grandchild detected','The Meridian Entity Resolution Agent found a beneficiary named in the May 2025 trust amendment who is not yet in the family map. Review to add and check downstream impact.','High',true),
  ('HH_MILLER','Schedule client meeting','Re-engage the client to address recent inactivity and discuss portfolio performance.','High',true),
  ('HH_MILLER','Review external assets','Analyze $28M in external assets and identify potential transition opportunities.','High',true),
  ('HH_MILLER','Present private markets strategy','Share customized private markets proposal aligned with family investment goals.','Medium',true),
  ('HH_NAKAMURA','Design 10b5-1 diversification plan','Reduce single-stock concentration with a structured sell-down.','High',true),
  ('HH_DELGADO','Formalize elder-care funding','Establish gifting + liquidity plan for supported parents.','Medium',true),
  ('HH_ABERNATHY','Advance estate settlement','Complete probate milestone and reinvest inherited liquidity.','High',true),
  ('HH_WHITFIELD','Convene next-gen governance','Align blended-family beneficiaries on stewardship charter.','Medium',true),
  ('HH_CASTELLANO','Brief on reputational signal','Prepare discreet talking points for potential brand headline.','High',true)
AS t(household_id, title, body, priority, agent_generated);

-- ---------------------------------------------------------------------------
-- Relationship AI/ML scores — trust-referral likelihood + expansion propensity
-- per household (0–100), each with a 7-point sparkline trend (to_json'd at
-- query time). Expansion is kept roughly consistent with each household's
-- conversion_prob (Miller highest; Castellano restricted, lower).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_relationship_scores AS
SELECT household_id,
  CAST(trust_referral_likelihood AS DOUBLE) AS trust_referral_likelihood,
  CAST(expansion_propensity AS DOUBLE)      AS expansion_propensity,
  referral_spark, expansion_spark
FROM VALUES
  ('HH_MILLER',    78, 84, ARRAY(68.0,70.0,71.0,73.0,74.0,76.0,78.0), ARRAY(72.0,74.0,76.0,79.0,81.0,83.0,84.0)),
  ('HH_NAKAMURA',  55, 62, ARRAY(44.0,46.0,48.0,50.0,52.0,54.0,55.0), ARRAY(52.0,54.0,56.0,58.0,60.0,61.0,62.0)),
  ('HH_WHITFIELD', 82, 58, ARRAY(74.0,75.0,77.0,78.0,80.0,81.0,82.0), ARRAY(50.0,51.0,53.0,54.0,55.0,57.0,58.0)),
  ('HH_DELGADO',   64, 71, ARRAY(54.0,56.0,58.0,59.0,61.0,63.0,64.0), ARRAY(60.0,62.0,64.0,66.0,68.0,70.0,71.0)),
  ('HH_ABERNATHY', 60, 69, ARRAY(50.0,52.0,54.0,55.0,57.0,59.0,60.0), ARRAY(58.0,60.0,62.0,64.0,66.0,68.0,69.0)),
  ('HH_CASTELLANO',30, 24, ARRAY(34.0,33.0,32.0,31.0,31.0,30.0,30.0), ARRAY(28.0,27.0,26.0,25.0,25.0,24.0,24.0))
AS t(household_id, trust_referral_likelihood, expansion_propensity, referral_spark, expansion_spark);

-- ---------------------------------------------------------------------------
-- Household liabilities — the debt side of net worth (drives the Hub's
-- net-worth surface). 1–3 rows per household; balances are SYNTHETIC.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_liabilities AS
SELECT household_id, liability_type,
  CAST(balance AS DOUBLE) AS balance,
  CAST(rate AS DOUBLE)    AS rate,
  lender
FROM VALUES
  ('HH_MILLER','Residential Mortgage',            8200000,   4.25,'Meridian Partners'),
  ('HH_MILLER','Securities-Based Line of Credit', 15000000,  5.90,'Meridian Partners'),
  ('HH_MILLER','Art-Secured Loan',                6500000,   6.10,'Meridian Partners'),
  ('HH_NAKAMURA','Securities-Based Line of Credit',120000000,5.75,'Meridian Partners'),
  ('HH_NAKAMURA','Residential Mortgage',          12000000,  4.10,'JPMorgan Private Bank'),
  ('HH_WHITFIELD','Commercial Real Estate Loan',  420000000, 5.40,'Meridian Partners'),
  ('HH_WHITFIELD','Securities-Based Line of Credit',180000000,5.60,'Meridian Partners'),
  ('HH_WHITFIELD','Aircraft Financing',           48000000,  6.25,'Global Jet Capital'),
  ('HH_DELGADO','Residential Mortgage',           2400000,   4.50,'Meridian Partners'),
  ('HH_DELGADO','Business Line of Credit',        1800000,   6.75,'Frost Bank'),
  ('HH_ABERNATHY','Securities-Based Line of Credit',22000000,5.85,'Meridian Partners'),
  ('HH_ABERNATHY','Residential Mortgage',         9800000,   4.30,'Meridian Partners'),
  ('HH_CASTELLANO','Commercial Real Estate Loan', 1200000000,5.20,'Meridian Partners'),
  ('HH_CASTELLANO','Securities-Based Line of Credit',900000000,5.50,'Meridian Partners'),
  ('HH_CASTELLANO','Yacht & Aviation Financing',  180000000, 6.00,'Meridian Partners')
AS t(household_id, liability_type, balance, rate, lender);

-- ---------------------------------------------------------------------------
-- Trust & Estate — inventory, estate workflow stepper, beneficiary/trustee
-- map, complex-asset donut, recommendations. Miller rows = Screenshot 1.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_trusts AS
SELECT trust_id, household_id, trust_name, trust_type, trustee,
  CAST(funded_value AS DOUBLE) AS funded_value, status, next_review,
  CAST(market_value AS DOUBLE) AS market_value
FROM VALUES
  ('TR_M1','HH_MILLER','Miller Family Trust','Revocable Living','Meridian Partners',48700000,'On Track','Jun 15, 2025',98700000),
  ('TR_M2','HH_MILLER','Miller Irrevocable Trust','Irrevocable','Meridian Partners',112400000,'On Track','Aug 01, 2025',156300000),
  ('TR_M3','HH_MILLER','Miller Dynasty Trust','Dynasty','Meridian Partners',89300000,'On Track','Sep 10, 2025',89300000),
  ('TR_M4','HH_MILLER','Miller Charitable Trust','Charitable','Meridian Partners',22100000,'On Track','Jul 22, 2025',22100000),
  ('TR_M5','HH_MILLER','Education Trust (3 Benef.)','Irrevocable','Meridian Partners',9800000,'On Track','Oct 05, 2025',9800000),
  ('TR_W1','HH_WHITFIELD','Whitfield Marital Trust','Marital (QTIP)','Meridian Partners',2100000000,'Review Needed','Aug 04, 2025',2100000000),
  ('TR_D1','HH_DELGADO','Delgado Family Trust','Revocable Living','Meridian Partners',30000000,'On Track','Jun 22, 2025',30000000),
  ('TR_A1','HH_ABERNATHY','Abernathy Estate Trust','Testamentary','Meridian Partners',410000000,'In Settlement','Jul 08, 2025',410000000),
  ('TR_N1','HH_NAKAMURA','Nakamura Grantor Trust','Grantor (IDGT)','Meridian Partners',180000000,'Newly Funded','Jul 15, 2025',180000000),
  ('TR_C1','HH_CASTELLANO','Castellano Brand Stewardship Trust','Dynasty','Meridian Partners',180000000000,'On Track','Sep 01, 2025',180000000000)
AS t(trust_id, household_id, trust_name, trust_type, trustee, funded_value, status, next_review, market_value);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_estate_workflow AS
SELECT household_id, milestone, status, due_date, CAST(sort_order AS INT) AS sort_order
FROM VALUES
  ('HH_MILLER','Plan Review','Complete','Mar 12, 2025',1),
  ('HH_MILLER','Document Validation','Complete','Apr 02, 2025',2),
  ('HH_MILLER','Funding & Titling','In Progress','2 of 4 complete',3),
  ('HH_MILLER','Tax Review','Upcoming','Est. Jun 10, 2025',4),
  ('HH_MILLER','Distribution Planning','Upcoming','Est. Jul 01, 2025',5),
  ('HH_ABERNATHY','Probate Filing','Complete','Feb 2025',1),
  ('HH_ABERNATHY','Asset Inventory','Complete','Mar 2025',2),
  ('HH_ABERNATHY','Creditor Period','In Progress','Open',3),
  ('HH_ABERNATHY','Distribution to Heirs','Upcoming','Est. Q3 2025',4),
  ('HH_NAKAMURA','Grantor Trust Formation','Complete','Jul 15, 2025',1),
  ('HH_NAKAMURA','Concentrated-Stock Contribution','In Progress','1 of 2 tranches',2),
  ('HH_NAKAMURA','Valuation & Appraisal','Upcoming','Est. Aug 20, 2025',3),
  ('HH_NAKAMURA','Distribution Planning','Upcoming','Est. Sep 30, 2025',4),
  ('HH_WHITFIELD','Plan Review','Complete','Feb 18, 2025',1),
  ('HH_WHITFIELD','Marital Trust (QTIP) Review','In Progress','Blended-family provisions',2),
  ('HH_WHITFIELD','Beneficiary Reconciliation','Upcoming','Est. Aug 25, 2025',3),
  ('HH_WHITFIELD','Funding & Titling','Upcoming','Est. Sep 15, 2025',4),
  ('HH_DELGADO','Plan Review','Complete','Mar 05, 2025',1),
  ('HH_DELGADO','Document Validation','In Progress','2 of 3 complete',2),
  ('HH_DELGADO','Funding & Titling','Upcoming','Est. Jul 10, 2025',3),
  ('HH_DELGADO','Elder-Care Provisions','Upcoming','Est. Aug 01, 2025',4),
  ('HH_CASTELLANO','Governance Charter Review','Complete','Sep 01, 2025',1),
  ('HH_CASTELLANO','Brand-Equity Valuation','In Progress','Discreet handling',2),
  ('HH_CASTELLANO','Diversification Modeling','Upcoming','Need-to-know only',3),
  ('HH_CASTELLANO','Next-Gen Governance Plan','Upcoming','Est. Q4 2025',4)
AS t(household_id, milestone, status, due_date, sort_order);

-- beneficiaries (first-class person entities; enriched 2026-07-21d — busts appkit md5 cache)
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_beneficiaries AS
SELECT household_id, person_key, person, role, parent_id, parent_key, relationship_type,
       relationship, date_of_birth, CAST(age AS INT) AS age, status,
       entitlement, CAST(entitlement_pct AS DOUBLE) AS entitlement_pct,
       linked_trust_id, source_document_id, source_article, notes
FROM VALUES
  -- HH_MILLER (8 persons)
  ('HH_MILLER','john_miller','John Miller','Grantor',NULL,NULL,'grantor',
   'Grantor','1948-03-02',77,'Confirmed',
   'Settlor — no distribution interest',NULL,'TR_M2','DOC_M_IRREV','ART I — ESTABLISHMENT',
   'Founder of the Miller Family LP.'),
  ('HH_MILLER','susan_miller','Susan Miller','Grantor',NULL,NULL,'grantor',
   'Grantor / Spouse','1950-07-19',75,'Confirmed','Settlor — no distribution interest',NULL,
   'TR_M2','DOC_M_IRREV','ART I — ESTABLISHMENT','Co-settlor.'),
  ('HH_MILLER','robert_miller','Robert Miller','Trustee','John Miller','john_miller','trustee',
   'Son / Successor Trustee','1974-11-05',50,'Confirmed','Fiduciary — no beneficial interest',NULL,
   'TR_M2','DOC_M_IRREV','ART VI — TRUSTEE POWERS','Successor trustee under Art. VI.'),
  ('HH_MILLER','michael_miller','Michael Miller','Trustee','John Miller','john_miller','trustee',
   'Son / Co-Trustee','1976-02-14',49,'Confirmed','Fiduciary — no beneficial interest',NULL,
   'TR_M2','DOC_M_IRREV','ART VI — TRUSTEE POWERS','Co-trustee.'),
  ('HH_MILLER','emily_carter','Emily Carter','Beneficiary','John Miller','john_miller','beneficiary',
   'Daughter','1991-04-12',34,'Confirmed',
   'HEMS discretionary; ½ principal at 35, balance at 40',25.0,
   'TR_M2','DOC_M_IRREV','ART III — DISTRIBUTIONS §3.3',
   'Staged principal release per CL_M_33.'),
  ('HH_MILLER','olivia_carter','Olivia Carter','Beneficiary','Emily Carter','emily_carter','beneficiary',
   'Granddaughter','2016-09-01',8,'Confirmed','Contingent remainder per stirpes',NULL,
   'TR_M2','DOC_M_IRREV','ART III — DISTRIBUTIONS','Minor; per-stirpes contingent.'),
  ('HH_MILLER','william_carter','William Carter','Beneficiary','Emily Carter','emily_carter','beneficiary',
   'Grandson','2018-05-20',7,'Confirmed','Contingent remainder per stirpes',NULL,
   'TR_M2','DOC_M_IRREV','ART III — DISTRIBUTIONS','Minor; per-stirpes contingent.'),
  ('HH_MILLER','james_carter','James Carter','Beneficiary','Emily Carter','emily_carter','beneficiary',
   'Grandson','2020-01-11',5,'Confirmed','Contingent remainder per stirpes',NULL,
   'TR_M2','DOC_M_IRREV','ART III — DISTRIBUTIONS','Minor; per-stirpes contingent.'),
  -- HH_NAKAMURA (7 persons; IDGT HEMS Art III)
  ('HH_NAKAMURA','kenji_nakamura','Kenji Nakamura','Grantor',NULL,NULL,'grantor',
   'Grantor','1952-04-15',73,'Confirmed','Settlor — no distribution interest',NULL,
   'TR_N1','DOC_N_IDGT','ARTICLE I — GRANTOR TRUST STATUS','IDGT grantor; pays income tax on trust earnings.'),
  ('HH_NAKAMURA','aiko_nakamura','Aiko Nakamura','Grantor',NULL,NULL,'grantor',
   'Grantor / Spouse','1955-08-22',70,'Confirmed','Settlor — no distribution interest',NULL,
   'TR_N1','DOC_N_IDGT','ARTICLE I — GRANTOR TRUST STATUS','Co-settlor.'),
  ('HH_NAKAMURA','meridian_partners','Meridian Partners','Trustee','Kenji Nakamura','kenji_nakamura','trustee',
   'Corporate Trustee',NULL,NULL,'Confirmed','Fiduciary — no beneficial interest',NULL,
   'TR_N1','DOC_N_IDGT','ARTICLE I — GRANTOR TRUST STATUS','Institutional trustee.'),
  ('HH_NAKAMURA','sora_nakamura','Sora Nakamura','Beneficiary (2nd Gen)','Kenji Nakamura','kenji_nakamura','beneficiary',
   'Daughter / Primary Beneficiary','1978-03-10',47,'Confirmed',
   'HEMS discretionary; IDGT income tax funded by grantor (Art III)',NULL,
   'TR_N1','DOC_N_IDGT','ARTICLE III — DISTRIBUTIONS','Primary 2nd-gen beneficiary.'),
  ('HH_NAKAMURA','hana_nakamura','Hana Nakamura','Beneficiary (2nd Gen)','Kenji Nakamura','kenji_nakamura','beneficiary',
   'Daughter / Primary Beneficiary','1981-06-28',45,'Confirmed',
   'HEMS discretionary; IDGT income tax funded by grantor (Art III)',NULL,
   'TR_N1','DOC_N_IDGT','ARTICLE III — DISTRIBUTIONS','Primary 2nd-gen beneficiary.'),
  ('HH_NAKAMURA','yuki_nakamura','Yuki Nakamura','Beneficiary (Grandchild)','Sora Nakamura','sora_nakamura','beneficiary',
   'Grandchild / Contingent Beneficiary','2005-11-14',20,'Confirmed',
   'Contingent remainder per stirpes',NULL,
   'TR_N1','DOC_N_IDGT','ARTICLE III — DISTRIBUTIONS','Contingent beneficiary.'),
  ('HH_NAKAMURA','ren_nakamura','Ren Nakamura','Beneficiary (Grandchild)','Hana Nakamura','hana_nakamura','beneficiary',
   'Grandchild / Contingent Beneficiary','2008-09-05',17,'Confirmed',
   'Contingent remainder per stirpes',NULL,
   'TR_N1','DOC_N_IDGT','ARTICLE III — DISTRIBUTIONS','Minor; contingent beneficiary.'),
  -- HH_WHITFIELD (7 persons; QTIP per-stirpes remainder Art III)
  ('HH_WHITFIELD','richard_whitfield','Richard Whitfield','Grantor',NULL,NULL,'grantor',
   'Grantor (Deceased)','1948-09-03',77,'Confirmed','Settlor — no distribution interest',NULL,
   'TR_W1','DOC_W_QTIP','ARTICLE I — MARITAL DEDUCTION','Deceased grantor; QTIP election on estate tax return.'),
  ('HH_WHITFIELD','catherine_whitfield','Catherine Whitfield','Surviving Spouse','Richard Whitfield','richard_whitfield','beneficiary',
   'Surviving Spouse / Income Beneficiary','1953-04-18',73,'Confirmed',
   'All net income for life; HEMS principal invasion (Art II)',NULL,
   'TR_W1','DOC_W_QTIP','ARTICLE I — MARITAL DEDUCTION','Mandatory income; principal invasion limited to HEMS per Art. II.'),
  ('HH_WHITFIELD','meridian_partners','Meridian Partners','Trustee','Richard Whitfield','richard_whitfield','trustee',
   'Corporate Trustee',NULL,NULL,'Confirmed','Fiduciary — no beneficial interest',NULL,
   'TR_W1','DOC_W_QTIP','ARTICLE I — MARITAL DEDUCTION','Institutional trustee.'),
  ('HH_WHITFIELD','thomas_whitfield','Thomas Whitfield','Beneficiary (2nd Gen)','Richard Whitfield','richard_whitfield','beneficiary',
   'Son / Remainder Beneficiary','1976-07-22',50,'Confirmed',
   'Remainder per stirpes upon surviving spouse''s death (Art III)',NULL,
   'TR_W1','DOC_W_QTIP','ARTICLE III — REMAINDER','Remainder beneficiary from prior marriage.'),
  ('HH_WHITFIELD','grace_whitfield','Grace Whitfield','Beneficiary (2nd Gen)','Catherine Whitfield','catherine_whitfield','beneficiary',
   'Daughter / Remainder Beneficiary','1980-02-14',46,'Confirmed',
   'Remainder per stirpes upon surviving spouse''s death (Art III)',NULL,
   'TR_W1','DOC_W_QTIP','ARTICLE III — REMAINDER','Remainder beneficiary; blended-family interest.'),
  ('HH_WHITFIELD','ava_whitfield','Ava Whitfield','Beneficiary (Grandchild)','Thomas Whitfield','thomas_whitfield','beneficiary',
   'Granddaughter / Contingent Remainder','2006-08-11',19,'Confirmed',
   'Contingent remainder per stirpes',NULL,
   'TR_W1','DOC_W_QTIP','ARTICLE III — REMAINDER','Contingent per-stirpes remainder.'),
  ('HH_WHITFIELD','leo_whitfield','Leo Whitfield','Beneficiary (Grandchild)','Grace Whitfield','grace_whitfield','beneficiary',
   'Grandson / Contingent Remainder','2010-03-05',16,'Confirmed',
   'Contingent remainder per stirpes',NULL,
   'TR_W1','DOC_W_QTIP','ARTICLE III — REMAINDER','Minor; contingent per-stirpes remainder.'),
  -- HH_DELGADO (6 persons; revocable per-stirpes Art III)
  ('HH_DELGADO','maria_delgado','Maria Delgado','Grantor',NULL,NULL,'grantor',
   'Grantor','1951-11-08',74,'Confirmed','Settlor — no distribution interest',NULL,
   'TR_D1','DOC_D_REV','ARTICLE I — REVOCATION','Revocable trust; full control retained.'),
  ('HH_DELGADO','meridian_partners','Meridian Partners','Trustee','Maria Delgado','maria_delgado','trustee',
   'Corporate Trustee',NULL,NULL,'Confirmed','Fiduciary — no beneficial interest',NULL,
   'TR_D1','DOC_D_REV','ARTICLE I — REVOCATION','Institutional trustee.'),
  ('HH_DELGADO','luis_delgado','Luis Delgado','Beneficiary (2nd Gen)','Maria Delgado','maria_delgado','beneficiary',
   'Son / Per-Stirpes Remainder','1975-09-20',50,'Confirmed',
   'Per-stirpes remainder upon grantor''s death (Art III)',NULL,
   'TR_D1','DOC_D_REV','ARTICLE III — DISTRIBUTION ON DEATH','Per-stirpes heir.'),
  ('HH_DELGADO','sofia_delgado','Sofia Delgado','Beneficiary (2nd Gen)','Maria Delgado','maria_delgado','beneficiary',
   'Daughter / Per-Stirpes Remainder','1979-03-11',47,'Confirmed',
   'Per-stirpes remainder upon grantor''s death (Art III)',NULL,
   'TR_D1','DOC_D_REV','ARTICLE III — DISTRIBUTION ON DEATH','Per-stirpes heir.'),
  ('HH_DELGADO','diego_delgado','Diego Delgado','Beneficiary (Grandchild)','Luis Delgado','luis_delgado','beneficiary',
   'Grandson / Contingent Remainder','2004-06-30',22,'Confirmed',
   'Contingent remainder per stirpes',NULL,
   'TR_D1','DOC_D_REV','ARTICLE III — DISTRIBUTION ON DEATH','Contingent per-stirpes heir.'),
  ('HH_DELGADO','camila_delgado','Camila Delgado','Beneficiary (Grandchild)','Sofia Delgado','sofia_delgado','beneficiary',
   'Granddaughter / Contingent Remainder','2008-11-14',17,'Confirmed',
   'Contingent remainder per stirpes',NULL,
   'TR_D1','DOC_D_REV','ARTICLE III — DISTRIBUTION ON DEATH','Minor; contingent per-stirpes heir.'),
  -- HH_ABERNATHY (6 persons; post-settlement heir/creditor period Art II)
  ('HH_ABERNATHY','eleanor_abernathy','Eleanor Abernathy','Grantor (Decedent)',NULL,NULL,'grantor',
   'Grantor (Deceased)','1941-04-22',84,'Confirmed','Settlor — no distribution interest',NULL,
   'TR_A1','DOC_A_TEST','ARTICLE I — TESTAMENTARY TRUST','Deceased testatrix; estate in settlement.'),
  ('HH_ABERNATHY','meridian_partners','Meridian Partners','Executor','Eleanor Abernathy','eleanor_abernathy','trustee',
   'Corporate Executor',NULL,NULL,'Confirmed','Fiduciary — no beneficial interest',NULL,
   'TR_A1','DOC_A_TEST','ARTICLE I — TESTAMENTARY TRUST','Institutional executor; administering probate estate.'),
  ('HH_ABERNATHY','charles_abernathy','Charles Abernathy','Heir (2nd Gen)','Eleanor Abernathy','eleanor_abernathy','beneficiary',
   'Son / Heir','1967-02-10',59,'Confirmed',
   'Heir — distribution after creditor-period closeout (Art II)',NULL,
   'TR_A1','DOC_A_TEST','ARTICLE II — CREDITOR PERIOD','Heir; awaiting creditor-period closeout.'),
  ('HH_ABERNATHY','margaret_whitmore','Margaret Whitmore','Heir (2nd Gen)','Eleanor Abernathy','eleanor_abernathy','beneficiary',
   'Daughter / Heir','1970-08-07',55,'Confirmed',
   'Heir — distribution after creditor-period closeout (Art II)',NULL,
   'TR_A1','DOC_A_TEST','ARTICLE II — CREDITOR PERIOD','Heir; awaiting creditor-period closeout.'),
  ('HH_ABERNATHY','henry_abernathy','Henry Abernathy','Heir (Grandchild)','Charles Abernathy','charles_abernathy','beneficiary',
   'Grandson / Contingent Heir','1995-04-15',31,'Confirmed',
   'Contingent heir per stirpes',NULL,
   'TR_A1','DOC_A_TEST','ARTICLE II — CREDITOR PERIOD','Contingent per-stirpes heir.'),
  ('HH_ABERNATHY','alice_whitmore','Alice Whitmore','Heir (Grandchild)','Margaret Whitmore','margaret_whitmore','beneficiary',
   'Granddaughter / Contingent Heir','1998-12-02',27,'Confirmed',
   'Contingent heir per stirpes',NULL,
   'TR_A1','DOC_A_TEST','ARTICLE II — CREDITOR PERIOD','Contingent per-stirpes heir.'),
  -- HH_CASTELLANO (11 persons; dynasty/GST + Family Governance Committee Art IV, VI)
  ('HH_CASTELLANO','marco_castellano','Marco Castellano','Founder & Grantor',NULL,NULL,'grantor',
   'Founder / Grantor','1930-03-15',96,'Confirmed','Settlor — no distribution interest',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE II — PURPOSE & RETENTION','Dynasty founder; brand-equity retention directive.'),
  ('HH_CASTELLANO','family_governance_committee','Family Governance Committee','Trustee','Marco Castellano','marco_castellano','trustee',
   'Governance Body / Trustee',NULL,NULL,'Confirmed','Fiduciary — no beneficial interest',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE VI — GOVERNANCE','Consent required for brand-affecting decisions per Art. VI.'),
  ('HH_CASTELLANO','gianni_castellano','Gianni Castellano','Beneficiary (2nd Gen)','Marco Castellano','marco_castellano','beneficiary',
   'Son / Dynasty Beneficiary','1958-07-22',68,'Confirmed',
   'GST-exempt dynasty beneficiary; governance committee consent for distributions (Art IV, VI)',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE IV — GENERATION-SKIPPING','2nd-gen dynasty beneficiary.'),
  ('HH_CASTELLANO','lucia_moretti','Lucia Moretti','Beneficiary (2nd Gen)','Marco Castellano','marco_castellano','beneficiary',
   'Daughter / Dynasty Beneficiary','1962-10-05',63,'Confirmed',
   'GST-exempt dynasty beneficiary; governance committee consent for distributions (Art IV, VI)',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE IV — GENERATION-SKIPPING','2nd-gen dynasty beneficiary.'),
  ('HH_CASTELLANO','matteo_castellano','Matteo Castellano','Beneficiary (Grandchild)','Gianni Castellano','gianni_castellano','beneficiary',
   'Grandson / Dynasty Beneficiary','1982-04-12',44,'Confirmed',
   'GST-exempt remainder per stirpes (dynasty trust, Art IV)',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE IV — GENERATION-SKIPPING','3rd-gen dynasty beneficiary.'),
  ('HH_CASTELLANO','elena_castellano','Elena Castellano','Beneficiary (Grandchild)','Gianni Castellano','gianni_castellano','beneficiary',
   'Granddaughter / Dynasty Beneficiary','1985-09-28',40,'Confirmed',
   'GST-exempt remainder per stirpes (dynasty trust, Art IV)',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE IV — GENERATION-SKIPPING','3rd-gen dynasty beneficiary.'),
  ('HH_CASTELLANO','rafael_moretti','Rafael Moretti','Beneficiary (Grandchild)','Lucia Moretti','lucia_moretti','beneficiary',
   'Grandson / Dynasty Beneficiary','1988-02-18',38,'Confirmed',
   'GST-exempt remainder per stirpes (dynasty trust, Art IV)',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE IV — GENERATION-SKIPPING','3rd-gen dynasty beneficiary.'),
  ('HH_CASTELLANO','bianca_moretti','Bianca Moretti','Beneficiary (Grandchild)','Lucia Moretti','lucia_moretti','beneficiary',
   'Granddaughter / Dynasty Beneficiary','1991-06-25',35,'Confirmed',
   'GST-exempt remainder per stirpes (dynasty trust, Art IV)',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE IV — GENERATION-SKIPPING','3rd-gen dynasty beneficiary.'),
  ('HH_CASTELLANO','nico_castellano','Nico Castellano','Beneficiary (Great-Grandchild)','Matteo Castellano','matteo_castellano','beneficiary',
   'Great-Grandson / Dynasty Beneficiary','2010-08-14',15,'Confirmed',
   'Contingent dynasty remainder; GST-exempt (Art IV)',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE IV — GENERATION-SKIPPING','Minor; 4th-gen dynasty beneficiary.'),
  ('HH_CASTELLANO','sofia_ricci','Sofia Ricci','Beneficiary (Great-Grandchild)','Elena Castellano','elena_castellano','beneficiary',
   'Great-Granddaughter / Dynasty Beneficiary','2014-03-22',12,'Confirmed',
   'Contingent dynasty remainder; GST-exempt (Art IV)',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE IV — GENERATION-SKIPPING','Minor; 4th-gen dynasty beneficiary.'),
  ('HH_CASTELLANO','giulia_moretti','Giulia Moretti','Beneficiary (Great-Grandchild)','Rafael Moretti','rafael_moretti','beneficiary',
   'Great-Granddaughter / Dynasty Beneficiary','2016-11-09',9,'Confirmed',
   'Contingent dynasty remainder; GST-exempt (Art IV)',NULL,
   'TR_C1','DOC_C_DYNASTY','ARTICLE IV — GENERATION-SKIPPING','Minor; 4th-gen dynasty beneficiary.')
AS t(household_id, person_key, person, role, parent_id, parent_key, relationship_type,
     relationship, date_of_birth, age, status, entitlement, entitlement_pct,
     linked_trust_id, source_document_id, source_article, notes);

-- Beneficiary reconciliation — scripted, deterministic agent findings (2026-07-21).
-- affected_persons + proposed_person carried as JSON strings; parsed client-side.
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_beneficiary_alerts AS
SELECT alert_id, household_id, trigger, severity, title, body,
       affected_persons, source_document_id, source_article, proposed_person_json
FROM VALUES
  ('BA_M_ADD','HH_MILLER','doc_change:miller_amendment','Moderate',
   'New grandchild detected in trust amendment',
   'The Meridian Entity Resolution Agent reconciled the May 2025 Amendment to the Miller Irrevocable Trust against the family map and found a named beneficiary not yet in the tree: Nathan Carter (son of Emily Carter). Confirm to add him as a per-stirpes contingent remainderman under Art. III.',
   '["emily_carter"]','DOC_M_AMEND','ART III — DISTRIBUTIONS (amended)',
   '{"person_key":"nathan_carter","person":"Nathan Carter","parent_key":"emily_carter","relationship_type":"beneficiary","relationship":"Grandson","role":"Beneficiary","date_of_birth":"2023-06-18","age":2,"status":"Agent-Proposed","entitlement":"Contingent remainder per stirpes","linked_trust_id":"TR_M2","source_document_id":"DOC_M_AMEND","source_article":"ART III — DISTRIBUTIONS (amended)","notes":"Named in the 2025 amendment."}'),
  ('BA_M_PASS','HH_MILLER','edit:emily_entitlement_removed','High',
   'Entitlement removal creates a generation-skip',
   'Removing Emily Carter''s distribution interest makes her a non-entitled pass-through: principal skips a generation to Olivia, William & James Carter per stirpes. Estimated GST-exemption impact ~$4.2M. This still harmonizes with Art. III (per-stirpes remainder), but confirm the family''s intent before finalizing.',
   '["emily_carter","olivia_carter","william_carter","james_carter"]','DOC_M_IRREV','ART III — DISTRIBUTIONS §3.3',
   NULL),
  ('BA_W_DIS','HH_WHITFIELD','disharmony:whitfield_remove_remainder','High',
   'Edit no longer harmonizes with the QTIP remainder clause',
   'Removing this remainderman conflicts with the Whitfield Marital (QTIP) Trust, which directs the remainder to the grantor''s descendants per stirpes (Art. III). Reconcile the document or restore the beneficiary before proceeding.',
   '[]','DOC_W_QTIP','ARTICLE III — REMAINDER',
   NULL)
AS t(alert_id, household_id, trigger, severity, title, body,
     affected_persons, source_document_id, source_article, proposed_person_json);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_complex_assets AS
SELECT household_id, asset_class, CAST(value AS DOUBLE) AS value, CAST(pct AS DOUBLE) AS pct
FROM VALUES
  ('HH_MILLER','Private Equity',98700000,32),
  ('HH_MILLER','Commercial Real Estate',76200000,24),
  ('HH_MILLER','Closely Held Business',58900000,19),
  ('HH_MILLER','Art & Collectibles',34600000,11),
  ('HH_MILLER','Other Alternatives',44000000,14),
  ('HH_CASTELLANO','Founding Brand Equity',180000000000,76),
  ('HH_CASTELLANO','Commercial Real Estate',28000000000,12),
  ('HH_CASTELLANO','Private Equity',18000000000,8),
  ('HH_CASTELLANO','Art & Collectibles',10900000000,4),
  ('HH_NAKAMURA','Concentrated Single-Stock',2960000000,88),
  ('HH_NAKAMURA','Private Equity',252000000,7),
  ('HH_NAKAMURA','Venture Holdings',168000000,5),
  ('HH_WHITFIELD','Commercial Real Estate',5580000000,45),
  ('HH_WHITFIELD','Private Equity',3720000000,30),
  ('HH_WHITFIELD','Closely Held Business',1860000000,15),
  ('HH_WHITFIELD','Art & Collectibles',1240000000,10),
  ('HH_DELGADO','Closely Held Business',9600000,60),
  ('HH_DELGADO','Commercial Real Estate',4800000,30),
  ('HH_DELGADO','Art & Collectibles',1600000,10),
  ('HH_ABERNATHY','Commercial Real Estate',103500000,45),
  ('HH_ABERNATHY','Private Equity',80500000,35),
  ('HH_ABERNATHY','Art & Collectibles',46000000,20)
AS t(household_id, asset_class, value, pct);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_recommendations AS
SELECT rec_id, household_id, title, body, rec_type, impact
FROM VALUES
  ('RC_M1','HH_MILLER','Consider annual exclusion gifting strategy','Reduce future taxable estate by up to $2.1M.','Recommendation','High'),
  ('RC_M2','HH_MILLER','Review GRAT funding opportunity','Favorable rates could enhance transfer efficiency.','Recommendation','Medium'),
  ('RC_M3','HH_MILLER','Update successor trustee bank powers','Align documents to current fiduciary standards.','Action','Medium'),
  ('RC_A1','HH_ABERNATHY','Accelerate creditor-period closeout','Unlock distribution to heirs one quarter early.','Action','High'),
  ('RC_W1','HH_WHITFIELD','Restructure marital trust (QTIP)','Rebalance competing beneficiary interests post-remarriage.','Recommendation','High'),
  ('RC_C1','HH_CASTELLANO','Stage brand-equity diversification','Begin discreet, tax-aware reduction of concentration.','Recommendation','High'),
  ('RC_N1','HH_NAKAMURA','Diversify concentrated single-stock position','Reduce single-name risk with a tax-aware hedging and disposition plan.','Recommendation','High'),
  ('RC_N2','HH_NAKAMURA','Complete grantor-trust funding','Finish the second contribution tranche to lock in transfer efficiency.','Action','Medium'),
  ('RC_D1','HH_DELGADO','Consolidate held-away accounts','Bring external accounts under management for a coordinated strategy.','Recommendation','High'),
  ('RC_D2','HH_DELGADO','Establish elder-care funding provisions','Add durable provisions aligned to the family''s long-term care goals.','Action','Medium')
AS t(rec_id, household_id, title, body, rec_type, impact);

-- ---------------------------------------------------------------------------
-- Documents queue + extracted clauses. Miller doc DOC_M_IRREV = Screenshot 2.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_trust_documents AS
SELECT document_id, household_id, trust_id, doc_name, doc_type, status, uploaded_at, CAST(page_count AS INT) AS page_count, file_path
FROM VALUES
  -- Miller: IRREV + AMEND kept (referenced by clauses/beneficiaries). Title/K1/
  -- Corp retired in favor of the real on-disk PDFs (Will, Beneficiary Letter,
  -- Dynasty Memo) so every inventory row opens a real document.
  ('DOC_M_IRREV','HH_MILLER','TR_M2','Miller Irrevocable Trust Agreement','Trust Agreement','Data Extracted','Jan 12, 2018',56,'source_docs/trust_estate/MILLER_TrustAgreement.pdf'),
  ('DOC_M_AMEND','HH_MILLER','TR_M2','Amendment to Miller Irrevocable Trust','Amendment','Review','May 14, 2025',6,'source_docs/trust_estate/MILLER_TrustAgreement.pdf'),
  ('DOC_M_WILL','HH_MILLER','TR_M1','Last Will & Testament — John Miller','Will','Data Extracted','Jan 12, 2018',12,'source_docs/trust_estate/MILLER_Will.pdf'),
  ('DOC_M_BENE','HH_MILLER','TR_M2','Miller Beneficiary Letter','Letter','Data Extracted','May 12, 2025',3,'source_docs/trust_estate/MILLER_BeneficiaryLetter.pdf'),
  ('DOC_M_DYNASTY','HH_MILLER','TR_M2','Miller Dynasty Trust Memo','Memo','Data Extracted','May 12, 2025',4,'source_docs/trust_estate/MILLER_DynastyTrustMemo.pdf'),
  ('DOC_W_QTIP','HH_WHITFIELD','TR_W1','Whitfield Marital Trust (QTIP) Agreement','Trust Agreement','Analyze','Mar 03, 2019',72,'source_docs/trust_estate/WHITFIELD_QTIPTrust.pdf'),
  ('DOC_W_MARITAL','HH_WHITFIELD','TR_W1','Whitfield Marital Trust','Trust Agreement','Data Extracted','Mar 03, 2019',40,'source_docs/trust_estate/WHITFIELD_MaritalTrust.pdf'),
  ('DOC_W_PRENUP','HH_WHITFIELD','TR_W1','Whitfield Prenuptial Agreement','Prenuptial Agreement','Data Extracted','Jun 01, 2004',18,'source_docs/trust_estate/WHITFIELD_Prenup.pdf'),
  ('DOC_W_BLENDED','HH_WHITFIELD','TR_W1','Whitfield Blended-Family Memo','Memo','Data Extracted','Mar 03, 2019',5,'source_docs/trust_estate/WHITFIELD_BlendedFamilyMemo.pdf'),
  ('DOC_C_DYNASTY','HH_CASTELLANO','TR_C1','Castellano Brand Stewardship Trust Agreement','Trust Agreement','Analyze','Sep 01, 2025',94,'source_docs/trust_estate/DOC_C_DYNASTY.pdf'),
  ('DOC_N_IDGT','HH_NAKAMURA','TR_N1','Nakamura Grantor Trust (IDGT) Agreement','Trust Agreement','Analyze','Jul 15, 2025',48,'source_docs/trust_estate/DOC_N_IDGT.pdf'),
  ('DOC_D_REV','HH_DELGADO','TR_D1','Delgado Family Revocable Trust Agreement','Trust Agreement','Analyze','Jun 22, 2025',38,'source_docs/trust_estate/DOC_D_REV.pdf'),
  ('DOC_A_TEST','HH_ABERNATHY','TR_A1','Abernathy Testamentary Trust & Will','Trust Agreement','Analyze','Jul 08, 2025',64,'source_docs/trust_estate/DOC_A_TEST.pdf')
AS t(document_id, household_id, trust_id, doc_name, doc_type, status, uploaded_at, page_count, file_path);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_extracted_clauses AS
SELECT clause_id, document_id, article, clause_type, clause_text, plain_english, CAST(page AS INT) AS page, lines, risk_level
FROM VALUES
  ('CL_M_31','DOC_M_IRREV','ARTICLE III — DISTRIBUTIONS','Distribution',
   'The Trustee may distribute income and principal to or for the benefit of the Beneficiaries in such amounts as the Trustee, in its sole and absolute discretion, determines to be necessary or advisable for their health, education, maintenance or support, considering their accustomed standard of living.',
   'The Trustee has broad discretionary authority to make distributions for health, education, maintenance, or support. Distributions are not required and are based on the Trustee''s judgment considering the beneficiary''s standard of living.',
   12,'Lines 8–13','Low'),
  ('CL_M_32','DOC_M_IRREV','ARTICLE III — DISTRIBUTIONS','Spendthrift',
   'No Beneficiary shall have the right to alienate, anticipate, encumber or assign any interest in the Trust, nor shall any interest be subject to the claims of creditors or legal process.',
   'Spendthrift protection shields the beneficiaries'' interests from creditors. Beneficiaries cannot transfer their interests or have them seized by creditors.',
   14,'Lines 2–6','Low'),
  ('CL_M_61','DOC_M_IRREV','ARTICLE VI — TRUSTEE POWERS','Trustee Powers',
   'The Trustee shall have full power and authority to invest and reinvest the Trust estate in any kind of property, real or personal, without regard to the prudent investor rule.',
   'The Trustee may invest without the prudent-investor constraint, which increases flexibility but may raise investment-risk questions absent a prudent standard.',
   23,'Lines 4–6','Moderate'),
  ('CL_M_33','DOC_M_IRREV','ARTICLE III — DISTRIBUTIONS','Distribution',
   'Upon each Beneficiary attaining the age of thirty-five (35) years, the Trustee shall distribute one-half of that Beneficiary''s share of the principal, and the balance upon attaining the age of forty (40) years.',
   'Principal is released to each beneficiary in two stages — half at age 35 and the remainder at age 40 — rather than all at once, which supports gradual wealth transfer.',
   13,'Lines 1–7','Low'),
  ('CL_W_11','DOC_W_QTIP','ARTICLE I — MARITAL DEDUCTION','QTIP Election',
   'The Trustee shall hold, manage, and invest the Marital Trust and shall pay all of the net income thereof to the Surviving Spouse in quarterly or more frequent installments during the Surviving Spouse''s lifetime.',
   'This is a qualifying QTIP marital trust: all income must be paid to the surviving spouse for life, which secures the marital deduction while preserving the remainder for the grantor''s descendants.',
   4,'Lines 3–9','Low'),
  ('CL_W_21','DOC_W_QTIP','ARTICLE II — PRINCIPAL INVASION','Distribution',
   'The Trustee may distribute principal to the Surviving Spouse only for health, education, maintenance, and support, and shall take into account the Surviving Spouse''s other resources reasonably available.',
   'Principal access for the surviving spouse is limited to an ascertainable HEMS standard and is secondary to their other resources, which constrains erosion of the remainder for descendants.',
   9,'Lines 2–8','Moderate'),
  ('CL_W_31','DOC_W_QTIP','ARTICLE III — REMAINDER','Remainder',
   'Upon the death of the Surviving Spouse, the Trustee shall distribute the remaining principal to the grantor''s descendants then living, per stirpes, and if none, to the contingent beneficiaries named in Schedule A.',
   'On the surviving spouse''s death the remainder passes to the grantor''s bloodline descendants per stirpes — a hallmark of blended-family planning that protects children from a prior marriage.',
   15,'Lines 1–6','Moderate'),
  ('CL_C_21','DOC_C_DYNASTY','ARTICLE II — PURPOSE & RETENTION','Retention',
   'The Trustee is authorized and directed to retain the founding brand-equity interests contributed to the Trust notwithstanding any lack of diversification, and the prudent investor rule shall not require their disposition.',
   'The trust deliberately overrides the prudent-investor duty to diversify so the family''s founding brand equity can be held long-term — this concentrates risk in a single asset and is the central governance tension for the relationship.',
   17,'Lines 4–11','High'),
  ('CL_C_41','DOC_C_DYNASTY','ARTICLE IV — GENERATION-SKIPPING','Dynasty',
   'The Trust is intended to continue for the maximum period permitted by the applicable rule against perpetuities, and the Trustee shall administer the Trust so as to fully utilize the grantor''s generation-skipping transfer tax exemption.',
   'This is a dynasty trust engineered to last for generations and to make maximum use of the GST tax exemption, shielding successive generations from transfer tax on the founding stake.',
   34,'Lines 1–8','Moderate'),
  ('CL_C_61','DOC_C_DYNASTY','ARTICLE VI — GOVERNANCE','Trustee Powers',
   'A Family Governance Committee shall advise the Trustee on matters affecting the founding brand, and no distribution or disposition materially affecting the brand shall be made without the Committee''s prior written consent.',
   'Major decisions about the founding brand require sign-off from a family governance committee, which preserves multi-generational family control but can slow or block diversification the advisory team may recommend.',
   58,'Lines 3–10','Moderate'),
  ('CL_N_11','DOC_N_IDGT','ARTICLE I — GRANTOR TRUST STATUS','Grantor Powers',
   'The Grantor retains the power to substitute assets of equivalent value, causing the Trust to be treated as a grantor trust for income tax purposes under the applicable provisions of the Internal Revenue Code.',
   'A deliberate power of substitution makes this an intentionally defective grantor trust (IDGT): the grantor pays the income tax, which lets trust assets grow tax-free for beneficiaries — a powerful transfer-tax strategy.',
   6,'Lines 3–9','Moderate'),
  ('CL_N_21','DOC_N_IDGT','ARTICLE II — CONTRIBUTIONS','Retention',
   'The Trustee may accept and retain concentrated single-issuer securities contributed by the Grantor without regard to the diversification requirements otherwise applicable under the prudent investor rule.',
   'The trust is built to hold the family''s concentrated single-stock position, overriding the usual duty to diversify — the central risk to manage as the position is unwound over time.',
   14,'Lines 2–7','High'),
  ('CL_N_31','DOC_N_IDGT','ARTICLE III — DISTRIBUTIONS','Distribution',
   'The Trustee shall distribute income and principal to the beneficiaries in the Trustee''s discretion for their health, education, maintenance, and support, considering each beneficiary''s other resources.',
   'Distributions follow a standard discretionary HEMS standard, giving the trustee flexibility while keeping the transfer-tax benefits intact.',
   22,'Lines 1–6','Low'),
  ('CL_D_11','DOC_D_REV','ARTICLE I — REVOCATION','Revocation',
   'The Grantor reserves the right to amend or revoke this Trust in whole or in part at any time during the Grantor''s lifetime by a signed writing delivered to the Trustee.',
   'This is a revocable living trust: the grantor keeps full control and can change or undo it at any time, which aids probate avoidance but offers no creditor or estate-tax protection while living.',
   4,'Lines 2–7','Low'),
  ('CL_D_21','DOC_D_REV','ARTICLE II — INCAPACITY','Distribution',
   'Upon the Grantor''s incapacity as certified by two physicians, the successor Trustee shall manage the Trust estate and may apply income and principal for the Grantor''s care, including long-term and elder care.',
   'A clear incapacity trigger lets a successor trustee step in and fund elder care — an important provision given the family''s stated long-term-care planning goals.',
   12,'Lines 1–8','Moderate'),
  ('CL_D_31','DOC_D_REV','ARTICLE III — DISTRIBUTION ON DEATH','Remainder',
   'Upon the Grantor''s death, the Trustee shall distribute the remaining trust estate to the Grantor''s then-living descendants, per stirpes.',
   'On death, assets pass to the grantor''s descendants per stirpes, keeping the estate within the bloodline and avoiding probate.',
   20,'Lines 1–5','Low'),
  ('CL_A_11','DOC_A_TEST','ARTICLE I — TESTAMENTARY TRUST','Distribution',
   'The Executor shall settle the estate and fund the Testamentary Trust, from which the Trustee shall distribute to the named heirs after satisfaction of debts, taxes, and administration expenses.',
   'This trust is created by the will and funded through probate; heirs receive distributions only after debts, taxes, and expenses are paid — the estate is currently in settlement.',
   8,'Lines 2–9','Moderate'),
  ('CL_A_21','DOC_A_TEST','ARTICLE II — CREDITOR PERIOD','Distribution',
   'No distribution to heirs shall be made until the statutory creditor claim period has expired and all valid claims against the estate have been satisfied or reserved for.',
   'Distributions are blocked until the creditor-claim window closes — the gating item on the estate-settlement workflow before heirs can be paid.',
   19,'Lines 3–8','Moderate'),
  ('CL_A_31','DOC_A_TEST','ARTICLE III — REINVESTMENT','Trustee Powers',
   'After settlement, the Trustee is authorized to reinvest the residuary estate in a diversified portfolio consistent with the prudent investor rule and the heirs'' long-term objectives.',
   'Once settlement completes, the trustee may reinvest under a standard prudent-investor mandate — the opening for the reinvestment recommendation on this relationship.',
   41,'Lines 1–7','Low')
AS t(clause_id, document_id, article, clause_type, clause_text, plain_english, page, lines, risk_level);

-- ---------------------------------------------------------------------------
-- Clause Intelligence (SS2) — document-level analysis + household context.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_clause_analysis AS
SELECT document_id, overall_risk, distribution_risk, creditor_exposure, investment_risk,
       risk_rationale, why_it_matters, next_steps, citations,
       rec_title, rec_body, rec_impact, rec_est_time
FROM VALUES
  ('DOC_M_IRREV','Low','Low','Low','Moderate',
   'Discretionary distribution language and spendthrift protection keep distribution and creditor risk low; the absence of a prudent-investor standard elevates investment risk to moderate.',
   ARRAY(
     'Discretionary standard provides flexibility but can lead to questions of consistency.',
     'Spendthrift protection shields assets from beneficiaries'' creditors.',
     'Absence of a prudent investor standard may increase investment risk.'),
   ARRAY(
     'Confirm Trustee''s interpretation with trust counsel.',
     'Review distribution history for consistency with prior practice.',
     'Consider documenting distribution policy to support fiduciary process.'),
   ARRAY('3.1','3.2','6.1'),
   'Document distribution policy guidance',
   'Create a policy memo to guide discretionary distributions and support consistency.',
   'High','30 min'),
  ('DOC_W_QTIP','Moderate','Moderate','Low','Moderate',
   'The HEMS-limited principal invasion and per-stirpes remainder protect the descendants'' interests; blended-family dynamics raise moderate distribution and investment considerations.',
   ARRAY(
     'Mandatory income to the surviving spouse secures the marital deduction.',
     'HEMS-limited principal invasion constrains erosion of the remainder.',
     'Per-stirpes remainder protects children from a prior marriage.'),
   ARRAY(
     'Confirm QTIP election was made on the estate tax return.',
     'Review the surviving spouse''s other resources before any principal distribution.',
     'Coordinate remainder provisions with the grantor''s current estate plan.'),
   ARRAY('1.1','2.1','3.1'),
   'Review QTIP funding and election',
   'Verify the QTIP election and marital-trust funding align with current estate objectives for the blended family.',
   'High','45 min'),
  ('DOC_C_DYNASTY','High','Low','Low','High',
   'A mandatory retention directive overriding the prudent-investor rule concentrates the estate in founding brand equity, driving investment risk high; dynasty structuring and governance-committee consent keep distribution and creditor risk contained.',
   ARRAY(
     'A retention directive overrides the duty to diversify the founding brand stake.',
     'Dynasty structuring maximizes the GST exemption across generations.',
     'A family governance committee must consent to brand-affecting decisions.'),
   ARRAY(
     'Document the fiduciary rationale for retaining the concentrated brand position.',
     'Engage the Family Governance Committee before proposing any diversification.',
     'Model staged, tax-aware diversification scenarios for a discreet review.'),
   ARRAY('2.1','4.1','6.1'),
   'Frame a discreet diversification path',
   'Prepare a need-to-know analysis of staged, tax-aware diversification options that respects the retention directive and governance-committee consent.',
   'High','60 min'),
  ('DOC_N_IDGT','High','Low','Low','High',
   'Grantor-trust status and a HEMS distribution standard keep distribution and creditor risk low; the mandate to retain a concentrated single-stock position drives investment risk high until the position is diversified.',
   ARRAY(
     'Power of substitution establishes intentionally-defective grantor-trust status.',
     'A retention clause overrides the duty to diversify the single-stock position.',
     'Discretionary HEMS distributions preserve the transfer-tax benefits.'),
   ARRAY(
     'Model a tax-aware disposition schedule for the concentrated position.',
     'Complete the second grantor-trust funding tranche.',
     'Confirm the grantor''s capacity to continue paying the trust''s income tax.'),
   ARRAY('1.1','2.1','3.1'),
   'Stage single-stock diversification',
   'Build a tax-aware hedging and disposition plan to reduce single-name risk while preserving the IDGT''s transfer-tax advantages.',
   'High','45 min'),
  ('DOC_D_REV','Low','Moderate','Moderate','Low',
   'A revocable structure gives the grantor full control but offers no creditor or estate-tax protection while living; a clear incapacity trigger and per-stirpes remainder keep distribution risk low.',
   ARRAY(
     'Revocable status means no asset protection during the grantor''s lifetime.',
     'An incapacity trigger enables elder-care funding through a successor trustee.',
     'Per-stirpes remainder keeps the estate within the bloodline.'),
   ARRAY(
     'Add durable elder-care funding provisions aligned to family goals.',
     'Consolidate held-away accounts to simplify successor-trustee administration.',
     'Review whether an irrevocable structure fits any asset-protection needs.'),
   ARRAY('1.1','2.1','3.1'),
   'Add elder-care funding provisions',
   'Draft durable provisions that let the successor trustee fund long-term and elder care, aligned to the family''s stated goals.',
   'Medium','30 min'),
  ('DOC_A_TEST','Moderate','Moderate','High','Low',
   'The estate is in active settlement: an open creditor period drives creditor exposure high and gates distributions; a post-settlement prudent-investor reinvestment mandate keeps investment risk low.',
   ARRAY(
     'Distributions are blocked until the statutory creditor period closes.',
     'The testamentary trust is funded through probate after debts and taxes.',
     'A prudent-investor reinvestment mandate opens after settlement.'),
   ARRAY(
     'Accelerate closeout of the creditor-claim period where possible.',
     'Prepare the diversified reinvestment plan for the residuary estate.',
     'Confirm heir distribution schedule once claims are satisfied.'),
   ARRAY('1.1','2.1','3.1'),
   'Accelerate creditor-period closeout',
   'Work to close the creditor-claim period so distributions to heirs and the reinvestment mandate can begin a quarter early.',
   'High','45 min')
AS t(document_id, overall_risk, distribution_risk, creditor_exposure, investment_risk,
     risk_rationale, why_it_matters, next_steps, citations,
     rec_title, rec_body, rec_impact, rec_est_time);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_household_liquidity AS
SELECT household_id, CAST(available AS DOUBLE) AS available, sufficiency_note,
       line_label, CAST(line_value AS DOUBLE) AS line_value, CAST(sort_order AS INT) AS sort_order
FROM VALUES
  ('HH_MILLER',2800000,'Sufficient to support recommended action','Cash & Cash Equivalents',1200000,1),
  ('HH_MILLER',2800000,'Sufficient to support recommended action','Securities (Marketable)',1600000,2),
  ('HH_WHITFIELD',420000000,'Ample liquidity for planning actions','Cash & Cash Equivalents',180000000,1),
  ('HH_WHITFIELD',420000000,'Ample liquidity for planning actions','Securities (Marketable)',240000000,2),
  ('HH_NAKAMURA',5200000,'Sufficient to support recommended action','Cash & Cash Equivalents',1900000,1),
  ('HH_NAKAMURA',5200000,'Sufficient to support recommended action','Securities (Marketable)',3300000,2),
  ('HH_DELGADO',1400000,'Adequate for near-term planning actions','Cash & Cash Equivalents',600000,1),
  ('HH_DELGADO',1400000,'Adequate for near-term planning actions','Securities (Marketable)',800000,2),
  ('HH_ABERNATHY',6800000,'Sufficient to support estate distributions','Cash & Cash Equivalents',2900000,1),
  ('HH_ABERNATHY',6800000,'Sufficient to support estate distributions','Securities (Marketable)',3900000,2),
  ('HH_CASTELLANO',48000000,'Ample liquidity; concentration is the constraint','Cash & Cash Equivalents',18000000,1),
  ('HH_CASTELLANO',48000000,'Ample liquidity; concentration is the constraint','Securities (Marketable)',30000000,2)
AS t(household_id, available, sufficiency_note, line_label, line_value, sort_order);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_asset_context AS
SELECT household_id, CAST(net_value AS DOUBLE) AS net_value, as_of,
       alloc_label, CAST(alloc_pct AS DOUBLE) AS alloc_pct, CAST(sort_order AS INT) AS sort_order
FROM VALUES
  ('HH_MILLER',312400000,'May 16, 2025','Equities',32,1),
  ('HH_MILLER',312400000,'May 16, 2025','Fixed Income',24,2),
  ('HH_MILLER',312400000,'May 16, 2025','Alternatives',18,3),
  ('HH_MILLER',312400000,'May 16, 2025','Real Estate',14,4),
  ('HH_MILLER',312400000,'May 16, 2025','Other',12,5),
  ('HH_WHITFIELD',6100000000,'May 16, 2025','Equities',38,1),
  ('HH_WHITFIELD',6100000000,'May 16, 2025','Fixed Income',27,2),
  ('HH_WHITFIELD',6100000000,'May 16, 2025','Alternatives',20,3),
  ('HH_WHITFIELD',6100000000,'May 16, 2025','Real Estate',10,4),
  ('HH_WHITFIELD',6100000000,'May 16, 2025','Other',5,5),
  ('HH_NAKAMURA',820000000,'May 16, 2025','Equities',58,1),
  ('HH_NAKAMURA',820000000,'May 16, 2025','Fixed Income',14,2),
  ('HH_NAKAMURA',820000000,'May 16, 2025','Alternatives',18,3),
  ('HH_NAKAMURA',820000000,'May 16, 2025','Real Estate',6,4),
  ('HH_NAKAMURA',820000000,'May 16, 2025','Other',4,5),
  ('HH_DELGADO',34000000,'May 16, 2025','Equities',44,1),
  ('HH_DELGADO',34000000,'May 16, 2025','Fixed Income',30,2),
  ('HH_DELGADO',34000000,'May 16, 2025','Alternatives',12,3),
  ('HH_DELGADO',34000000,'May 16, 2025','Real Estate',9,4),
  ('HH_DELGADO',34000000,'May 16, 2025','Other',5,5),
  ('HH_ABERNATHY',410000000,'May 16, 2025','Equities',34,1),
  ('HH_ABERNATHY',410000000,'May 16, 2025','Fixed Income',31,2),
  ('HH_ABERNATHY',410000000,'May 16, 2025','Alternatives',16,3),
  ('HH_ABERNATHY',410000000,'May 16, 2025','Real Estate',13,4),
  ('HH_ABERNATHY',410000000,'May 16, 2025','Other',6,5),
  ('HH_CASTELLANO',3100000000,'May 16, 2025','Equities',22,1),
  ('HH_CASTELLANO',3100000000,'May 16, 2025','Fixed Income',18,2),
  ('HH_CASTELLANO',3100000000,'May 16, 2025','Alternatives',12,3),
  ('HH_CASTELLANO',3100000000,'May 16, 2025','Brand Equity',44,4),
  ('HH_CASTELLANO',3100000000,'May 16, 2025','Other',4,5)
AS t(household_id, net_value, as_of, alloc_label, alloc_pct, sort_order);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_linked_insights AS
SELECT household_id, insight, source, updated, has_evidence, CAST(sort_order AS INT) AS sort_order
FROM VALUES
  ('HH_MILLER','Distribution activity increased 18% YoY','Trust Compliance Monitor','2h ago',true,1),
  ('HH_MILLER','Irrevocable trust cadences due','Estate Workflow','4h ago',true,2),
  ('HH_WHITFIELD','Marital trust review gap flagged','Trust Compliance Monitor','1h ago',true,1),
  ('HH_WHITFIELD','Next-gen governance opportunity identified','Relationship Signals','3h ago',true,2),
  ('HH_NAKAMURA','Single-stock concentration exceeds risk band','Risk Signals','1h ago',true,1),
  ('HH_NAKAMURA','Grantor trust funding tranche pending','Estate Workflow','5h ago',true,2),
  ('HH_DELGADO','Held-away balances trending up','Relationship Signals','2h ago',true,1),
  ('HH_DELGADO','Elder-care planning gap identified','Trust Compliance Monitor','6h ago',true,2),
  ('HH_ABERNATHY','Creditor period nearing close','Estate Workflow','3h ago',true,1),
  ('HH_ABERNATHY','Reinvestment mandate opportunity','Relationship Signals','5h ago',true,2),
  ('HH_CASTELLANO','Reputational sentiment signal on founding brand','News Sentiment','1h ago',true,1),
  ('HH_CASTELLANO','Concentration exceeds diversification band','Risk Signals','4h ago',true,2)
AS t(household_id, insight, source, updated, has_evidence, sort_order);

-- ---------------------------------------------------------------------------
-- Agent cascade — data-driven replay of the 5 PRD agents per household.
-- gold_app_proactive_agents is a view over step status (condensed panels + pill).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_agent_cascades AS
SELECT cascade_id, household_id, trigger_text, triggered_at, output_type
FROM VALUES
  ('CAS_MILLER','HH_MILLER','Held-away concentration + trust-review gap detected for The Miller Family','May 16, 2025 9:15 AM CT','Recommendation'),
  ('CAS_NAKAMURA','HH_NAKAMURA','Single-stock concentration exceeds risk band after liquidity event','May 15, 2025 8:40 AM CT','Recommendation'),
  ('CAS_CASTELLANO','HH_CASTELLANO','Reputational/brand-sentiment signal detected on founding brand','May 16, 2025 7:05 AM CT','Recommendation'),
  ('CAS_WHITFIELD','HH_WHITFIELD','Marital (QTIP) trust review gap + next-gen governance opportunity for The Whitfield Family','May 16, 2025 8:10 AM CT','Recommendation'),
  ('CAS_DELGADO','HH_DELGADO','Elder-care funding + lending whitespace identified for The Delgado Family','May 15, 2025 9:30 AM CT','Recommendation'),
  ('CAS_ABERNATHY','HH_ABERNATHY','Estate settlement in progress; inherited-liquidity reinvestment opportunity for The Abernathy Family','May 16, 2025 10:05 AM CT','Recommendation')
AS t(cascade_id, household_id, trigger_text, triggered_at, output_type);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_cascade_steps AS
SELECT cascade_id, CAST(step_order AS INT) AS step_order, agent_name, summary, detail, status, evidence_ref
FROM VALUES
  ('CAS_MILLER',1,'Relationship Opportunity Agent','$28M held-away identified; wallet-share whitespace of $112.6M.','Aggregated external-account signals and asset categories; estimated held-away at $185.7M with $28M actively at competitor firms.','Completed','Market Data, Account Analysis'),
  ('CAS_MILLER',2,'Attrition Risk Agent','Attrition elevated: no meeting in 6+ months, competitor activity.','No advisory meeting in 6+ months and a lapsed quarterly-review cadence drove the inactivity signal. External-transfer alerts confirmed roughly $28M moved to a competitor firm, and trailing 12-month portfolio performance lagged the household benchmark. Combined with an unreviewed irrevocable trust, the 90-day outlook scores High.','Completed','CRM Activity, External Signals'),
  ('CAS_MILLER',3,'Trust Clause Intelligence Agent','Extracted distribution + spendthrift + trustee-powers clauses from 56-page irrevocable trust.','Article III §3.1 discretionary distribution; §3.2 spendthrift; Article VI §6.1 non-prudent-investor powers (Moderate investment risk).','Completed','Miller Irrevocable Trust Agreement'),
  ('CAS_MILLER',4,'Recommendation Agent','Assembled joint advisor/trust-officer review package with draft outreach.','Combined structured wallet-share + attrition metrics with clause findings into a governed next-best-action and client draft.','Completed','Cross-source'),
  ('CAS_MILLER',5,'Leadership Insights Agent','Rolled outcome into advisor productivity + trust-conversion metrics.','Contributed to Alex Smith opportunity-created and trust-conversion KPIs on the Leadership Dashboard.','Completed','Leadership Roll-up'),
  ('CAS_NAKAMURA',1,'Relationship Opportunity Agent','$3.38B held-away post-exit; concentrated-stock mandate whitespace.','Detected post-IPO liquidity and single-name concentration.','Completed','Market Data'),
  ('CAS_NAKAMURA',2,'Attrition Risk Agent','Moderate risk; first-year relationship, concentration anxiety.','This is a first-year relationship with limited trust equity, so loyalty is still forming. Post-IPO single-stock concentration well above the risk band is generating repeated client anxiety, and each volatile trading session prompts inbound "should we sell" questions. Engagement is frequent but reactive rather than plan-driven, so the 90-day outlook scores Moderate.','Completed','CRM Activity, Portfolio'),
  ('CAS_NAKAMURA',3,'Trust Clause Intelligence Agent','Newly funded grantor trust (IDGT) reviewed; formation gaps noted.','Trust recently funded; estate documents nascent.','Completed','Nakamura Grantor Trust'),
  ('CAS_NAKAMURA',4,'Recommendation Agent','Proposed 10b5-1 diversification + estate-formation plan.','Structured sell-down and trust build-out recommended.','Completed','Cross-source'),
  ('CAS_NAKAMURA',5,'Leadership Insights Agent','Contributed to opportunities-created KPI.','Feeds Alex Smith pipeline.','Completed','Leadership Roll-up'),
  ('CAS_CASTELLANO',1,'Relationship Opportunity Agent','Brand-equity diversification whitespace on $180B concentrated stake.','Extreme concentration in founding brand equity identified.','Completed','Market Data'),
  ('CAS_CASTELLANO',2,'Attrition Risk Agent','Elevated reputational/headline exposure detected.','A negative news-sentiment signal on the founding brand raises headline risk that could spill into the advisory relationship if handled clumsily. Extreme concentration in a single brand-equity stake amplifies both financial and reputational sensitivity, and the client requires restricted, need-to-know discretion that limits normal outreach cadence. The reputational exposure keeps the attrition outlook elevated.','Completed','News Sentiment'),
  ('CAS_CASTELLANO',3,'Trust Clause Intelligence Agent','Brand Stewardship (dynasty) trust reviewed for next-gen governance.','Governance provisions assessed for multi-generational control.','Completed','Castellano Brand Stewardship Trust'),
  ('CAS_CASTELLANO',4,'Recommendation Agent','Prepared discreet talking points + staged diversification plan.','Restricted-access package for need-to-know advisory team only.','Completed','Cross-source'),
  ('CAS_CASTELLANO',5,'Leadership Insights Agent','Rolled into Sarah Johnson trust-conversion metrics.','Feeds leadership KPIs.','Completed','Leadership Roll-up'),
  ('CAS_WHITFIELD',1,'Relationship Opportunity Agent','$640M next-gen governance mandate + $2.1B marital-trust restructure whitespace.','Aggregated family-office holdings and blended-family structure; identified next-generation stewardship and QTIP restructuring opportunities.','Completed','Account Analysis, Family Office'),
  ('CAS_WHITFIELD',2,'Attrition Risk Agent','Attrition low: multi-generational engagement, stable cadence.','Engagement spans two generations with active participation from next-gen family members, deepening relationship stickiness. Quarterly family-council meetings have run on a stable, predictable cadence with no missed reviews, and no external-transfer or competitor signals were detected. With assets consolidated across family-office entities, the 90-day outlook scores Low.','Completed','CRM Activity'),
  ('CAS_WHITFIELD',3,'Trust Clause Intelligence Agent','Reviewed Whitfield Marital Trust (QTIP) for competing-beneficiary provisions.','Marital (QTIP) trust flagged Review Needed; post-remarriage beneficiary interests require rebalancing.','Completed','Whitfield Marital Trust'),
  ('CAS_WHITFIELD',4,'Recommendation Agent','Assembled QTIP restructure + next-gen governance review package with draft outreach.','Combined marital-trust findings with next-gen governance opportunity into a governed next-best-action and family-council draft.','Completed','Cross-source'),
  ('CAS_WHITFIELD',5,'Leadership Insights Agent','Rolled outcome into advisor trust-conversion + pipeline metrics.','Contributes to Sarah Johnson trust-conversion and pipeline KPIs on the Leadership Dashboard.','Completed','Leadership Roll-up'),
  ('CAS_DELGADO',1,'Relationship Opportunity Agent','$6M elder-care planning + $3.5M lending whitespace identified.','Aggregated household assets and support obligations; surfaced elder-care funding and lending-solution opportunities.','Completed','Account Analysis'),
  ('CAS_DELGADO',2,'Attrition Risk Agent','Attrition low: consistent engagement, elder-care coordination active.','Meeting recency is strong and contact cadence has been consistent across the past year, with no lapses. Active elder-care planning coordination has the advisor embedded in multi-party family decisions, which deepens dependence on the relationship. Portfolio performance is in line with plan and no competitor or external-transfer signals appeared, so the 90-day outlook scores Low.','Completed','CRM Activity'),
  ('CAS_DELGADO',3,'Trust Clause Intelligence Agent','Reviewed Delgado Family Trust (revocable living); on-track, no gaps.','Revocable living trust reviewed; funding and titling current.','Completed','Delgado Family Trust'),
  ('CAS_DELGADO',4,'Recommendation Agent','Prepared elder-care funding + liquidity plan with draft outreach.','Combined gifting and liquidity analysis into a governed next-best-action and client draft.','Completed','Cross-source'),
  ('CAS_DELGADO',5,'Leadership Insights Agent','Rolled outcome into advisor productivity metrics.','Contributes to Marcus Reed opportunity-created KPIs.','Completed','Leadership Roll-up'),
  ('CAS_ABERNATHY',1,'Relationship Opportunity Agent','$90M estate-settlement mandate + $55M reinvestment whitespace post-inheritance.','Aggregated estate holdings mid-settlement; identified inherited-liquidity reinvestment opportunity.','Completed','Estate Workflow, Account Analysis'),
  ('CAS_ABERNATHY',2,'Attrition Risk Agent','Attrition moderate: estate in settlement, inheritance liquidity in motion.','The estate is mid-settlement, a transition point where heirs commonly re-evaluate advisors and consolidate to their own firms. Roughly $55M of inherited liquidity is in motion and not yet reinvested, making it an easy target for competing outreach. Engagement remains steady but is dominated by probate logistics rather than forward planning, so the 90-day outlook scores Moderate.','Completed','Estate Workflow, CRM Activity'),
  ('CAS_ABERNATHY',3,'Trust Clause Intelligence Agent','Reviewed Abernathy Estate Trust (testamentary) in settlement.','Testamentary trust In Settlement; probate milestones drive distribution timing.','Completed','Abernathy Estate Trust'),
  ('CAS_ABERNATHY',4,'Recommendation Agent','Assembled estate-settlement advancement + reinvestment package with draft outreach.','Combined probate-milestone status with reinvestment analysis into a governed next-best-action and client draft.','Completed','Cross-source'),
  ('CAS_ABERNATHY',5,'Leadership Insights Agent','Rolled outcome into advisor productivity + pipeline metrics.','Contributes to Marcus Reed opportunity-created and pipeline KPIs.','Completed','Leadership Roll-up')
AS t(cascade_id, step_order, agent_name, summary, detail, status, evidence_ref);

CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_cascade_output AS
SELECT cascade_id, plain_summary, talking_points, risk_metrics, trust_officer_note, draft_text
FROM VALUES
  ('CAS_MILLER',
   'The Miller Family has $28M actively held away and an unreviewed irrevocable trust. Recommend a joint advisor/trust-officer meeting to consolidate assets and refresh the distribution strategy.',
   ARRAY('Highlight integrated trust and estate solutions to simplify multi-generational planning.','Address recent liquidity event and potential tax-efficient legacy strategies.','Emphasize Meridian Partners’ experience with complex family structures.','Explore centralizing governance and reporting for all family entities.'),
   'Priority 87/100 · Est. opportunity $112.6M · Conversion 62% · Attrition High',
   'Confirm Trustee interpretation of Article III §3.1 with counsel before proposing distribution-policy documentation.',
   'Dear Mr. Miller,\n\nI hope this message finds you well. I would welcome the opportunity to meet with you and your family to discuss how Meridian Partners can support your long-term legacy and simplify the complexities of your estate and trust planning.\n\nPlease let me know a convenient time for a conversation.\n\nBest regards,\nAlex Smith'),
  ('CAS_NAKAMURA',
   'Post-exit concentration is outside policy. Recommend a 10b5-1 diversification plan paired with estate-trust formation.',
   ARRAY('Frame diversification as risk management, not exit.','Introduce IDGT funding for tax-efficient wealth transfer.','Offer concentrated-stock lending as a bridge.'),
   'Priority 74/100 · Est. opportunity $1.2B · Conversion 58%',
   'Confirm newly funded grantor trust titling before recommending additional transfers.',
   'Dear Mr. Nakamura,\n\nCongratulations again on this milestone. I''d like to propose a structured plan to manage concentration risk while positioning your family for long-term, tax-efficient wealth transfer.\n\nBest regards,\nAlex Smith'),
  ('CAS_CASTELLANO',
   'A brand-sentiment signal warrants discreet, staged diversification. Restricted-access package prepared for the named advisory team only.',
   ARRAY('Lead with discretion and confidentiality assurances.','Frame diversification over a multi-year, tax-aware horizon.','Reinforce governed, need-to-know access controls.'),
   'Priority 91/100 · Est. opportunity $42B · Conversion 22% · Access: RESTRICTED',
   'Handle under elevated confidentiality; limit distribution to the named advisory team.',
   '[RESTRICTED DRAFT — need-to-know advisory team only]\n\nDear Mr. Castellano,\n\nI''d welcome a confidential conversation about positioning the family''s holdings for resilience across generations.\n\nWith discretion,\nSarah Johnson'),
  ('CAS_WHITFIELD',
   'The Whitfield Family''s marital (QTIP) trust needs review and the next generation is ready for a governance charter. Recommend a joint advisor/trust-officer session to restructure the trust and convene next-gen stewardship.',
   ARRAY('Frame the QTIP restructure around balancing blended-family beneficiary interests.','Introduce a next-generation governance charter for long-term stewardship.','Emphasize Meridian Partners’ family-office and multi-generational planning experience.'),
   'Priority 82/100 · Est. opportunity $2.1B · Conversion 55% · Attrition Low',
   'Confirm QTIP beneficiary provisions with counsel before proposing restructure documentation.',
   'Dear Mr. Whitfield,\n\nI''d welcome the opportunity to convene a family-council session to review the marital trust and align the next generation on a shared stewardship charter.\n\nBest regards,\nSarah Johnson'),
  ('CAS_DELGADO',
   'The Delgado Family has active elder-care obligations and unused lending capacity. Recommend formalizing an elder-care funding and liquidity plan.',
   ARRAY('Frame elder-care funding as a durable, tax-aware gifting strategy.','Introduce lending solutions as flexible liquidity for planning needs.','Reinforce the value of coordinated family support planning.'),
   'Priority 66/100 · Est. opportunity $9.5M · Conversion 68% · Attrition Low',
   'Confirm revocable trust titling supports the proposed gifting cadence.',
   'Dear Mr. Delgado,\n\nI''d like to propose a coordinated plan to formalize elder-care funding while keeping liquidity flexible for your family''s needs.\n\nBest regards,\nMarcus Reed'),
  ('CAS_ABERNATHY',
   'The Abernathy Family''s estate is in settlement with inherited liquidity coming into motion. Recommend advancing the probate milestones and preparing a reinvestment plan.',
   ARRAY('Frame reinvestment of inherited liquidity as a disciplined, staged strategy.','Coordinate closely with estate settlement to time distributions.','Emphasize continuity of the family''s long-term investment mandate.'),
   'Priority 71/100 · Est. opportunity $90M · Conversion 66% · Attrition Moderate',
   'Coordinate reinvestment timing with probate distribution milestones before proposing allocations.',
   'Dear Ms. Abernathy,\n\nAs the estate settlement progresses, I''d welcome a conversation about reinvesting the inherited liquidity in line with the family''s long-term goals.\n\nBest regards,\nMarcus Reed')
AS t(cascade_id, plain_summary, talking_points, risk_metrics, trust_officer_note, draft_text);

-- View: condensed proactive-agents panel + top-bar pill count. One row per
-- (household, agent) with current status derived from the cascade steps.
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_proactive_agents AS
SELECT
  c.household_id,
  s.agent_name AS name,
  s.status,
  s.evidence_ref AS scope,
  c.triggered_at AS last_run,
  c.output_type
FROM {{SCHEMA_FQN}}.gold_app_cascade_steps s
JOIN {{SCHEMA_FQN}}.gold_app_agent_cascades c USING (cascade_id);

-- ---------------------------------------------------------------------------
-- Opportunity Detail — per-household pipeline opportunity with financial depth.
-- Miller row reproduces Screenshot 3 values verbatim.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_opportunities AS
SELECT opportunity_id, household_id, title,
  CAST(est_value AS DOUBLE) AS est_value,
  CAST(annual_revenue AS DOUBLE) AS annual_revenue,
  CAST(conversion_prob AS DOUBLE) AS conversion_prob,
  CAST(priority_score AS INT) AS priority_score,
  CAST(managed_value AS DOUBLE) AS managed_value,
  CAST(held_away_value AS DOUBLE) AS held_away_value,
  CAST(total_potential AS DOUBLE) AS total_potential,
  responsiveness,
  CAST(engagement_score AS INT) AS engagement_score
FROM VALUES
  ('OPP_MILLER','HH_MILLER','Expand trust & estate services for the Miller Family',112600000,1240000,62,87,312400000,185700000,498100000,'High',76),
  ('OPP_NAKAMURA','HH_NAKAMURA','Concentrated-stock diversification + estate formation',1200000000,4800000,58,74,820000000,3380000000,4200000000,'High',68),
  ('OPP_ABERNATHY','HH_ABERNATHY','Estate settlement + reinvestment mandate',90000000,720000,66,71,410000000,230000000,640000000,'Medium',59),
  ('OPP_WHITFIELD','HH_WHITFIELD','Marital & QTIP trust restructure across the blended family',2100000000,6300000,55,82,940000000,1160000000,2100000000,'Medium',64),
  ('OPP_DELGADO','HH_DELGADO','Wallet-share expansion + held-away consolidation',9500000,95000,61,70,12100000,9500000,21600000,'High',72),
  ('OPP_CASTELLANO','HH_CASTELLANO','Brand-equity diversification (restricted)',42000000000,52000000,22,91,3100000000,236900000000,240000000000,'Low',48)
AS t(opportunity_id, household_id, title, est_value, annual_revenue, conversion_prob, priority_score, managed_value, held_away_value, total_potential, responsiveness, engagement_score);

-- ---------------------------------------------------------------------------
-- Outreach drafts — AI-generated client email drafts tied to opportunities.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_outreach_drafts AS
SELECT household_id, opportunity_id, draft_text
FROM VALUES
  ('HH_MILLER','OPP_MILLER','Dear Mr. Miller,\n\nI hope this message finds you well. I would welcome the opportunity to meet with you and your family to discuss how Meridian Partners can support your long-term legacy and simplify the complexities of your estate and trust planning.\n\nPlease let me know a convenient time for a conversation.\n\nBest regards,\nAlex Smith'),
  ('HH_NAKAMURA','OPP_NAKAMURA','Dear Mr. Nakamura,\n\nCongratulations again on this milestone. I''d like to propose a structured plan to manage concentration risk while positioning your family for long-term, tax-efficient wealth transfer.\n\nBest regards,\nAlex Smith'),
  ('HH_ABERNATHY','OPP_ABERNATHY','Dear Ms. Abernathy,\n\nAs we complete the estate settlement, I''d like to discuss a reinvestment mandate aligned with your family''s goals.\n\nBest regards,\nSarah Johnson'),
  ('HH_WHITFIELD','OPP_WHITFIELD','Dear Mr. Whitfield,\n\nAs your family''s circumstances evolve, I''d welcome the opportunity to review the marital and QTIP trust structures to ensure they continue to serve everyone''s long-term interests across the blended family.\n\nBest regards,\nAlex Smith'),
  ('HH_DELGADO','OPP_DELGADO','Dear Ms. Delgado,\n\nThank you for the productive conversation. I''d like to propose consolidating your held-away accounts so we can manage your full financial picture with a single, coordinated strategy.\n\nBest regards,\nSarah Johnson'),
  ('HH_CASTELLANO','OPP_CASTELLANO','[RESTRICTED DRAFT — need-to-know advisory team only]\n\nDear Mr. Castellano,\n\nI''d welcome a confidential conversation about positioning the family''s holdings for resilience across generations.\n\nWith discretion,\nSarah Johnson')
AS t(household_id, opportunity_id, draft_text);

-- ---------------------------------------------------------------------------
-- Leadership KPIs — pre-formatted display strings for the Leadership Dashboard.
-- value/delta/vs_target are STRING columns (deliberate exception to raw DOUBLE
-- rule — these are pre-computed display metrics, not raw financial figures).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_leadership_kpis AS
SELECT advisor_id, metric, value, delta, vs_target, period
FROM VALUES
  ('ADV002','Advisor Productivity','98','+7% vs prior 30 days','Top Quartile 72+','30d'),
  ('ADV002','Opportunities Created','256','+14% vs prior 30 days','vs Plan 105%','30d'),
  ('ADV002','Wallet Share Growth','0.48%','+0.12 pp vs prior 30 days','YTD 2.61%','30d'),
  ('ADV002','Attrition Coverage','2.6x','+0.3x vs prior 30 days','Target 2.0x','30d'),
  ('ADV002','Trust Opp. Conversion','34%','+4 pp vs prior 30 days','vs Plan 31%','30d'),
  ('ADV002','Pipeline Forecast (90 Days)','$412M','+11% vs prior 30 days','Weighted $412M','90d'),
  ('ADV001','Advisor Productivity','101','+6% vs prior 30 days','Top Quartile 72+','30d'),
  ('ADV001','Opportunities Created','241','+9% vs prior 30 days','vs Plan 98%','30d'),
  ('ADV001','Wallet Share Growth','0.44%','+0.09 pp vs prior 30 days','YTD 2.48%','30d'),
  ('ADV001','Attrition Coverage','2.4x','+0.2x vs prior 30 days','Target 2.0x','30d'),
  ('ADV001','Trust Opp. Conversion','31%','+3 pp vs prior 30 days','vs Plan 29%','30d'),
  ('ADV001','Pipeline Forecast (90 Days)','$388M','+8% vs prior 30 days','Weighted $388M','90d'),
  ('ALL','Advisor Productivity','99','+7% vs prior 30 days','Top Quartile 72+','30d'),
  ('ALL','Opportunities Created','497','+12% vs prior 30 days','vs Plan 102%','30d'),
  ('ALL','Wallet Share Growth','0.46%','+0.11 pp vs prior 30 days','YTD 2.55%','30d'),
  ('ALL','Attrition Coverage','2.5x','+0.25x vs prior 30 days','Target 2.0x','30d'),
  ('ALL','Trust Opp. Conversion','33%','+4 pp vs prior 30 days','vs Plan 30%','30d'),
  ('ALL','Pipeline Forecast (90 Days)','$800M','+10% vs prior 30 days','Weighted $800M','90d')
AS t(advisor_id, metric, value, delta, vs_target, period);

-- ---------------------------------------------------------------------------
-- Advisor leaderboard — firm-wide view. Screenshot 5 verbatim.
-- No per-advisor filter; ORDER BY rank at query time.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_advisor_leaderboard AS
SELECT CAST(rank AS INT) AS rank, advisor,
  CAST(productivity AS INT) AS productivity,
  CAST(opps_created AS INT) AS opps_created,
  CAST(wallet_growth AS DOUBLE) AS wallet_growth,
  CAST(pipeline_weighted AS DOUBLE) AS pipeline_weighted,
  CAST(nba_completed AS INT) AS nba_completed
FROM VALUES
  (1,'Jennifer Taylor',112,28,0.82,24600000,46),
  (2,'Michael Lee',108,24,0.68,21300000,39),
  (3,'Sarah Johnson',104,22,0.55,18700000,35),
  (4,'David Chen',97,20,0.47,16200000,31),
  (5,'Amanda Roberts',92,18,0.41,14800000,28)
AS t(rank, advisor, productivity, opps_created, wallet_growth, pipeline_weighted, nba_completed);

-- ---------------------------------------------------------------------------
-- Regional performance — firm-wide view. Screenshot 5 regional block verbatim.
-- No per-advisor filter; ORDER BY wallet_growth DESC at query time.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_regional_performance AS
SELECT region, CAST(wallet_growth AS DOUBLE) AS wallet_growth, CAST(pipeline_weighted AS DOUBLE) AS pipeline_weighted, trend
FROM VALUES
  ('Northeast',0.58,264000000,'up'),
  ('Southeast',0.41,192000000,'up'),
  ('Midwest',0.35,176000000,'up'),
  ('Southwest',0.22,112000000,'up'),
  ('West',0.15,56000000,'down')
AS t(region, wallet_growth, pipeline_weighted, trend);

-- ---------------------------------------------------------------------------
-- Saved-report gallery for the Reports screen (Plan 8). Advisor-scoped so the
-- picker stays reactive. Both advisors (ADV001 Alex Smith, ADV002 Sarah Johnson)
-- are seeded so switching in the picker shows a live change.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_saved_reports AS
SELECT
  report_id,
  advisor_id,
  title,
  report_type,
  scope_label,
  CAST(updated_at AS TIMESTAMP) AS updated_at,
  format
FROM VALUES
  ('RPT-001','ADV001','Q1 2026 Relationship Review — The Miller Family','Quarterly Review','The Miller Family','2026-04-02T09:00:00','PDF'),
  ('RPT-002','ADV001','Trust & Estate Summary — Nakamura Grantor Trust','Trust & Estate Summary','The Nakamura Family','2026-03-21T14:30:00','PDF'),
  ('RPT-003','ADV001','Book-of-Business Analytics','Portfolio Analytics','All Households','2026-05-10T08:15:00','Dashboard'),
  ('RPT-004','ADV001','Investment Policy Attestation — Q1','Compliance','All Households','2026-04-05T16:45:00','PDF'),
  ('RPT-005','ADV002','Q1 2026 Portfolio Review — Castellano','Quarterly Review','Castellano Family','2026-04-03T10:20:00','PDF'),
  ('RPT-006','ADV002','Trust & Estate Summary — The Delgado Family','Trust & Estate Summary','The Delgado Family','2026-03-28T11:05:00','PDF'),
  ('RPT-007','ADV002','Wallet-Share Growth Analytics','Portfolio Analytics','Top 20 Households','2026-05-12T07:50:00','Dashboard'),
  ('RPT-008','ADV002','Investment Policy Attestation — Q1','Compliance','All Households','2026-04-06T15:10:00','PDF')
AS t(report_id, advisor_id, title, report_type, scope_label, updated_at, format);

-- ---------------------------------------------------------------------------
-- Leadership Dashboard (SS5, Plan 7). Per-advisor tables filtered by
-- :advisor_id at query time. Pixel-exact to screenshot 5 for ADV002;
-- ADV001 seeded with a plausible variant so the advisor picker stays live.
-- ---------------------------------------------------------------------------

-- Team Productivity headline metrics (1 row/advisor).
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_leadership_activity_metrics AS
SELECT advisor_id,
  CAST(meetings_held AS INT) AS meetings_held,
  CAST(meetings_delta AS DOUBLE) AS meetings_delta,
  CAST(plans_delivered AS INT) AS plans_delivered,
  CAST(plans_delta AS DOUBLE) AS plans_delta,
  CAST(nba_total AS INT) AS nba_total,
  CAST(nba_delta AS DOUBLE) AS nba_delta,
  CAST(followup_sla_pct AS DOUBLE) AS followup_sla_pct,
  CAST(followup_sla_delta AS DOUBLE) AS followup_sla_delta,
  ai_insight
FROM VALUES
  ('ADV002',1214,9,862,12,3521,15,94.2,3.1,'Teams with >15 client meetings per advisor are 2.1x more likely to convert opportunities.'),
  ('ADV001',1088,6,760,8,3140,11,91.5,2.4,'Sustained meeting cadence is the strongest leading indicator of pipeline conversion.'),
  ('ALL',2302,7.5,1622,10,6661,13,92.85,2.75,'Teams with >15 client meetings per advisor are 2.1x more likely to convert opportunities.')
AS t(advisor_id, meetings_held, meetings_delta, plans_delivered, plans_delta, nba_total, nba_delta, followup_sla_pct, followup_sla_delta, ai_insight);

-- Team Productivity activity-mix donut (5 rows/advisor).
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_leadership_activity_mix AS
SELECT advisor_id, mix_label, CAST(mix_pct AS DOUBLE) AS mix_pct, CAST(sort_order AS INT) AS sort_order
FROM VALUES
  ('ADV002','Client Meetings',46,1),
  ('ADV002','Prospecting',22,2),
  ('ADV002','Plan Delivery',17,3),
  ('ADV002','Follow-up',10,4),
  ('ADV002','Admin & Other',5,5),
  ('ADV001','Client Meetings',42,1),
  ('ADV001','Prospecting',24,2),
  ('ADV001','Plan Delivery',18,3),
  ('ADV001','Follow-up',11,4),
  ('ADV001','Admin & Other',5,5),
  ('ALL','Client Meetings',44,1),
  ('ALL','Prospecting',23,2),
  ('ALL','Plan Delivery',18,3),
  ('ALL','Follow-up',10,4),
  ('ALL','Admin & Other',5,5)
AS t(advisor_id, mix_label, mix_pct, sort_order);

-- Growth: monthly wallet-share trend + pipeline stacked-area bands.
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_leadership_growth AS
SELECT advisor_id, month, CAST(sort_order AS INT) AS sort_order,
  CAST(wallet_share AS DOUBLE) AS wallet_share,
  CAST(pipe_highly_probable AS DOUBLE) AS pipe_highly_probable,
  CAST(pipe_probable AS DOUBLE) AS pipe_probable,
  CAST(pipe_possible AS DOUBLE) AS pipe_possible
FROM VALUES
  -- Non-linear but net-positive series: a strong Feb, a Mar consolidation
  -- (wallet-share + highly-probable pipeline both dip as deals slip a stage or
  -- close), an Apr rebound, then a May push. Reads like a real book, not a ramp.
  ('ADV002','Jan',1,1.42,120000000,96000000,54000000),
  ('ADV002','Feb',2,1.66,149000000,102000000,61000000),
  ('ADV002','Mar',3,1.57,133000000,119000000,57000000),
  ('ADV002','Apr',4,1.98,172000000,121000000,80000000),
  ('ADV002','May',5,2.61,186000000,142000000,84000000),
  ('ADV001','Jan',1,1.30,110000000,90000000,50000000),
  ('ADV001','Feb',2,1.52,133000000,93000000,58000000),
  ('ADV001','Mar',3,1.74,127000000,113000000,53000000),
  ('ADV001','Apr',4,1.63,152000000,120000000,67000000),
  ('ADV001','May',5,2.48,174000000,132000000,78000000),
  ('ALL','Jan',1,1.36,230000000,186000000,104000000),
  ('ALL','Feb',2,1.59,282000000,195000000,119000000),
  ('ALL','Mar',3,1.66,260000000,232000000,110000000),
  ('ALL','Apr',4,1.81,324000000,241000000,147000000),
  ('ALL','May',5,2.55,364000000,274000000,162000000)
AS t(advisor_id, month, sort_order, wallet_share, pipe_highly_probable, pipe_probable, pipe_possible);

-- Defense: at-risk breakdown + outreach coverage (1 row/advisor).
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_leadership_defense AS
SELECT advisor_id,
  CAST(at_risk_total AS INT) AS at_risk_total,
  CAST(high_risk AS INT) AS high_risk,
  CAST(moderate_risk AS INT) AS moderate_risk,
  CAST(watch AS INT) AS watch,
  CAST(at_risk_delta AS DOUBLE) AS at_risk_delta,
  CAST(outreach_coverage AS DOUBLE) AS outreach_coverage,
  CAST(coverage_delta AS DOUBLE) AS coverage_delta,
  CAST(unresolved_red_flags AS INT) AS unresolved_red_flags,
  CAST(held_away_converted AS DOUBLE) AS held_away_converted,
  ai_insight
FROM VALUES
  ('ADV002',128,28,60,40,6,64,8,7,182000000,'Increasing outreach to Watch segment could reduce future attrition risk by 18%.'),
  ('ADV001',112,22,54,36,4,58,6,5,146000000,'Watch-segment outreach remains the highest-leverage retention lever this quarter.'),
  ('ALL',240,50,114,76,5,61,7,12,328000000,'Increasing outreach to Watch segment could reduce future attrition risk by 18%.')
AS t(advisor_id, at_risk_total, high_risk, moderate_risk, watch, at_risk_delta, outreach_coverage, coverage_delta, unresolved_red_flags, held_away_converted, ai_insight);

-- Forecasting: monthly commit / best-case / downside fan (per advisor).
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_leadership_forecast AS
SELECT advisor_id, month, CAST(sort_order AS INT) AS sort_order,
  CAST(commit AS DOUBLE) AS commit,
  CAST(best_case AS DOUBLE) AS best_case,
  CAST(downside AS DOUBLE) AS downside
FROM VALUES
  ('ADV002','May',1,372000000,372000000,372000000),
  ('ADV002','Jun',2,392000000,448000000,338000000),
  ('ADV002','Jul',3,412000000,512000000,301000000),
  ('ADV001','May',1,350000000,350000000,350000000),
  ('ADV001','Jun',2,370000000,420000000,320000000),
  ('ADV001','Jul',3,388000000,478000000,286000000),
  ('ALL','May',1,722000000,722000000,722000000),
  ('ALL','Jun',2,762000000,868000000,658000000),
  ('ALL','Jul',3,800000000,990000000,587000000)
AS t(advisor_id, month, sort_order, commit, best_case, downside);

-- Forecasting: Key Outlook Indicators (4 rows/advisor).
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_leadership_outlook AS
SELECT advisor_id, indicator, status, CAST(sort_order AS INT) AS sort_order
FROM VALUES
  ('ADV002','Market Environment','Stable',1),
  ('ADV002','Client Sentiment','Improving',2),
  ('ADV002','Conversion Momentum','Strong',3),
  ('ADV002','Pipeline Quality','Healthy',4),
  ('ADV001','Market Environment','Stable',1),
  ('ADV001','Client Sentiment','Improving',2),
  ('ADV001','Conversion Momentum','Strong',3),
  ('ADV001','Pipeline Quality','Healthy',4),
  ('ALL','Market Environment','Stable',1),
  ('ALL','Client Sentiment','Improving',2),
  ('ALL','Conversion Momentum','Strong',3),
  ('ALL','Pipeline Quality','Healthy',4)
AS t(advisor_id, indicator, status, sort_order);

-- Leadership retention trend — monthly household-retention rate per advisor
-- (~0.90–0.98, trending up). Drives the Leadership retention line chart.
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_leadership_retention AS
SELECT advisor_id, month,
  CAST(retention_rate AS DOUBLE) AS retention_rate,
  CAST(sort_order AS INT) AS sort_order
FROM VALUES
  ('ADV002','Dec',1,0.912),
  ('ADV002','Jan',2,0.921),
  ('ADV002','Feb',3,0.934),
  ('ADV002','Mar',4,0.948),
  ('ADV002','Apr',5,0.961),
  ('ADV002','May',6,0.973),
  ('ADV001','Dec',1,0.905),
  ('ADV001','Jan',2,0.913),
  ('ADV001','Feb',3,0.922),
  ('ADV001','Mar',4,0.936),
  ('ADV001','Apr',5,0.949),
  ('ADV001','May',6,0.958),
  ('ALL','Dec',1,0.909),
  ('ALL','Jan',2,0.917),
  ('ALL','Feb',3,0.928),
  ('ALL','Mar',4,0.942),
  ('ALL','Apr',5,0.955),
  ('ALL','May',6,0.966)
AS t(advisor_id, month, sort_order, retention_rate);

-- Wallet Share Growth detail (per-advisor monthly gain series) — F2 report.
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_leadership_wallet_growth_detail AS
SELECT advisor_id, advisor, month, CAST(sort_order AS INT) AS sort_order,
  CAST(wallet_share_gain AS DOUBLE) AS wallet_share_gain,
  CAST(net_new_assets AS DOUBLE) AS net_new_assets,
  CAST(households_expanded AS INT) AS households_expanded
FROM VALUES
  -- Mirror leadership_growth's non-linear shape: Feb strength, a Mar dip as
  -- net-new-asset capture slows, uneven Apr recovery, May push. Households
  -- expanded stalls in the soft months rather than climbing every step.
  ('ADV001','Alex Smith','Jan',1,1.30,110000000,3),
  ('ADV001','Alex Smith','Feb',2,1.52,133000000,5),
  ('ADV001','Alex Smith','Mar',3,1.74,127000000,4),
  ('ADV001','Alex Smith','Apr',4,1.63,152000000,4),
  ('ADV001','Alex Smith','May',5,2.48,174000000,7),
  ('ADV002','Sarah Johnson','Jan',1,1.42,120000000,3),
  ('ADV002','Sarah Johnson','Feb',2,1.66,149000000,5),
  ('ADV002','Sarah Johnson','Mar',3,1.57,133000000,4),
  ('ADV002','Sarah Johnson','Apr',4,1.98,172000000,6),
  ('ADV002','Sarah Johnson','May',5,2.61,186000000,6),
  ('ALL','All Advisors','Jan',1,1.36,230000000,6),
  ('ALL','All Advisors','Feb',2,1.59,282000000,10),
  ('ALL','All Advisors','Mar',3,1.66,260000000,8),
  ('ALL','All Advisors','Apr',4,1.81,324000000,10),
  ('ALL','All Advisors','May',5,2.55,360000000,13)
AS t(advisor_id, advisor, month, sort_order, wallet_share_gain, net_new_assets, households_expanded);

-- Attrition Coverage detail (per-advisor at-risk coverage) — F2 report.
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_leadership_attrition_coverage_detail AS
SELECT advisor_id, advisor,
  CAST(at_risk_households AS INT) AS at_risk_households,
  CAST(outreach_coverage_pct AS DOUBLE) AS outreach_coverage_pct,
  CAST(coverage_delta AS DOUBLE) AS coverage_delta,
  CAST(households_retained AS INT) AS households_retained,
  CAST(red_flags_open AS INT) AS red_flags_open
FROM VALUES
  ('ADV001','Alex Smith',112,58,6,9,5),
  ('ADV002','Sarah Johnson',128,64,8,11,7),
  ('ALL','All Advisors',240,61,7,20,12)
AS t(advisor_id, advisor, at_risk_households, outreach_coverage_pct, coverage_delta, households_retained, red_flags_open);

-- ---------------------------------------------------------------------------
-- System status — firm-wide singleton for the TopBar Databricks-native
-- intelligence chips (docs-ingested freshness + model-refresh freshness).
-- Timestamps are FIXED literals a few hours before the demo's "today"
-- (morning briefings, 2026-05-04) so the relative-time chips read sensibly.
-- ---------------------------------------------------------------------------
-- docs_ingested_ago / model_refreshed_ago are pre-formatted relative-time
-- STRINGS so the TopBar chips render a stable label without wall-clock math
-- (the demo clock is fixed ~2026 but real time drifts). Timestamps retained.
CREATE OR REPLACE TABLE {{SCHEMA_FQN}}.gold_app_system_status AS
SELECT
  CAST(docs_ingested AS INT) AS docs_ingested,
  CAST(docs_ingested_at AS TIMESTAMP) AS docs_ingested_at,
  docs_ingested_ago,
  CAST(model_refreshed_at AS TIMESTAMP) AS model_refreshed_at,
  model_refreshed_ago,
  model_name
FROM VALUES
  (149,'2026-05-04T02:15:00','3h ago','2026-05-04T05:30:00','5h ago','databricks-meta-llama-3-3-70b-instruct')
AS t(docs_ingested, docs_ingested_at, docs_ingested_ago, model_refreshed_at, model_refreshed_ago, model_name);

-- Done. All app-facing tables rebuilt in {{SCHEMA_FQN}}.

-- === BEGIN generated: 11 new families (round 4) ===

INSERT INTO {{SCHEMA_FQN}}.gold_app_households (household_id, advisor_id, name, tier, location, family_members, trust_officer, relationship_since, next_review, est_total_wealth, managed_assets, held_away_assets, wallet_share, attrition_level, trust_entities, access_tier) VALUES
  ('HH_HARRINGTON', 'ADV001', 'The Sorensen Family', 'HNW', 'Denver, Colorado, USA', 5, 'Jennifer Taylor', 2016, 'Aug 12, 2025', 123000000, 82000000, 41000000, 67, 'Low', 3, 'standard'),
  ('HH_OKONKWO', 'ADV001', 'The Okonkwo Family', 'UHNW', 'Houston, Texas, USA', 6, 'Jennifer Taylor', 2013, 'Jul 28, 2025', 550000000, 340000000, 210000000, 62, 'Moderate', 4, 'standard'),
  ('HH_VANCE', 'ADV001', 'The Vance Family', 'HNW', 'Seattle, Washington, USA', 4, 'Jennifer Taylor', 2018, 'Sep 09, 2025', 87000000, 58000000, 29000000, 67, 'Low', 2, 'standard'),
  ('HH_ROSSI', 'ADV001', 'The Rossi Family', 'UHNW', 'Miami, Florida, USA', 8, 'Jennifer Taylor', 2011, 'Jun 18, 2025', 1200000000, 720000000, 480000000, 60, 'Moderate', 6, 'standard'),
  ('HH_BERGSTROM', 'ADV001', 'The Bergstrom Family', 'HNW', 'Minneapolis, Minnesota, USA', 4, 'Jennifer Taylor', 2019, 'Aug 25, 2025', 66000000, 44000000, 22000000, 67, 'Low', 2, 'standard'),
  ('HH_PATEL', 'ADV001', 'The Patel Family', 'UHNW', 'San Jose, California, USA', 5, 'Jennifer Taylor', 2020, 'Jul 02, 2025', 420000000, 265000000, 155000000, 63, 'Elevated', 3, 'standard'),
  ('HH_LINDQVIST', 'ADV002', 'The Lindqvist Family', 'HNW', 'Portland, Oregon, USA', 5, 'Marcus Reed', 2017, 'Aug 30, 2025', 114000000, 76000000, 38000000, 67, 'Low', 3, 'standard'),
  ('HH_MERCADO', 'ADV002', 'The Mercado Family', 'UHNW', 'San Diego, California, USA', 6, 'Marcus Reed', 2014, 'Jul 21, 2025', 660000000, 410000000, 250000000, 62, 'Moderate', 4, 'standard'),
  ('HH_ASHFORD', 'ADV002', 'The Ashford Family', 'UHNW', 'Atlanta, Georgia, USA', 7, 'Marcus Reed', 2012, 'Jun 27, 2025', 950000000, 590000000, 360000000, 62, 'Low', 5, 'standard'),
  ('HH_TREMAINE', 'ADV002', 'The Tremaine Family', 'HNW', 'Nashville, Tennessee, USA', 4, 'Marcus Reed', 2018, 'Sep 03, 2025', 94000000, 63000000, 31000000, 67, 'Moderate', 2, 'standard'),
  ('HH_KOWALSKI', 'ADV002', 'The Kowalski Family', 'UHNW', 'Chicago, Illinois, USA', 5, 'Marcus Reed', 2015, 'Jul 11, 2025', 510000000, 320000000, 190000000, 63, 'Low', 3, 'standard');


INSERT INTO {{SCHEMA_FQN}}.gold_app_household_signals (household_id, responsiveness_narrative, engagement_score, financial_complexity, propensity_to_expand, liquidity_signal, nextgen_signal, philanthropic_signal) VALUES
  ('HH_HARRINGTON', 'The Sorensen family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'Moderate', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising'),
  ('HH_OKONKWO', 'The Okonkwo family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'High', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising'),
  ('HH_VANCE', 'The Vance family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'Moderate', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising'),
  ('HH_ROSSI', 'The Rossi family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'High', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising'),
  ('HH_BERGSTROM', 'The Bergstrom family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'Moderate', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising'),
  ('HH_PATEL', 'The Patel family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'High', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising'),
  ('HH_LINDQVIST', 'The Lindqvist family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'Moderate', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising'),
  ('HH_MERCADO', 'The Mercado family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'High', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising'),
  ('HH_ASHFORD', 'The Ashford family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'High', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising'),
  ('HH_TREMAINE', 'The Tremaine family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'Moderate', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising'),
  ('HH_KOWALSKI', 'The Kowalski family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning.', 'Strong', 'High', 'High', 'Liquidity Event Possible', 'Next-gen Engagement', 'Philanthropic Interest Rising');


INSERT INTO {{SCHEMA_FQN}}.gold_app_household_assets (household_id, category, managed_value, held_away_value) VALUES
  ('HH_HARRINGTON', 'Public Equities', 41000000, 20500000),
  ('HH_HARRINGTON', 'Private Investments', 24600000, 12300000),
  ('HH_HARRINGTON', 'Fixed Income & Cash', 16400000, 8200000),
  ('HH_OKONKWO', 'Public Equities', 170000000, 105000000),
  ('HH_OKONKWO', 'Private Investments', 102000000, 63000000),
  ('HH_OKONKWO', 'Fixed Income & Cash', 68000000, 42000000),
  ('HH_VANCE', 'Public Equities', 29000000, 14500000),
  ('HH_VANCE', 'Private Investments', 17400000, 8700000),
  ('HH_VANCE', 'Fixed Income & Cash', 11600000, 5800000),
  ('HH_ROSSI', 'Public Equities', 360000000, 240000000),
  ('HH_ROSSI', 'Private Investments', 216000000, 144000000),
  ('HH_ROSSI', 'Fixed Income & Cash', 144000000, 96000000),
  ('HH_BERGSTROM', 'Public Equities', 22000000, 11000000),
  ('HH_BERGSTROM', 'Private Investments', 13200000, 6600000),
  ('HH_BERGSTROM', 'Fixed Income & Cash', 8800000, 4400000),
  ('HH_PATEL', 'Public Equities', 132500000, 77500000),
  ('HH_PATEL', 'Private Investments', 79500000, 46500000),
  ('HH_PATEL', 'Fixed Income & Cash', 53000000, 31000000),
  ('HH_LINDQVIST', 'Public Equities', 38000000, 19000000),
  ('HH_LINDQVIST', 'Private Investments', 22800000, 11400000),
  ('HH_LINDQVIST', 'Fixed Income & Cash', 15200000, 7600000),
  ('HH_MERCADO', 'Public Equities', 205000000, 125000000),
  ('HH_MERCADO', 'Private Investments', 123000000, 75000000),
  ('HH_MERCADO', 'Fixed Income & Cash', 82000000, 50000000),
  ('HH_ASHFORD', 'Public Equities', 295000000, 180000000),
  ('HH_ASHFORD', 'Private Investments', 177000000, 108000000),
  ('HH_ASHFORD', 'Fixed Income & Cash', 118000000, 72000000),
  ('HH_TREMAINE', 'Public Equities', 31500000, 15500000),
  ('HH_TREMAINE', 'Private Investments', 18900000, 9300000),
  ('HH_TREMAINE', 'Fixed Income & Cash', 12600000, 6200000),
  ('HH_KOWALSKI', 'Public Equities', 160000000, 95000000),
  ('HH_KOWALSKI', 'Private Investments', 96000000, 57000000),
  ('HH_KOWALSKI', 'Fixed Income & Cash', 64000000, 38000000);


INSERT INTO {{SCHEMA_FQN}}.gold_app_wallet_share (household_id, opportunity_area, current_value, opportunity_value, conversion_prob) VALUES
  ('HH_HARRINGTON', 'Held-away consolidation', 82000000, 24600000, 0.62),
  ('HH_HARRINGTON', 'Trust & estate services', 32800000, 12300000, 0.55),
  ('HH_OKONKWO', 'Held-away consolidation', 340000000, 126000000, 0.62),
  ('HH_OKONKWO', 'Trust & estate services', 136000000, 63000000, 0.55),
  ('HH_VANCE', 'Held-away consolidation', 58000000, 17400000, 0.62),
  ('HH_VANCE', 'Trust & estate services', 23200000, 8700000, 0.55),
  ('HH_ROSSI', 'Held-away consolidation', 720000000, 288000000, 0.62),
  ('HH_ROSSI', 'Trust & estate services', 288000000, 144000000, 0.55),
  ('HH_BERGSTROM', 'Held-away consolidation', 44000000, 13200000, 0.62),
  ('HH_BERGSTROM', 'Trust & estate services', 17600000, 6600000, 0.55),
  ('HH_PATEL', 'Held-away consolidation', 265000000, 93000000, 0.62),
  ('HH_PATEL', 'Trust & estate services', 106000000, 46500000, 0.55),
  ('HH_LINDQVIST', 'Held-away consolidation', 76000000, 22800000, 0.62),
  ('HH_LINDQVIST', 'Trust & estate services', 30400000, 11400000, 0.55),
  ('HH_MERCADO', 'Held-away consolidation', 410000000, 150000000, 0.62),
  ('HH_MERCADO', 'Trust & estate services', 164000000, 75000000, 0.55),
  ('HH_ASHFORD', 'Held-away consolidation', 590000000, 216000000, 0.62),
  ('HH_ASHFORD', 'Trust & estate services', 236000000, 108000000, 0.55),
  ('HH_TREMAINE', 'Held-away consolidation', 63000000, 18600000, 0.62),
  ('HH_TREMAINE', 'Trust & estate services', 25200000, 9300000, 0.55),
  ('HH_KOWALSKI', 'Held-away consolidation', 320000000, 114000000, 0.62),
  ('HH_KOWALSKI', 'Trust & estate services', 128000000, 57000000, 0.55);


INSERT INTO {{SCHEMA_FQN}}.gold_app_attrition_risk (household_id, risk_level, score, risk_factors, evidence_tags) VALUES
  ('HH_HARRINGTON', 'Low', 21, ARRAY('Consistent multi-year engagement', 'Stable review cadence'), ARRAY('CRM Activity', 'Portfolio')),
  ('HH_OKONKWO', 'Moderate', 47, ARRAY('Engagement cadence softening', 'Held-away balances at competitor firms'), ARRAY('CRM Activity', 'Portfolio')),
  ('HH_VANCE', 'Low', 24, ARRAY('Consistent multi-year engagement', 'Stable review cadence'), ARRAY('CRM Activity', 'Portfolio')),
  ('HH_ROSSI', 'Moderate', 52, ARRAY('Engagement cadence softening', 'Held-away balances at competitor firms'), ARRAY('CRM Activity', 'Portfolio')),
  ('HH_BERGSTROM', 'Low', 19, ARRAY('Consistent multi-year engagement', 'Stable review cadence'), ARRAY('CRM Activity', 'Portfolio')),
  ('HH_PATEL', 'Elevated', 64, ARRAY('Engagement cadence softening', 'Held-away balances at competitor firms'), ARRAY('CRM Activity', 'Market Data', 'External Signals')),
  ('HH_LINDQVIST', 'Low', 22, ARRAY('Consistent multi-year engagement', 'Stable review cadence'), ARRAY('CRM Activity', 'Portfolio')),
  ('HH_MERCADO', 'Moderate', 49, ARRAY('Engagement cadence softening', 'Held-away balances at competitor firms'), ARRAY('CRM Activity', 'Portfolio')),
  ('HH_ASHFORD', 'Low', 26, ARRAY('Consistent multi-year engagement', 'Stable review cadence'), ARRAY('CRM Activity', 'Portfolio')),
  ('HH_TREMAINE', 'Moderate', 51, ARRAY('Engagement cadence softening', 'Held-away balances at competitor firms'), ARRAY('CRM Activity', 'Portfolio')),
  ('HH_KOWALSKI', 'Low', 23, ARRAY('Consistent multi-year engagement', 'Stable review cadence'), ARRAY('CRM Activity', 'Portfolio'));


INSERT INTO {{SCHEMA_FQN}}.gold_app_relationship_activity (household_id, activity_date, event, actor, icon_type) VALUES
  ('HH_HARRINGTON', 'May 02, 2026', 'Quarterly portfolio review completed with the Sorensen family.', 'Advisor', 'meeting'),
  ('HH_HARRINGTON', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_HARRINGTON', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document'),
  ('HH_OKONKWO', 'May 02, 2026', 'Quarterly portfolio review completed with the Okonkwo family.', 'Advisor', 'meeting'),
  ('HH_OKONKWO', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_OKONKWO', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document'),
  ('HH_VANCE', 'May 02, 2026', 'Quarterly portfolio review completed with the Vance family.', 'Advisor', 'meeting'),
  ('HH_VANCE', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_VANCE', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document'),
  ('HH_ROSSI', 'May 02, 2026', 'Quarterly portfolio review completed with the Rossi family.', 'Advisor', 'meeting'),
  ('HH_ROSSI', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_ROSSI', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document'),
  ('HH_BERGSTROM', 'May 02, 2026', 'Quarterly portfolio review completed with the Bergstrom family.', 'Advisor', 'meeting'),
  ('HH_BERGSTROM', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_BERGSTROM', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document'),
  ('HH_PATEL', 'May 02, 2026', 'Quarterly portfolio review completed with the Patel family.', 'Advisor', 'meeting'),
  ('HH_PATEL', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_PATEL', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document'),
  ('HH_LINDQVIST', 'May 02, 2026', 'Quarterly portfolio review completed with the Lindqvist family.', 'Advisor', 'meeting'),
  ('HH_LINDQVIST', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_LINDQVIST', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document'),
  ('HH_MERCADO', 'May 02, 2026', 'Quarterly portfolio review completed with the Mercado family.', 'Advisor', 'meeting'),
  ('HH_MERCADO', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_MERCADO', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document'),
  ('HH_ASHFORD', 'May 02, 2026', 'Quarterly portfolio review completed with the Ashford family.', 'Advisor', 'meeting'),
  ('HH_ASHFORD', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_ASHFORD', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document'),
  ('HH_TREMAINE', 'May 02, 2026', 'Quarterly portfolio review completed with the Tremaine family.', 'Advisor', 'meeting'),
  ('HH_TREMAINE', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_TREMAINE', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document'),
  ('HH_KOWALSKI', 'May 02, 2026', 'Quarterly portfolio review completed with the Kowalski family.', 'Advisor', 'meeting'),
  ('HH_KOWALSKI', 'Apr 18, 2026', 'Trust & estate planning follow-up scheduled.', 'Advisor', 'note'),
  ('HH_KOWALSKI', 'Apr 03, 2026', 'Held-away asset statement received and reviewed.', 'System', 'document');


INSERT INTO {{SCHEMA_FQN}}.gold_app_next_best_actions (household_id, title, body, priority, agent_generated) VALUES
  ('HH_HARRINGTON', 'Schedule wallet-share consolidation review', 'Roughly 41M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_HARRINGTON', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true),
  ('HH_OKONKWO', 'Schedule wallet-share consolidation review', 'Roughly 210M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_OKONKWO', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true),
  ('HH_VANCE', 'Schedule wallet-share consolidation review', 'Roughly 29M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_VANCE', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true),
  ('HH_ROSSI', 'Schedule wallet-share consolidation review', 'Roughly 480M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_ROSSI', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true),
  ('HH_BERGSTROM', 'Schedule wallet-share consolidation review', 'Roughly 22M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_BERGSTROM', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true),
  ('HH_PATEL', 'Schedule wallet-share consolidation review', 'Roughly 155M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_PATEL', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true),
  ('HH_LINDQVIST', 'Schedule wallet-share consolidation review', 'Roughly 38M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_LINDQVIST', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true),
  ('HH_MERCADO', 'Schedule wallet-share consolidation review', 'Roughly 250M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_MERCADO', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true),
  ('HH_ASHFORD', 'Schedule wallet-share consolidation review', 'Roughly 360M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_ASHFORD', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true),
  ('HH_TREMAINE', 'Schedule wallet-share consolidation review', 'Roughly 31M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_TREMAINE', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true),
  ('HH_KOWALSKI', 'Schedule wallet-share consolidation review', 'Roughly 190M sits at competitor firms — propose a consolidation conversation.', 'High', true),
  ('HH_KOWALSKI', 'Refresh trust distribution strategy', 'A trust in this household is due for a periodic review of its distribution provisions.', 'Medium', true);


INSERT INTO {{SCHEMA_FQN}}.gold_app_relationship_scores (household_id, trust_referral_likelihood, expansion_propensity, referral_spark, expansion_spark) VALUES
  ('HH_HARRINGTON', 74, 68, ARRAY(58.0, 60.0, 62.0, 64.0, 66.0, 67.0, 68.0), ARRAY(54.0, 56.0, 58.0, 60.0, 62.0, 63.0, 64.0)),
  ('HH_OKONKWO', 61, 55, ARRAY(45.0, 47.0, 49.0, 51.0, 53.0, 54.0, 55.0), ARRAY(41.0, 43.0, 45.0, 47.0, 49.0, 50.0, 51.0)),
  ('HH_VANCE', 74, 68, ARRAY(58.0, 60.0, 62.0, 64.0, 66.0, 67.0, 68.0), ARRAY(54.0, 56.0, 58.0, 60.0, 62.0, 63.0, 64.0)),
  ('HH_ROSSI', 61, 55, ARRAY(45.0, 47.0, 49.0, 51.0, 53.0, 54.0, 55.0), ARRAY(41.0, 43.0, 45.0, 47.0, 49.0, 50.0, 51.0)),
  ('HH_BERGSTROM', 74, 68, ARRAY(58.0, 60.0, 62.0, 64.0, 66.0, 67.0, 68.0), ARRAY(54.0, 56.0, 58.0, 60.0, 62.0, 63.0, 64.0)),
  ('HH_PATEL', 61, 55, ARRAY(45.0, 47.0, 49.0, 51.0, 53.0, 54.0, 55.0), ARRAY(41.0, 43.0, 45.0, 47.0, 49.0, 50.0, 51.0)),
  ('HH_LINDQVIST', 74, 68, ARRAY(58.0, 60.0, 62.0, 64.0, 66.0, 67.0, 68.0), ARRAY(54.0, 56.0, 58.0, 60.0, 62.0, 63.0, 64.0)),
  ('HH_MERCADO', 61, 55, ARRAY(45.0, 47.0, 49.0, 51.0, 53.0, 54.0, 55.0), ARRAY(41.0, 43.0, 45.0, 47.0, 49.0, 50.0, 51.0)),
  ('HH_ASHFORD', 74, 68, ARRAY(58.0, 60.0, 62.0, 64.0, 66.0, 67.0, 68.0), ARRAY(54.0, 56.0, 58.0, 60.0, 62.0, 63.0, 64.0)),
  ('HH_TREMAINE', 61, 55, ARRAY(45.0, 47.0, 49.0, 51.0, 53.0, 54.0, 55.0), ARRAY(41.0, 43.0, 45.0, 47.0, 49.0, 50.0, 51.0)),
  ('HH_KOWALSKI', 74, 68, ARRAY(58.0, 60.0, 62.0, 64.0, 66.0, 67.0, 68.0), ARRAY(54.0, 56.0, 58.0, 60.0, 62.0, 63.0, 64.0));


INSERT INTO {{SCHEMA_FQN}}.gold_app_liabilities (household_id, liability_type, balance, rate, lender) VALUES
  ('HH_HARRINGTON', 'Securities-Based Line of Credit', 6560000, 5.60, 'Meridian Partners'),
  ('HH_OKONKWO', 'Securities-Based Line of Credit', 27200000, 5.60, 'Meridian Partners'),
  ('HH_VANCE', 'Securities-Based Line of Credit', 4640000, 5.60, 'Meridian Partners'),
  ('HH_ROSSI', 'Securities-Based Line of Credit', 57600000, 5.60, 'Meridian Partners'),
  ('HH_BERGSTROM', 'Securities-Based Line of Credit', 3520000, 5.60, 'Meridian Partners'),
  ('HH_PATEL', 'Securities-Based Line of Credit', 21200000, 5.60, 'Meridian Partners'),
  ('HH_LINDQVIST', 'Securities-Based Line of Credit', 6080000, 5.60, 'Meridian Partners'),
  ('HH_MERCADO', 'Securities-Based Line of Credit', 32800000, 5.60, 'Meridian Partners'),
  ('HH_ASHFORD', 'Securities-Based Line of Credit', 47200000, 5.60, 'Meridian Partners'),
  ('HH_TREMAINE', 'Securities-Based Line of Credit', 5040000, 5.60, 'Meridian Partners'),
  ('HH_KOWALSKI', 'Securities-Based Line of Credit', 25600000, 5.60, 'Meridian Partners');


INSERT INTO {{SCHEMA_FQN}}.gold_app_trusts (trust_id, household_id, trust_name, trust_type, trustee, funded_value, status, next_review, market_value) VALUES
  ('TR_HARR1', 'HH_HARRINGTON', 'Sorensen Family Trust', 'Revocable Living Trust', 'Meridian Partners', 41000000, 'Active', 'Aug 12, 2025', 41000000),
  ('TR_OKON1', 'HH_OKONKWO', 'Okonkwo Family Trust', 'Revocable Living Trust', 'Meridian Partners', 170000000, 'Active', 'Jul 28, 2025', 170000000),
  ('TR_VANC1', 'HH_VANCE', 'Vance Family Trust', 'Revocable Living Trust', 'Meridian Partners', 29000000, 'Active', 'Sep 09, 2025', 29000000),
  ('TR_ROSS1', 'HH_ROSSI', 'Rossi Family Trust', 'Revocable Living Trust', 'Meridian Partners', 360000000, 'Active', 'Jun 18, 2025', 360000000),
  ('TR_BERG1', 'HH_BERGSTROM', 'Bergstrom Family Trust', 'Revocable Living Trust', 'Meridian Partners', 22000000, 'Active', 'Aug 25, 2025', 22000000),
  ('TR_PATE1', 'HH_PATEL', 'Patel Family Trust', 'Revocable Living Trust', 'Meridian Partners', 132500000, 'Active', 'Jul 02, 2025', 132500000),
  ('TR_LIND1', 'HH_LINDQVIST', 'Lindqvist Family Trust', 'Revocable Living Trust', 'Meridian Partners', 38000000, 'Active', 'Aug 30, 2025', 38000000),
  ('TR_MERC1', 'HH_MERCADO', 'Mercado Family Trust', 'Revocable Living Trust', 'Meridian Partners', 205000000, 'Active', 'Jul 21, 2025', 205000000),
  ('TR_ASHF1', 'HH_ASHFORD', 'Ashford Family Trust', 'Revocable Living Trust', 'Meridian Partners', 295000000, 'Active', 'Jun 27, 2025', 295000000),
  ('TR_TREM1', 'HH_TREMAINE', 'Tremaine Family Trust', 'Revocable Living Trust', 'Meridian Partners', 31500000, 'Active', 'Sep 03, 2025', 31500000),
  ('TR_KOWA1', 'HH_KOWALSKI', 'Kowalski Family Trust', 'Revocable Living Trust', 'Meridian Partners', 160000000, 'Active', 'Jul 11, 2025', 160000000);


INSERT INTO {{SCHEMA_FQN}}.gold_app_estate_workflow (household_id, milestone, status, due_date, sort_order) VALUES
  ('HH_HARRINGTON', 'Trust review', 'Complete', 'Aug 12, 2025', 0),
  ('HH_HARRINGTON', 'Beneficiary confirmation', 'In Progress', 'Aug 12, 2025', 1),
  ('HH_HARRINGTON', 'Distribution planning', 'Not Started', 'Aug 12, 2025', 2),
  ('HH_OKONKWO', 'Trust review', 'Complete', 'Jul 28, 2025', 0),
  ('HH_OKONKWO', 'Beneficiary confirmation', 'In Progress', 'Jul 28, 2025', 1),
  ('HH_OKONKWO', 'Distribution planning', 'Not Started', 'Jul 28, 2025', 2),
  ('HH_VANCE', 'Trust review', 'Complete', 'Sep 09, 2025', 0),
  ('HH_VANCE', 'Beneficiary confirmation', 'In Progress', 'Sep 09, 2025', 1),
  ('HH_VANCE', 'Distribution planning', 'Not Started', 'Sep 09, 2025', 2),
  ('HH_ROSSI', 'Trust review', 'Complete', 'Jun 18, 2025', 0),
  ('HH_ROSSI', 'Beneficiary confirmation', 'In Progress', 'Jun 18, 2025', 1),
  ('HH_ROSSI', 'Distribution planning', 'Not Started', 'Jun 18, 2025', 2),
  ('HH_BERGSTROM', 'Trust review', 'Complete', 'Aug 25, 2025', 0),
  ('HH_BERGSTROM', 'Beneficiary confirmation', 'In Progress', 'Aug 25, 2025', 1),
  ('HH_BERGSTROM', 'Distribution planning', 'Not Started', 'Aug 25, 2025', 2),
  ('HH_PATEL', 'Trust review', 'Complete', 'Jul 02, 2025', 0),
  ('HH_PATEL', 'Beneficiary confirmation', 'In Progress', 'Jul 02, 2025', 1),
  ('HH_PATEL', 'Distribution planning', 'Not Started', 'Jul 02, 2025', 2),
  ('HH_LINDQVIST', 'Trust review', 'Complete', 'Aug 30, 2025', 0),
  ('HH_LINDQVIST', 'Beneficiary confirmation', 'In Progress', 'Aug 30, 2025', 1),
  ('HH_LINDQVIST', 'Distribution planning', 'Not Started', 'Aug 30, 2025', 2),
  ('HH_MERCADO', 'Trust review', 'Complete', 'Jul 21, 2025', 0),
  ('HH_MERCADO', 'Beneficiary confirmation', 'In Progress', 'Jul 21, 2025', 1),
  ('HH_MERCADO', 'Distribution planning', 'Not Started', 'Jul 21, 2025', 2),
  ('HH_ASHFORD', 'Trust review', 'Complete', 'Jun 27, 2025', 0),
  ('HH_ASHFORD', 'Beneficiary confirmation', 'In Progress', 'Jun 27, 2025', 1),
  ('HH_ASHFORD', 'Distribution planning', 'Not Started', 'Jun 27, 2025', 2),
  ('HH_TREMAINE', 'Trust review', 'Complete', 'Sep 03, 2025', 0),
  ('HH_TREMAINE', 'Beneficiary confirmation', 'In Progress', 'Sep 03, 2025', 1),
  ('HH_TREMAINE', 'Distribution planning', 'Not Started', 'Sep 03, 2025', 2),
  ('HH_KOWALSKI', 'Trust review', 'Complete', 'Jul 11, 2025', 0),
  ('HH_KOWALSKI', 'Beneficiary confirmation', 'In Progress', 'Jul 11, 2025', 1),
  ('HH_KOWALSKI', 'Distribution planning', 'Not Started', 'Jul 11, 2025', 2);


INSERT INTO {{SCHEMA_FQN}}.gold_app_beneficiaries (household_id, person_key, person, role, parent_id, parent_key, relationship_type, relationship, date_of_birth, age, status, entitlement, entitlement_pct, linked_trust_id, source_document_id, source_article, notes) VALUES
  ('HH_HARRINGTON', 'harrington_grantor', 'Erik Sorensen', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_HARR1', 'DOC_HARR_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_HARRINGTON', 'harrington_spouse', 'Ingrid Sorensen', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_HARR1', 'DOC_HARR_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_HARRINGTON', 'harrington_child1', 'Lars Sorensen', 'Beneficiary (Child)', 'Erik Sorensen', 'harrington_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_HARR1', 'DOC_HARR_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_HARRINGTON', 'harrington_child2', 'Astrid Sorensen', 'Beneficiary (Child)', 'Erik Sorensen', 'harrington_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_HARR1', 'DOC_HARR_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_OKONKWO', 'okonkwo_grantor', 'Chinedu Okonkwo', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_OKON1', 'DOC_OKON_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_OKONKWO', 'okonkwo_spouse', 'Amara Okonkwo', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_OKON1', 'DOC_OKON_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_OKONKWO', 'okonkwo_child1', 'Emeka Okonkwo', 'Beneficiary (Child)', 'Chinedu Okonkwo', 'okonkwo_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_OKON1', 'DOC_OKON_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_OKONKWO', 'okonkwo_child2', 'Ada Okonkwo', 'Beneficiary (Child)', 'Chinedu Okonkwo', 'okonkwo_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_OKON1', 'DOC_OKON_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_VANCE', 'vance_grantor', 'Gregory Vance', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_VANC1', 'DOC_VANC_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_VANCE', 'vance_spouse', 'Diane Vance', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_VANC1', 'DOC_VANC_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_VANCE', 'vance_child1', 'Preston Vance', 'Beneficiary (Child)', 'Gregory Vance', 'vance_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_VANC1', 'DOC_VANC_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_VANCE', 'vance_child2', 'Chloe Vance', 'Beneficiary (Child)', 'Gregory Vance', 'vance_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_VANC1', 'DOC_VANC_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_ROSSI', 'rossi_grantor', 'Matteo Rossi', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_ROSS1', 'DOC_ROSS_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_ROSSI', 'rossi_spouse', 'Giulia Rossi', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_ROSS1', 'DOC_ROSS_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_ROSSI', 'rossi_child1', 'Luca Rossi', 'Beneficiary (Child)', 'Matteo Rossi', 'rossi_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_ROSS1', 'DOC_ROSS_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_ROSSI', 'rossi_child2', 'Sofia Rossi', 'Beneficiary (Child)', 'Matteo Rossi', 'rossi_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_ROSS1', 'DOC_ROSS_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_BERGSTROM', 'bergstrom_grantor', 'Nils Bergstrom', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_BERG1', 'DOC_BERG_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_BERGSTROM', 'bergstrom_spouse', 'Karin Bergstrom', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_BERG1', 'DOC_BERG_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_BERGSTROM', 'bergstrom_child1', 'Anders Bergstrom', 'Beneficiary (Child)', 'Nils Bergstrom', 'bergstrom_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_BERG1', 'DOC_BERG_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_BERGSTROM', 'bergstrom_child2', 'Elsa Bergstrom', 'Beneficiary (Child)', 'Nils Bergstrom', 'bergstrom_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_BERG1', 'DOC_BERG_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_PATEL', 'patel_grantor', 'Raj Patel', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_PATE1', 'DOC_PATE_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_PATEL', 'patel_spouse', 'Priya Patel', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_PATE1', 'DOC_PATE_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_PATEL', 'patel_child1', 'Arjun Patel', 'Beneficiary (Child)', 'Raj Patel', 'patel_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_PATE1', 'DOC_PATE_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_PATEL', 'patel_child2', 'Anaya Patel', 'Beneficiary (Child)', 'Raj Patel', 'patel_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_PATE1', 'DOC_PATE_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_LINDQVIST', 'lindqvist_grantor', 'Johan Lindqvist', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_LIND1', 'DOC_LIND_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_LINDQVIST', 'lindqvist_spouse', 'Sara Lindqvist', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_LIND1', 'DOC_LIND_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_LINDQVIST', 'lindqvist_child1', 'Erik Lindqvist', 'Beneficiary (Child)', 'Johan Lindqvist', 'lindqvist_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_LIND1', 'DOC_LIND_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_LINDQVIST', 'lindqvist_child2', 'Maja Lindqvist', 'Beneficiary (Child)', 'Johan Lindqvist', 'lindqvist_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_LIND1', 'DOC_LIND_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_MERCADO', 'mercado_grantor', 'Carlos Mercado', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_MERC1', 'DOC_MERC_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_MERCADO', 'mercado_spouse', 'Elena Mercado', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_MERC1', 'DOC_MERC_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_MERCADO', 'mercado_child1', 'Diego Mercado', 'Beneficiary (Child)', 'Carlos Mercado', 'mercado_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_MERC1', 'DOC_MERC_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_MERCADO', 'mercado_child2', 'Lucia Mercado', 'Beneficiary (Child)', 'Carlos Mercado', 'mercado_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_MERC1', 'DOC_MERC_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_ASHFORD', 'ashford_grantor', 'Charles Ashford', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_ASHF1', 'DOC_ASHF_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_ASHFORD', 'ashford_spouse', 'Margaret Ashford', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_ASHF1', 'DOC_ASHF_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_ASHFORD', 'ashford_child1', 'Edward Ashford', 'Beneficiary (Child)', 'Charles Ashford', 'ashford_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_ASHF1', 'DOC_ASHF_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_ASHFORD', 'ashford_child2', 'Victoria Ashford', 'Beneficiary (Child)', 'Charles Ashford', 'ashford_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_ASHF1', 'DOC_ASHF_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_TREMAINE', 'tremaine_grantor', 'Beauregard Tremaine', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_TREM1', 'DOC_TREM_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_TREMAINE', 'tremaine_spouse', 'Colette Tremaine', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_TREM1', 'DOC_TREM_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_TREMAINE', 'tremaine_child1', 'Julian Tremaine', 'Beneficiary (Child)', 'Beauregard Tremaine', 'tremaine_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_TREM1', 'DOC_TREM_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_TREMAINE', 'tremaine_child2', 'Genevieve Tremaine', 'Beneficiary (Child)', 'Beauregard Tremaine', 'tremaine_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_TREM1', 'DOC_TREM_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_KOWALSKI', 'kowalski_grantor', 'Piotr Kowalski', 'Grantor', NULL, NULL, 'grantor', 'Grantor / Primary', '1958-05-12', 67, 'Confirmed', 'Trust grantor', NULL, 'TR_KOWA1', 'DOC_KOWA_TRUST', 'ARTICLE I', 'Primary grantor.'),
  ('HH_KOWALSKI', 'kowalski_spouse', 'Agnieszka Kowalski', 'Surviving Spouse', NULL, NULL, 'spouse', 'Spouse / Co-beneficiary', '1960-09-03', 65, 'Confirmed', 'Marital provision', NULL, 'TR_KOWA1', 'DOC_KOWA_TRUST', 'ARTICLE II', 'Surviving-spouse interest.'),
  ('HH_KOWALSKI', 'kowalski_child1', 'Marek Kowalski', 'Beneficiary (Child)', 'Piotr Kowalski', 'kowalski_grantor', 'beneficiary', 'Child / Remainder', '1988-02-18', 37, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_KOWA1', 'DOC_KOWA_TRUST', 'ARTICLE III', 'Adult child beneficiary.'),
  ('HH_KOWALSKI', 'kowalski_child2', 'Zofia Kowalski', 'Beneficiary (Child)', 'Piotr Kowalski', 'kowalski_grantor', 'beneficiary', 'Child / Remainder', '1991-06-25', 34, 'Confirmed', 'Equal remainder per stirpes', 50, 'TR_KOWA1', 'DOC_KOWA_TRUST', 'ARTICLE III', 'Adult child beneficiary.');


INSERT INTO {{SCHEMA_FQN}}.gold_app_complex_assets (household_id, asset_class, value, pct) VALUES
  ('HH_HARRINGTON', 'Private Equity', 24600000, 30),
  ('HH_HARRINGTON', 'Real Estate', 20500000, 25),
  ('HH_HARRINGTON', 'Concentrated Equity', 36900000, 45),
  ('HH_OKONKWO', 'Private Equity', 102000000, 30),
  ('HH_OKONKWO', 'Real Estate', 85000000, 25),
  ('HH_OKONKWO', 'Concentrated Equity', 153000000, 45),
  ('HH_VANCE', 'Private Equity', 17400000, 30),
  ('HH_VANCE', 'Real Estate', 14500000, 25),
  ('HH_VANCE', 'Concentrated Equity', 26100000, 45),
  ('HH_ROSSI', 'Private Equity', 216000000, 30),
  ('HH_ROSSI', 'Real Estate', 180000000, 25),
  ('HH_ROSSI', 'Concentrated Equity', 324000000, 45),
  ('HH_BERGSTROM', 'Private Equity', 13200000, 30),
  ('HH_BERGSTROM', 'Real Estate', 11000000, 25),
  ('HH_BERGSTROM', 'Concentrated Equity', 19800000, 45),
  ('HH_PATEL', 'Private Equity', 79500000, 30),
  ('HH_PATEL', 'Real Estate', 66250000, 25),
  ('HH_PATEL', 'Concentrated Equity', 119250000, 45),
  ('HH_LINDQVIST', 'Private Equity', 22800000, 30),
  ('HH_LINDQVIST', 'Real Estate', 19000000, 25),
  ('HH_LINDQVIST', 'Concentrated Equity', 34200000, 45),
  ('HH_MERCADO', 'Private Equity', 123000000, 30),
  ('HH_MERCADO', 'Real Estate', 102500000, 25),
  ('HH_MERCADO', 'Concentrated Equity', 184500000, 45),
  ('HH_ASHFORD', 'Private Equity', 177000000, 30),
  ('HH_ASHFORD', 'Real Estate', 147500000, 25),
  ('HH_ASHFORD', 'Concentrated Equity', 265500000, 45),
  ('HH_TREMAINE', 'Private Equity', 18900000, 30),
  ('HH_TREMAINE', 'Real Estate', 15750000, 25),
  ('HH_TREMAINE', 'Concentrated Equity', 28350000, 45),
  ('HH_KOWALSKI', 'Private Equity', 96000000, 30),
  ('HH_KOWALSKI', 'Real Estate', 80000000, 25),
  ('HH_KOWALSKI', 'Concentrated Equity', 144000000, 45);


INSERT INTO {{SCHEMA_FQN}}.gold_app_recommendations (rec_id, household_id, title, body, rec_type, impact) VALUES
  ('REC_HARRINGTON_1', 'HH_HARRINGTON', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_HARRINGTON_2', 'HH_HARRINGTON', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium'),
  ('REC_OKONKWO_1', 'HH_OKONKWO', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_OKONKWO_2', 'HH_OKONKWO', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium'),
  ('REC_VANCE_1', 'HH_VANCE', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_VANCE_2', 'HH_VANCE', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium'),
  ('REC_ROSSI_1', 'HH_ROSSI', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_ROSSI_2', 'HH_ROSSI', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium'),
  ('REC_BERGSTROM_1', 'HH_BERGSTROM', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_BERGSTROM_2', 'HH_BERGSTROM', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium'),
  ('REC_PATEL_1', 'HH_PATEL', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_PATEL_2', 'HH_PATEL', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium'),
  ('REC_LINDQVIST_1', 'HH_LINDQVIST', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_LINDQVIST_2', 'HH_LINDQVIST', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium'),
  ('REC_MERCADO_1', 'HH_MERCADO', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_MERCADO_2', 'HH_MERCADO', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium'),
  ('REC_ASHFORD_1', 'HH_ASHFORD', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_ASHFORD_2', 'HH_ASHFORD', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium'),
  ('REC_TREMAINE_1', 'HH_TREMAINE', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_TREMAINE_2', 'HH_TREMAINE', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium'),
  ('REC_KOWALSKI_1', 'HH_KOWALSKI', 'Consolidate held-away assets', 'Propose a plan to bring competitor-held balances onto the Meridian Partners platform.', 'Wallet Share', 'High'),
  ('REC_KOWALSKI_2', 'HH_KOWALSKI', 'Schedule trust review', 'Review distribution and trustee provisions ahead of the next review date.', 'Trust & Estate', 'Medium');


INSERT INTO {{SCHEMA_FQN}}.gold_app_trust_documents (document_id, household_id, trust_id, doc_name, doc_type, status, uploaded_at, page_count, file_path) VALUES
  ('DOC_HARR_TRUST', 'HH_HARRINGTON', 'TR_HARR1', 'Sorensen Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_HARR_TRUST.pdf'),
  ('DOC_HARR_WILL', 'HH_HARRINGTON', 'TR_HARR1', 'Last Will & Testament — Erik Sorensen', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_HARR_WILL.pdf'),
  ('DOC_HARR_PRENUP', 'HH_HARRINGTON', 'TR_HARR1', 'Sorensen Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_HARR_PRENUP.pdf'),
  ('DOC_HARR_MEMO', 'HH_HARRINGTON', 'TR_HARR1', 'Sorensen Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_HARR_MEMO.pdf'),
  ('DOC_OKON_TRUST', 'HH_OKONKWO', 'TR_OKON1', 'Okonkwo Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_OKON_TRUST.pdf'),
  ('DOC_OKON_WILL', 'HH_OKONKWO', 'TR_OKON1', 'Last Will & Testament — Chinedu Okonkwo', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_OKON_WILL.pdf'),
  ('DOC_OKON_PRENUP', 'HH_OKONKWO', 'TR_OKON1', 'Okonkwo Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_OKON_PRENUP.pdf'),
  ('DOC_OKON_MEMO', 'HH_OKONKWO', 'TR_OKON1', 'Okonkwo Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_OKON_MEMO.pdf'),
  ('DOC_VANC_TRUST', 'HH_VANCE', 'TR_VANC1', 'Vance Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_VANC_TRUST.pdf'),
  ('DOC_VANC_WILL', 'HH_VANCE', 'TR_VANC1', 'Last Will & Testament — Gregory Vance', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_VANC_WILL.pdf'),
  ('DOC_VANC_PRENUP', 'HH_VANCE', 'TR_VANC1', 'Vance Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_VANC_PRENUP.pdf'),
  ('DOC_VANC_MEMO', 'HH_VANCE', 'TR_VANC1', 'Vance Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_VANC_MEMO.pdf'),
  ('DOC_ROSS_TRUST', 'HH_ROSSI', 'TR_ROSS1', 'Rossi Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_ROSS_TRUST.pdf'),
  ('DOC_ROSS_WILL', 'HH_ROSSI', 'TR_ROSS1', 'Last Will & Testament — Matteo Rossi', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_ROSS_WILL.pdf'),
  ('DOC_ROSS_PRENUP', 'HH_ROSSI', 'TR_ROSS1', 'Rossi Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_ROSS_PRENUP.pdf'),
  ('DOC_ROSS_MEMO', 'HH_ROSSI', 'TR_ROSS1', 'Rossi Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_ROSS_MEMO.pdf'),
  ('DOC_BERG_TRUST', 'HH_BERGSTROM', 'TR_BERG1', 'Bergstrom Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_BERG_TRUST.pdf'),
  ('DOC_BERG_WILL', 'HH_BERGSTROM', 'TR_BERG1', 'Last Will & Testament — Nils Bergstrom', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_BERG_WILL.pdf'),
  ('DOC_BERG_PRENUP', 'HH_BERGSTROM', 'TR_BERG1', 'Bergstrom Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_BERG_PRENUP.pdf'),
  ('DOC_BERG_MEMO', 'HH_BERGSTROM', 'TR_BERG1', 'Bergstrom Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_BERG_MEMO.pdf'),
  ('DOC_PATE_TRUST', 'HH_PATEL', 'TR_PATE1', 'Patel Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_PATE_TRUST.pdf'),
  ('DOC_PATE_WILL', 'HH_PATEL', 'TR_PATE1', 'Last Will & Testament — Raj Patel', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_PATE_WILL.pdf'),
  ('DOC_PATE_PRENUP', 'HH_PATEL', 'TR_PATE1', 'Patel Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_PATE_PRENUP.pdf'),
  ('DOC_PATE_MEMO', 'HH_PATEL', 'TR_PATE1', 'Patel Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_PATE_MEMO.pdf'),
  ('DOC_LIND_TRUST', 'HH_LINDQVIST', 'TR_LIND1', 'Lindqvist Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_LIND_TRUST.pdf'),
  ('DOC_LIND_WILL', 'HH_LINDQVIST', 'TR_LIND1', 'Last Will & Testament — Johan Lindqvist', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_LIND_WILL.pdf'),
  ('DOC_LIND_PRENUP', 'HH_LINDQVIST', 'TR_LIND1', 'Lindqvist Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_LIND_PRENUP.pdf'),
  ('DOC_LIND_MEMO', 'HH_LINDQVIST', 'TR_LIND1', 'Lindqvist Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_LIND_MEMO.pdf'),
  ('DOC_MERC_TRUST', 'HH_MERCADO', 'TR_MERC1', 'Mercado Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_MERC_TRUST.pdf'),
  ('DOC_MERC_WILL', 'HH_MERCADO', 'TR_MERC1', 'Last Will & Testament — Carlos Mercado', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_MERC_WILL.pdf'),
  ('DOC_MERC_PRENUP', 'HH_MERCADO', 'TR_MERC1', 'Mercado Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_MERC_PRENUP.pdf'),
  ('DOC_MERC_MEMO', 'HH_MERCADO', 'TR_MERC1', 'Mercado Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_MERC_MEMO.pdf'),
  ('DOC_ASHF_TRUST', 'HH_ASHFORD', 'TR_ASHF1', 'Ashford Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_ASHF_TRUST.pdf'),
  ('DOC_ASHF_WILL', 'HH_ASHFORD', 'TR_ASHF1', 'Last Will & Testament — Charles Ashford', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_ASHF_WILL.pdf'),
  ('DOC_ASHF_PRENUP', 'HH_ASHFORD', 'TR_ASHF1', 'Ashford Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_ASHF_PRENUP.pdf'),
  ('DOC_ASHF_MEMO', 'HH_ASHFORD', 'TR_ASHF1', 'Ashford Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_ASHF_MEMO.pdf'),
  ('DOC_TREM_TRUST', 'HH_TREMAINE', 'TR_TREM1', 'Tremaine Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_TREM_TRUST.pdf'),
  ('DOC_TREM_WILL', 'HH_TREMAINE', 'TR_TREM1', 'Last Will & Testament — Beauregard Tremaine', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_TREM_WILL.pdf'),
  ('DOC_TREM_PRENUP', 'HH_TREMAINE', 'TR_TREM1', 'Tremaine Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_TREM_PRENUP.pdf'),
  ('DOC_TREM_MEMO', 'HH_TREMAINE', 'TR_TREM1', 'Tremaine Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_TREM_MEMO.pdf'),
  ('DOC_KOWA_TRUST', 'HH_KOWALSKI', 'TR_KOWA1', 'Kowalski Family Trust Agreement', 'Trust Agreement', 'Data Extracted', 'Jan 15, 2020', 42, 'source_docs/trust_estate/DOC_KOWA_TRUST.pdf'),
  ('DOC_KOWA_WILL', 'HH_KOWALSKI', 'TR_KOWA1', 'Last Will & Testament — Piotr Kowalski', 'Will', 'Data Extracted', 'Jan 15, 2020', 14, 'source_docs/trust_estate/DOC_KOWA_WILL.pdf'),
  ('DOC_KOWA_PRENUP', 'HH_KOWALSKI', 'TR_KOWA1', 'Kowalski Prenuptial Agreement', 'Prenuptial Agreement', 'Data Extracted', 'Jan 15, 2020', 12, 'source_docs/trust_estate/DOC_KOWA_PRENUP.pdf'),
  ('DOC_KOWA_MEMO', 'HH_KOWALSKI', 'TR_KOWA1', 'Kowalski Planning Memo', 'Memo', 'Data Extracted', 'Jan 15, 2020', 3, 'source_docs/trust_estate/DOC_KOWA_MEMO.pdf');


INSERT INTO {{SCHEMA_FQN}}.gold_app_household_liquidity (household_id, available, sufficiency_note, line_label, line_value, sort_order) VALUES
  ('HH_HARRINGTON', 9840000, 'Sufficient for near-term needs', 'Cash & equivalents', 6560000, 0),
  ('HH_HARRINGTON', 9840000, 'Sufficient for near-term needs', 'Money-market funds', 3280000, 1),
  ('HH_OKONKWO', 40800000, 'Sufficient for near-term needs', 'Cash & equivalents', 27200000, 0),
  ('HH_OKONKWO', 40800000, 'Sufficient for near-term needs', 'Money-market funds', 13600000, 1),
  ('HH_VANCE', 6960000, 'Sufficient for near-term needs', 'Cash & equivalents', 4640000, 0),
  ('HH_VANCE', 6960000, 'Sufficient for near-term needs', 'Money-market funds', 2320000, 1),
  ('HH_ROSSI', 86400000, 'Sufficient for near-term needs', 'Cash & equivalents', 57600000, 0),
  ('HH_ROSSI', 86400000, 'Sufficient for near-term needs', 'Money-market funds', 28800000, 1),
  ('HH_BERGSTROM', 5280000, 'Sufficient for near-term needs', 'Cash & equivalents', 3520000, 0),
  ('HH_BERGSTROM', 5280000, 'Sufficient for near-term needs', 'Money-market funds', 1760000, 1),
  ('HH_PATEL', 31800000, 'Sufficient for near-term needs', 'Cash & equivalents', 21200000, 0),
  ('HH_PATEL', 31800000, 'Sufficient for near-term needs', 'Money-market funds', 10600000, 1),
  ('HH_LINDQVIST', 9120000, 'Sufficient for near-term needs', 'Cash & equivalents', 6080000, 0),
  ('HH_LINDQVIST', 9120000, 'Sufficient for near-term needs', 'Money-market funds', 3040000, 1),
  ('HH_MERCADO', 49200000, 'Sufficient for near-term needs', 'Cash & equivalents', 32800000, 0),
  ('HH_MERCADO', 49200000, 'Sufficient for near-term needs', 'Money-market funds', 16400000, 1),
  ('HH_ASHFORD', 70800000, 'Sufficient for near-term needs', 'Cash & equivalents', 47200000, 0),
  ('HH_ASHFORD', 70800000, 'Sufficient for near-term needs', 'Money-market funds', 23600000, 1),
  ('HH_TREMAINE', 7560000, 'Sufficient for near-term needs', 'Cash & equivalents', 5040000, 0),
  ('HH_TREMAINE', 7560000, 'Sufficient for near-term needs', 'Money-market funds', 2520000, 1),
  ('HH_KOWALSKI', 38400000, 'Sufficient for near-term needs', 'Cash & equivalents', 25600000, 0),
  ('HH_KOWALSKI', 38400000, 'Sufficient for near-term needs', 'Money-market funds', 12800000, 1);


INSERT INTO {{SCHEMA_FQN}}.gold_app_asset_context (household_id, net_value, as_of, alloc_label, alloc_pct, sort_order) VALUES
  ('HH_HARRINGTON', 41000000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_HARRINGTON', 41000000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_HARRINGTON', 41000000, 'May 01, 2026', 'Alternatives', 25.0, 2),
  ('HH_OKONKWO', 170000000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_OKONKWO', 170000000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_OKONKWO', 170000000, 'May 01, 2026', 'Alternatives', 25.0, 2),
  ('HH_VANCE', 29000000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_VANCE', 29000000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_VANCE', 29000000, 'May 01, 2026', 'Alternatives', 25.0, 2),
  ('HH_ROSSI', 360000000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_ROSSI', 360000000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_ROSSI', 360000000, 'May 01, 2026', 'Alternatives', 25.0, 2),
  ('HH_BERGSTROM', 22000000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_BERGSTROM', 22000000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_BERGSTROM', 22000000, 'May 01, 2026', 'Alternatives', 25.0, 2),
  ('HH_PATEL', 132500000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_PATEL', 132500000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_PATEL', 132500000, 'May 01, 2026', 'Alternatives', 25.0, 2),
  ('HH_LINDQVIST', 38000000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_LINDQVIST', 38000000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_LINDQVIST', 38000000, 'May 01, 2026', 'Alternatives', 25.0, 2),
  ('HH_MERCADO', 205000000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_MERCADO', 205000000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_MERCADO', 205000000, 'May 01, 2026', 'Alternatives', 25.0, 2),
  ('HH_ASHFORD', 295000000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_ASHFORD', 295000000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_ASHFORD', 295000000, 'May 01, 2026', 'Alternatives', 25.0, 2),
  ('HH_TREMAINE', 31500000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_TREMAINE', 31500000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_TREMAINE', 31500000, 'May 01, 2026', 'Alternatives', 25.0, 2),
  ('HH_KOWALSKI', 160000000, 'May 01, 2026', 'Equities', 45.0, 0),
  ('HH_KOWALSKI', 160000000, 'May 01, 2026', 'Fixed Income', 30.0, 1),
  ('HH_KOWALSKI', 160000000, 'May 01, 2026', 'Alternatives', 25.0, 2);


INSERT INTO {{SCHEMA_FQN}}.gold_app_linked_insights (household_id, insight, source, updated, has_evidence, sort_order) VALUES
  ('HH_HARRINGTON', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_HARRINGTON', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1),
  ('HH_OKONKWO', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_OKONKWO', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1),
  ('HH_VANCE', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_VANCE', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1),
  ('HH_ROSSI', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_ROSSI', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1),
  ('HH_BERGSTROM', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_BERGSTROM', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1),
  ('HH_PATEL', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_PATEL', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1),
  ('HH_LINDQVIST', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_LINDQVIST', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1),
  ('HH_MERCADO', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_MERCADO', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1),
  ('HH_ASHFORD', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_ASHFORD', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1),
  ('HH_TREMAINE', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_TREMAINE', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1),
  ('HH_KOWALSKI', 'Held-away consolidation opportunity identified', 'Relationship Opportunity Agent', '1d ago', true, 0),
  ('HH_KOWALSKI', 'Trust review recommended this cycle', 'Trust Compliance Monitor', '2d ago', true, 1);


INSERT INTO {{SCHEMA_FQN}}.gold_app_agent_cascades (cascade_id, household_id, trigger_text, triggered_at, output_type) VALUES
  ('CAS_HARRINGTON', 'HH_HARRINGTON', 'Wallet-share and trust-review signals detected for the Sorensen family.', '2h ago', 'recommendation'),
  ('CAS_OKONKWO', 'HH_OKONKWO', 'Wallet-share and trust-review signals detected for the Okonkwo family.', '2h ago', 'recommendation'),
  ('CAS_VANCE', 'HH_VANCE', 'Wallet-share and trust-review signals detected for the Vance family.', '2h ago', 'recommendation'),
  ('CAS_ROSSI', 'HH_ROSSI', 'Wallet-share and trust-review signals detected for the Rossi family.', '2h ago', 'recommendation'),
  ('CAS_BERGSTROM', 'HH_BERGSTROM', 'Wallet-share and trust-review signals detected for the Bergstrom family.', '2h ago', 'recommendation'),
  ('CAS_PATEL', 'HH_PATEL', 'Wallet-share and trust-review signals detected for the Patel family.', '2h ago', 'recommendation'),
  ('CAS_LINDQVIST', 'HH_LINDQVIST', 'Wallet-share and trust-review signals detected for the Lindqvist family.', '2h ago', 'recommendation'),
  ('CAS_MERCADO', 'HH_MERCADO', 'Wallet-share and trust-review signals detected for the Mercado family.', '2h ago', 'recommendation'),
  ('CAS_ASHFORD', 'HH_ASHFORD', 'Wallet-share and trust-review signals detected for the Ashford family.', '2h ago', 'recommendation'),
  ('CAS_TREMAINE', 'HH_TREMAINE', 'Wallet-share and trust-review signals detected for the Tremaine family.', '2h ago', 'recommendation'),
  ('CAS_KOWALSKI', 'HH_KOWALSKI', 'Wallet-share and trust-review signals detected for the Kowalski family.', '2h ago', 'recommendation');


INSERT INTO {{SCHEMA_FQN}}.gold_app_cascade_steps (cascade_id, step_order, agent_name, summary, detail, status, evidence_ref) VALUES
  ('CAS_HARRINGTON', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_HARRINGTON', 2, 'Attrition Risk Agent', 'Attrition outlook: Low.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_HARRINGTON', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Sorensen Family Trust Agreement'),
  ('CAS_HARRINGTON', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_HARRINGTON', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up'),
  ('CAS_OKONKWO', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_OKONKWO', 2, 'Attrition Risk Agent', 'Attrition outlook: Moderate.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_OKONKWO', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Okonkwo Family Trust Agreement'),
  ('CAS_OKONKWO', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_OKONKWO', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up'),
  ('CAS_VANCE', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_VANCE', 2, 'Attrition Risk Agent', 'Attrition outlook: Low.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_VANCE', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Vance Family Trust Agreement'),
  ('CAS_VANCE', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_VANCE', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up'),
  ('CAS_ROSSI', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_ROSSI', 2, 'Attrition Risk Agent', 'Attrition outlook: Moderate.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_ROSSI', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Rossi Family Trust Agreement'),
  ('CAS_ROSSI', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_ROSSI', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up'),
  ('CAS_BERGSTROM', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_BERGSTROM', 2, 'Attrition Risk Agent', 'Attrition outlook: Low.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_BERGSTROM', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Bergstrom Family Trust Agreement'),
  ('CAS_BERGSTROM', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_BERGSTROM', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up'),
  ('CAS_PATEL', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_PATEL', 2, 'Attrition Risk Agent', 'Attrition outlook: Elevated.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_PATEL', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Patel Family Trust Agreement'),
  ('CAS_PATEL', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_PATEL', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up'),
  ('CAS_LINDQVIST', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_LINDQVIST', 2, 'Attrition Risk Agent', 'Attrition outlook: Low.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_LINDQVIST', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Lindqvist Family Trust Agreement'),
  ('CAS_LINDQVIST', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_LINDQVIST', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up'),
  ('CAS_MERCADO', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_MERCADO', 2, 'Attrition Risk Agent', 'Attrition outlook: Moderate.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_MERCADO', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Mercado Family Trust Agreement'),
  ('CAS_MERCADO', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_MERCADO', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up'),
  ('CAS_ASHFORD', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_ASHFORD', 2, 'Attrition Risk Agent', 'Attrition outlook: Low.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_ASHFORD', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Ashford Family Trust Agreement'),
  ('CAS_ASHFORD', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_ASHFORD', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up'),
  ('CAS_TREMAINE', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_TREMAINE', 2, 'Attrition Risk Agent', 'Attrition outlook: Moderate.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_TREMAINE', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Tremaine Family Trust Agreement'),
  ('CAS_TREMAINE', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_TREMAINE', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up'),
  ('CAS_KOWALSKI', 1, 'Relationship Opportunity Agent', 'Identified held-away consolidation whitespace.', 'Aggregated external-account signals and asset categories.', 'Completed', 'Market Data, Account Analysis'),
  ('CAS_KOWALSKI', 2, 'Attrition Risk Agent', 'Attrition outlook: Low.', 'Reviewed engagement cadence, external transfers and portfolio performance.', 'Completed', 'CRM Activity, External Signals'),
  ('CAS_KOWALSKI', 3, 'Trust Clause Intelligence Agent', 'Extracted distribution and trustee-powers clauses.', 'Parsed the family trust agreement for distribution and spendthrift provisions.', 'Completed', 'Kowalski Family Trust Agreement'),
  ('CAS_KOWALSKI', 4, 'Recommendation Agent', 'Assembled a governed next-best-action package.', 'Combined wallet-share, attrition and clause findings into a client draft.', 'Completed', 'Cross-source'),
  ('CAS_KOWALSKI', 5, 'Leadership Insights Agent', 'Rolled outcome into advisor productivity metrics.', 'Contributed to opportunity-created and trust-conversion KPIs.', 'Completed', 'Leadership Roll-up');


INSERT INTO {{SCHEMA_FQN}}.gold_app_cascade_output (cascade_id, plain_summary, talking_points, risk_metrics, trust_officer_note, draft_text) VALUES
  ('CAS_HARRINGTON', 'The Sorensen family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $24M · Conversion 60% · Attrition Low', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Sorensen family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nAlex Smith'),
  ('CAS_OKONKWO', 'The Okonkwo family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $126M · Conversion 60% · Attrition Moderate', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Okonkwo family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nAlex Smith'),
  ('CAS_VANCE', 'The Vance family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $17M · Conversion 60% · Attrition Low', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Vance family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nAlex Smith'),
  ('CAS_ROSSI', 'The Rossi family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $288M · Conversion 60% · Attrition Moderate', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Rossi family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nAlex Smith'),
  ('CAS_BERGSTROM', 'The Bergstrom family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $13M · Conversion 60% · Attrition Low', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Bergstrom family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nAlex Smith'),
  ('CAS_PATEL', 'The Patel family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $93M · Conversion 60% · Attrition Elevated', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Patel family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nAlex Smith'),
  ('CAS_LINDQVIST', 'The Lindqvist family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $22M · Conversion 60% · Attrition Low', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Lindqvist family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nSarah Johnson'),
  ('CAS_MERCADO', 'The Mercado family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $150M · Conversion 60% · Attrition Moderate', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Mercado family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nSarah Johnson'),
  ('CAS_ASHFORD', 'The Ashford family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $216M · Conversion 60% · Attrition Low', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Ashford family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nSarah Johnson'),
  ('CAS_TREMAINE', 'The Tremaine family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $18M · Conversion 60% · Attrition Moderate', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Tremaine family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nSarah Johnson'),
  ('CAS_KOWALSKI', 'The Kowalski family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan.', ARRAY('Highlight integrated trust and estate solutions for multi-generational planning.', 'Address held-away balances and tax-efficient consolidation.', 'Explore next-generation engagement and philanthropic structures.'), 'Priority 72/100 · Est. opportunity $114M · Conversion 60% · Attrition Low', 'Confirm trustee interpretation of distribution provisions with counsel before proposing documentation.', 'Dear Kowalski family,\n\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family''s long-term plan.\n\nWarm regards,\nSarah Johnson');


INSERT INTO {{SCHEMA_FQN}}.gold_app_opportunities (opportunity_id, household_id, title, est_value, annual_revenue, conversion_prob, priority_score, managed_value, held_away_value, total_potential, responsiveness, engagement_score) VALUES
  ('OPP_HARRINGTON', 'HH_HARRINGTON', 'Expand trust & estate and consolidate held-away assets for the Sorensen family', 24600000, 270600, 60, 72, 82000000, 41000000, 123000000, 'High', 70),
  ('OPP_OKONKWO', 'HH_OKONKWO', 'Expand trust & estate and consolidate held-away assets for the Okonkwo family', 126000000, 1386000, 60, 72, 340000000, 210000000, 550000000, 'High', 70),
  ('OPP_VANCE', 'HH_VANCE', 'Expand trust & estate and consolidate held-away assets for the Vance family', 17400000, 191400, 60, 72, 58000000, 29000000, 87000000, 'High', 70),
  ('OPP_ROSSI', 'HH_ROSSI', 'Expand trust & estate and consolidate held-away assets for the Rossi family', 288000000, 3168000, 60, 72, 720000000, 480000000, 1200000000, 'High', 70),
  ('OPP_BERGSTROM', 'HH_BERGSTROM', 'Expand trust & estate and consolidate held-away assets for the Bergstrom family', 13200000, 145200, 60, 72, 44000000, 22000000, 66000000, 'High', 70),
  ('OPP_PATEL', 'HH_PATEL', 'Expand trust & estate and consolidate held-away assets for the Patel family', 93000000, 1022999, 60, 72, 265000000, 155000000, 420000000, 'High', 70),
  ('OPP_LINDQVIST', 'HH_LINDQVIST', 'Expand trust & estate and consolidate held-away assets for the Lindqvist family', 22800000, 250799, 60, 72, 76000000, 38000000, 114000000, 'High', 70),
  ('OPP_MERCADO', 'HH_MERCADO', 'Expand trust & estate and consolidate held-away assets for the Mercado family', 150000000, 1650000, 60, 72, 410000000, 250000000, 660000000, 'High', 70),
  ('OPP_ASHFORD', 'HH_ASHFORD', 'Expand trust & estate and consolidate held-away assets for the Ashford family', 216000000, 2376000, 60, 72, 590000000, 360000000, 950000000, 'High', 70),
  ('OPP_TREMAINE', 'HH_TREMAINE', 'Expand trust & estate and consolidate held-away assets for the Tremaine family', 18600000, 204600, 60, 72, 63000000, 31000000, 94000000, 'High', 70),
  ('OPP_KOWALSKI', 'HH_KOWALSKI', 'Expand trust & estate and consolidate held-away assets for the Kowalski family', 114000000, 1254000, 60, 72, 320000000, 190000000, 510000000, 'High', 70);


INSERT INTO {{SCHEMA_FQN}}.gold_app_proactive_agents (household_id, name, status, scope, last_run, output_type) VALUES
  ('HH_HARRINGTON', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_HARRINGTON', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_HARRINGTON', 'Trust Clause Intelligence Agent', 'Completed', 'Sorensen Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_HARRINGTON', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_HARRINGTON', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation'),
  ('HH_OKONKWO', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_OKONKWO', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_OKONKWO', 'Trust Clause Intelligence Agent', 'Completed', 'Okonkwo Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_OKONKWO', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_OKONKWO', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation'),
  ('HH_VANCE', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_VANCE', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_VANCE', 'Trust Clause Intelligence Agent', 'Completed', 'Vance Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_VANCE', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_VANCE', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation'),
  ('HH_ROSSI', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_ROSSI', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_ROSSI', 'Trust Clause Intelligence Agent', 'Completed', 'Rossi Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_ROSSI', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_ROSSI', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation'),
  ('HH_BERGSTROM', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_BERGSTROM', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_BERGSTROM', 'Trust Clause Intelligence Agent', 'Completed', 'Bergstrom Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_BERGSTROM', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_BERGSTROM', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation'),
  ('HH_PATEL', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_PATEL', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_PATEL', 'Trust Clause Intelligence Agent', 'Completed', 'Patel Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_PATEL', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_PATEL', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation'),
  ('HH_LINDQVIST', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_LINDQVIST', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_LINDQVIST', 'Trust Clause Intelligence Agent', 'Completed', 'Lindqvist Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_LINDQVIST', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_LINDQVIST', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation'),
  ('HH_MERCADO', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_MERCADO', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_MERCADO', 'Trust Clause Intelligence Agent', 'Completed', 'Mercado Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_MERCADO', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_MERCADO', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation'),
  ('HH_ASHFORD', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_ASHFORD', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_ASHFORD', 'Trust Clause Intelligence Agent', 'Completed', 'Ashford Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_ASHFORD', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_ASHFORD', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation'),
  ('HH_TREMAINE', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_TREMAINE', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_TREMAINE', 'Trust Clause Intelligence Agent', 'Completed', 'Tremaine Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_TREMAINE', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_TREMAINE', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation'),
  ('HH_KOWALSKI', 'Relationship Opportunity Agent', 'Completed', 'Market Data, Account Analysis', '2h ago', 'recommendation'),
  ('HH_KOWALSKI', 'Attrition Risk Agent', 'Completed', 'CRM Activity, External Signals', '2h ago', 'recommendation'),
  ('HH_KOWALSKI', 'Trust Clause Intelligence Agent', 'Completed', 'Kowalski Family Trust Agreement', '2h ago', 'recommendation'),
  ('HH_KOWALSKI', 'Recommendation Agent', 'Completed', 'Cross-source', '2h ago', 'recommendation'),
  ('HH_KOWALSKI', 'Leadership Insights Agent', 'Completed', 'Leadership Roll-up', '2h ago', 'recommendation');


-- === END generated: 11 new families (round 4) ===
