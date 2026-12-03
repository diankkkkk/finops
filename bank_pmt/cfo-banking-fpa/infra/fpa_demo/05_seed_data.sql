-- Seed bronze + gold with credit-card centric demo aligned to PRD wireframe narrative.
--
-- DATE/TIMESTAMP COLUMNS ARE RELATIVE TO current_date()/current_timestamp() so the
-- demo always feels current whenever the seed runs. The original snapshot was
-- anchored at "end-of-Nov 2026 fiscal close"; the day-gaps below preserve that
-- relative cadence (e.g., GL pull = today, weekly channel data = ~13 days ago,
-- assumptions logged ~29 days ago / locked ~25 days ago).
--
-- Period_label strings (e.g., "Nov 2026", "May MTD") are intentionally left
-- as-is — they describe the demo scenario's fiscal period, not real-time fields.

TRUNCATE TABLE fpa_demo_v2.bronze.processor_card_spend_daily;
INSERT INTO fpa_demo_v2.bronze.processor_card_spend_daily VALUES
  (current_date() - INTERVAL 6 DAY,  'Credit Card', 396000000.00, 3.2100, 'TSYS'),
  (current_date() - INTERVAL 7 DAY,  'Credit Card', 401500000.00, 3.1950, 'TSYS'),
  (current_date() - INTERVAL 8 DAY,  'Credit Card', 398200000.00, 3.2050, 'TSYS');

TRUNCATE TABLE fpa_demo_v2.bronze.gl_pnl_extract_daily;
INSERT INTO fpa_demo_v2.bronze.gl_pnl_extract_daily VALUES
  (current_date(), 'Credit Card', 'Interest Income',     905000000.00,  900000000.00, 'SAP'),
  (current_date(), 'Credit Card', 'Non-Interest Income', 420000000.00,  428500000.00, 'SAP'),
  (current_date(), 'Credit Card', 'Rewards Expense',    -181000000.00, -175000000.00, 'SAP'),
  (current_date(), 'Credit Card', 'Net Interchange',     312000000.00,  318000000.00, 'SAP'),
  (current_date(), 'Credit Card', 'Credit Losses',      -138000000.00, -135000000.00, 'SAP'),
  (current_date(), 'Credit Card', 'Provision Expense',   -79000000.00,  -82000000.00, 'SAP'),
  (current_date(), 'Credit Card', 'Net Income',          111000000.00,  117000000.00, 'SAP');

TRUNCATE TABLE fpa_demo_v2.bronze.channel_acquisition_weekly;
INSERT INTO fpa_demo_v2.bronze.channel_acquisition_weekly VALUES
  (current_date() - INTERVAL 13 DAY, 'Digital (Search/Social)', 125000, 41000, 38200, 182000000.00, 118.00, 105.00, 'Adobe'),
  (current_date() - INTERVAL 13 DAY, 'Direct Mail',              89000, 28000, 26500, 121000000.00, 142.00, 155.00, 'Adobe'),
  (current_date() - INTERVAL 13 DAY, 'Branch',                   12000,  3100,  2900,   8800000.00, 312.00, 155.00, 'Salesforce'),
  (current_date() - INTERVAL 13 DAY, 'Paid Media',               62000, 18000, 17200,  77000000.00, 135.00, 128.00, 'Adobe'),
  (current_date() - INTERVAL 13 DAY, 'Affiliate',                34000,  9100,  8600,  41000000.00,  92.00,  88.00, 'Adobe');

TRUNCATE TABLE fpa_demo_v2.bronze.macro_rate_daily;
INSERT INTO fpa_demo_v2.bronze.macro_rate_daily VALUES
  (current_date(), 'Fed Funds Upper',   5.5000, 'FRED'),
  (current_date(), 'Unemployment Rate', 4.1000, 'BLS');

-- Gold: assumptions (Macro / Treasury / Portfolio / Loss + Marketing roll-up)
-- submitted_at: ~29 days ago (start of period); locked_at: ~25 days ago (mid-period).
TRUNCATE TABLE fpa_demo_v2.gold.assumption_register;
INSERT INTO fpa_demo_v2.gold.assumption_register VALUES
  ('m1',  'Credit Card', 'Unemployment rate',                       'Macro',     'FY2026',    4.1,  '%',           'BLS baseline; slight uptick in long-duration unemployment.', 'Jordan Lee — Economist',     'FP&A',      current_timestamp() - INTERVAL 29 DAY, true,  current_timestamp() - INTERVAL 25 DAY, 'Jordan Lee — Head of Economic Research'),
  ('m2',  'Credit Card', 'GDP growth',                              'Macro',     'FY2026',    2.1,  '% YoY',       'Soft landing narrative.',                                    'Jordan Lee — Economist',     'FP&A',      current_timestamp() - INTERVAL 29 DAY, true,  current_timestamp() - INTERVAL 25 DAY, 'Jordan Lee — Head of Economic Research'),
  ('m3',  'Credit Card', 'CPI (inflation)',                         'Macro',     'FY2026',    2.6,  '% YoY',       'Core goods deflation vs shelter stickiness.',                'Jordan Lee — Economist',     'FP&A',      current_timestamp() - INTERVAL 29 DAY, true,  current_timestamp() - INTERVAL 25 DAY, 'Jordan Lee — Head of Economic Research'),
  ('t1',  'Credit Card', 'Benchmark interest rate (Fed path)',      'Treasury',  'FY2026',    5.25, '%',           'Terminal rate held; cuts priced H2.',                        'Marcus Chen — Treasury',     'Treasury',  current_timestamp() - INTERVAL 28 DAY, true,  current_timestamp() - INTERVAL 24 DAY, 'Marcus Chen — Head of Treasury'),
  ('t2',  'Credit Card', 'Cost of funds (COF)',                     'Treasury',  'May 2026',  4.92, '%',           'Wholesale + retail blend; beta elevated.',                   'Marcus Chen — Treasury',     'Treasury',  current_timestamp() - INTERVAL 28 DAY, false, NULL,                                    NULL),
  ('t3',  'Credit Card', 'FTP (transfer pricing) — card receivables','Treasury', 'May 2026',  4.85, '%',           'Marginal funding curve from ALCO pack.',                     'Marcus Chen — Treasury',     'Treasury',  current_timestamp() - INTERVAL 28 DAY, true,  current_timestamp() - INTERVAL 24 DAY, 'Sam Okonkwo — CFO, Consumer Banking'),
  ('p1',  'Credit Card', 'Utilization rate (% of line used)',       'Portfolio', 'May 2026',  31.5, '%',           'Revolver engagement soft vs summer peak.',                   'Priya Shah — Product Finance', 'Product', current_timestamp() - INTERVAL 27 DAY, false, NULL,                                    NULL),
  ('p2',  'Credit Card', 'Interchange rate (effective)',            'Portfolio', 'May 2026',  3.21, '% of spend',  'Premium travel mix supporting yield.',                       'Priya Shah — Product Finance', 'Product', current_timestamp() - INTERVAL 27 DAY, true,  current_timestamp() - INTERVAL 24 DAY, 'Sam Okonkwo — CFO, Consumer Banking'),
  ('p3',  'Credit Card', 'Rewards expense (contra revenue)',        'Portfolio', 'May 2026',  185000000, 'USD',    'Points accrual + partner true-up.',                          'Priya Shah — Product Finance', 'Product', current_timestamp() - INTERVAL 27 DAY, false, NULL,                                    NULL),
  ('mk1', 'Credit Card', 'Total new accounts (all channels)',       'Marketing', 'May MTD',   124600, 'accounts',  'Roll-up from channel funnel.',                               'Priya Nair — Performance Marketing', 'Marketing', current_timestamp() - INTERVAL 27 DAY, false, NULL,                                    NULL),
  ('l1',  'Credit Card', 'Probability of default (PD)',             'Loss',      'FY2026',    2.85, '%',           'Vintage curves flat; youth fraud watched.',                  'Elena Ruiz — Risk',          'Risk',      current_timestamp() - INTERVAL 26 DAY, false, NULL,                                    NULL),
  ('l2',  'Credit Card', 'Loss given default (LGD)',                'Loss',      'FY2026',    88.0, '%',           'Collateral + recovery unchanged.',                           'Elena Ruiz — Risk',          'Risk',      current_timestamp() - INTERVAL 26 DAY, false, NULL,                                    NULL),
  ('a5',  'Retail Banking', 'Retail deposit beta',                  'Treasury',  '2026 H2',   0.42, 'beta',        'Sticky core; passthrough lags Fed.',                         'Marcus Chen — Treasury',     'Treasury',  current_timestamp() - INTERVAL 28 DAY, false, NULL,                                    NULL);

TRUNCATE TABLE fpa_demo_v2.gold.performance_vs_forecast;
INSERT INTO fpa_demo_v2.gold.performance_vs_forecast VALUES
  ('Credit Card',    'Spend volume vs forecast',           'WTD (holiday)', 412000000,    396000000,    'USD',         'Soft vs plan: discretionary categories down 4.1% WoW.',          'soft',     'Lower revolver builds → NIM drag on card book; rewards accrual undershooting.',     'Reconcile promo calendar vs cohort spend; stress-test revolver build.',   'Why soft: youth discretionary pulled forward in October promos — not a structural interchange break.'),
  ('Credit Card',    'Interchange yield',                  'May MTD',       3.18,         3.21,         '% of spend',  'Premium mix holding.',                                           'on_track', NULL,                                                                                 'No action — monitor travel SKU mix into Black Friday.',                   'Why stable: premium travel share offset softer mass-market ticket.'),
  ('Retail Banking', 'Core deposit balances vs forecast',  'May MTD',       87200000000,  87400000000,  'USD',         'Commercial DD sweep inflows ahead of plan.',                     'on_track', 'Liquidity headroom vs wholesale deployment opportunity.',                            'Size wholesale deployment vs FTP drag with Treasury.',                    'Why ahead: commercial sweeps lagged model by ~10 days — likely transient quarter-end behavior.'),
  ('Retail Banking', 'Cost of deposits (blended)',         'May MTD',       2.05,         2.18,         '%',           'Beta higher than locked assumption.',                            'critical', 'Retail NIM compression ~6 bps vs plan; FY26 bridge needs refresh.',                  'Escalate to ALCO: trim promotional CD tier or reprice money-market sweep.','Why elevated: competitor CD promo reset reference rate for rate-sensitive retail.');

TRUNCATE TABLE fpa_demo_v2.gold.forecast_output_kpis;
INSERT INTO fpa_demo_v2.gold.forecast_output_kpis VALUES
  ('Active accounts',           1,  38200000.00,    37800000.00,     1.06, current_date(), 38050000.00,    'Ahead of plan: digital book-to-active conversion held vs model.'),
  ('Balances / receivables ($)',2,  92100000000.00, 91500000000.00,  0.66, current_date(), 91700000000.00, 'Receivables build lagging spend — revolver engagement softer post-promo.'),
  ('Purchase volume ($)',       3,  4120000000.00,  4280000000.00,  -3.74, current_date(), 4180000000.00,  'Volume miss driven by discretionary categories.'),
  ('Interest income ($)',       4,  905000000.00,   900000000.00,    0.56, current_date(), 903000000.00,   'Yield on receivables ahead; volume partially offsets FTP drift.'),
  ('Interchange income ($)',    5,  312000000.00,   318000000.00,   -1.89, current_date(), 315000000.00,   'Annual cumulative interchange (different period from MTD P&L line).'),
  ('Rewards expense ($)',       6, -181000000.00,  -175000000.00,   -3.43, current_date(), -179000000.00,  'Accrual pace above plan — holiday partner true-up timing.'),
  ('Other fee income ($)',      7,  107000000.00,   105000000.00,    1.90, current_date(), 106000000.00,   'FX and late fees tracking elevated travel activity.'),
  ('Interest expense / COF ($)',8, -406000000.00,  -400000000.00,   -1.50, current_date(), -404000000.00,  'Beta shock from competitor CD promos.'),
  ('Losses / NCO ($)',          9, -138000000.00,  -135000000.00,   -2.22, current_date(), -136000000.00,  'Vintage migration slightly worse in thin-file cohorts.'),
  ('Net income ($)',            10, 111000000.00,   117000000.00,   -5.13, current_date(), 112500000.00,   'Net Income = Net Revenue $623M + OpEx -$270M + Risk -$242M = $111M MTD.');

TRUNCATE TABLE fpa_demo_v2.gold.pnl_actuals_vs_plan;
INSERT INTO fpa_demo_v2.gold.pnl_actuals_vs_plan VALUES
  ('Credit Card', 'Interest income',           'May MTD',  905000000,  900000000,   0.56, 10,  903000000,  'Revolver mix skewed to lower APR after October promos — yield lift is rate-path driven.'),
  ('Credit Card', 'Interchange fees',          'May MTD',  198000000,  195000000,   1.54, 20,  196000000,  'Merchant mix tilting to travel MCCs; bps per dollar stable vs plan.'),
  ('Credit Card', 'Fee income',                'May MTD',  107000000,  105000000,   1.90, 30,  106000000,  'Late and FX fees tracking stronger international ticket.'),
  ('Credit Card', 'Rewards & loyalty (contra)','May MTD', -181000000, -175000000,  -3.43, 35, -179000000,  'Points accrual above plan — partner true-up in holiday window.'),
  ('Credit Card', 'Interest expense (COF)',    'May MTD', -406000000, -400000000,  -1.50, 40, -404000000,  'FTP repriced faster than deposit beta model — market beta shock.'),
  ('Credit Card', 'Marketing & acquisition',   'May MTD', -178000000, -175000000,  -1.71, 50, -177000000,  'Digital CPA drift from premium SKU bids — SEM cohort issue.'),
  ('Credit Card', 'Operations / servicing',    'May MTD',  -92000000,  -92000000,   0.00, 55,  -92000000,  'Contact-center costs in line; fraud-driven volume offset by automation.'),
  ('Credit Card', 'Fraud expense',             'May MTD',  -25000000,  -24000000,  -4.17, 58,  -24500000,  'First-party scams in two metros — containment playbook deployed.'),
  ('Credit Card', 'Net charge-offs (NCO)',     'May MTD', -138000000, -135000000,  -2.22, 60, -136000000,  'Vintage kink in thin-file — roll rates not systemic across book.'),
  ('Credit Card', 'Loan loss provision',       'May MTD',  -79000000,  -82000000,   3.66, 65,  -80000000,  'CECL overlay easing — late-vintage roll rates within tolerance after Q3 macro overlay refresh.'),
  ('Credit Card', 'Net income',                'May MTD',  111000000,  117000000,  -5.13, 70,  112500000,  'Net Income = Net Revenue + OpEx + Risk — Provision release offsets rewards/COF pressure; miss vs plan narrows to single-digits.');

-- Fix #7 — Three columns are intentionally ADDITIVE:
--   variance_comment   (col 1, "Variance"):    DESCRIPTIVE only — $ + % + period. No causal claims.
--   recommended_action (col 2, "Action"):      PRESCRIPTIVE imperative — names a stakeholder + due date.
--   ai_recommendation  (col 3, "AI insight"):  DIAGNOSTIC root-cause — structural vs behavioral / one-off vs persistent.
-- Column 3 is replaceable at runtime by /fpa/ai/bridge-insight (FMAPI / supervisor agent).
TRUNCATE TABLE fpa_demo_v2.gold.key_assumption_bridge;
INSERT INTO fpa_demo_v2.gold.key_assumption_bridge VALUES
  ('Credit Card', 'Portfolio', 'Spend per active (holiday cohort)',  2847.0, 2710.0, 'USD', -4.81, -18500000, 'Nov–Dec 2026',
    'Holiday-cohort spend per active $2,847 vs plan $2,710 — −4.81% miss, $18.5M downside to interchange + revolver build.',
    'Marketing to reconcile promo calendar vs cohort actuals by EOW; FP&A rerun rewards accrual + interchange forecast for Dec close.',
    'Variance is behavioral, not structural — interchange schedule and bps-per-dollar unchanged. Mass-market discretionary tickets pulled into October by promo timing; premium-travel cohort still holding yield.'),
  ('Credit Card', 'Treasury',  'FTP pool rate (card receivables)',   4.85,   4.92,   '%',   -1.44,  -9200000, 'May 2026',
    'FTP pool rate 4.85% vs plan 4.92% — −7 bps below lock, $9.2M NIM headwind on card receivables.',
    'ALCO confirm hedge roll + deposit promo-tier response by Friday; Treasury reassess FTP anchor if competitor CD curve persists.',
    'Pricing-curve signal, not a desk error — competitor CD reference rate moved market beta. Front-book repricing is structural; not transient quarter-end behavior.'),
  ('Credit Card', 'Loss',      'Vintage NCO @ 12MOB',                3.35,   3.52,   '%',   -5.07, -11200000, '2025–2026 vintages',
    'Vintage NCO at 12 months on book 3.35% vs plan 3.52% — −17 bps favorable, $11.2M tailwind across 2025–2026 cohorts.',
    'Risk to confirm CECL overlay does not lean on this favorable trend; FP&A to decompose by vintage at next risk workshop.',
    'Cohort-specific migration, not systemic improvement. Thin-file segment still elevated; aggregate roll rates within tolerance — model recommends keeping current CECL overlay.'),
  ('Credit Card', 'Macro',     'Fed path (terminal rate)',           5.25,   5.50,   '%',   -4.76,  -7800000, 'FY2026',
    'Fed terminal rate 5.25% vs plan 5.50% — −25 bps below lock, $7.8M NIM impact (lower asset yield largely offset by lower funding cost).',
    'Macro to sign-off revised sensitivity for board appendix; FP&A refresh interest-income forecast for Q4 close.',
    'Path revision driven by softer CPI prints, not a recession scenario. Asset side moves before funding repricing — net NIM impact is muted, but PPNR run-rate adjusts down.');

TRUNCATE TABLE fpa_demo_v2.gold.channel_funnel;
INSERT INTO fpa_demo_v2.gold.channel_funnel
SELECT
  week_start,
  channel,
  applications,
  booked_accounts,
  active_accounts,
  CAST(new_account_spend_usd AS DOUBLE),
  CAST(cpa_plan_usd AS DOUBLE),
  CAST(cpa_actual_usd AS DOUBLE),
  ROUND(100.0 * booked_accounts / NULLIF(applications, 0), 2),
  ROUND(100.0 * active_accounts / NULLIF(booked_accounts, 0), 2)
FROM fpa_demo_v2.silver.v_channel_funnel_conformed;

-- Fix #9 — channel_alerts seed mirrors what the Lakeflow pipeline (infra/lakeflow/channel_alerts_pipeline.py)
-- would emit. Each row carries the rule_id + rule_threshold that fired, so the UI can render
-- "Rule: <threshold>" chips. In Live UC mode, recommended_action is regenerated by AI; in Demo
-- mode the seeded text below is used directly.
TRUNCATE TABLE fpa_demo_v2.gold.channel_alerts;
INSERT INTO fpa_demo_v2.gold.channel_alerts VALUES
  ('critical', 'Paid search conversion −12% WoW',
    'Digital funnel leakage concentrated in premium travel card SKU. App→Book conversion 32.8% vs plan 36.1%.',
    'Shift 15% SEM budget to retargeting cohorts; approve landing page test.', 1,
    'Digital (Search/Social)', 'conv_wow_lt_neg10', 'conversion_wow_pct < -10%'),
  ('warning',  'Branch CPA $312 vs $155 plan',
    'Branch-origin accounts below productivity threshold in 4 metros. CPA 2.0× plan.',
    'Pause branch kiosk pilots; redeploy to micro-market affiliates.', 2,
    'Branch', 'cpa_ratio_gt_2x', 'cpa_actual_usd / cpa_plan_usd > 2.0'),
  ('watch',    'Direct mail outperforming CPA plan',
    'Mail cohort showing higher early-stage spend vs model. CPA $142 vs plan $155 — 8.4% favorable.',
    'Increase mail volume +8% for December wave.', 3,
    'Direct Mail', 'cpa_ratio_lt_95pct', 'cpa_actual_usd / cpa_plan_usd < 0.95');
