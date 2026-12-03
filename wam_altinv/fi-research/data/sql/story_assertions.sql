-- ============================================================================
-- D11 · story_assertions.sql — the demo-readiness gate. Headline assertion per
-- phase that the Boeing story holds end-to-end + a freshness/completeness sweep.
-- Per-phase detail lives in data/sql/dN_story_checks.sql (run together via
-- run_all_checks). This suite must be 100% PASS before agent/app work begins.
-- ============================================================================
WITH
issuers AS (SELECT count(*) n, sum(CASE WHEN ticker='BA' AND sector='Industrials' THEN 1 ELSE 0 END) ba, sum(CASE WHEN is_control THEN 1 ELSE 0 END) ctrl FROM {{ns}}.dim_issuer),
ba_arc AS (SELECT
  (SELECT avg(oas_bps) FROM {{ns}}.silver_issuer_spread_daily WHERE ticker='BA' AND date_key BETWEEN DATE'2024-02-27' AND DATE'2024-02-29')
  -(SELECT avg(oas_bps) FROM {{ns}}.silver_issuer_spread_daily WHERE ticker='BA' AND date_key BETWEEN DATE'2024-01-02' AND DATE'2024-01-05') dp),
ig2hy AS (SELECT count(*) c FROM {{ns}}.bronze_rating_actions WHERE ticker='BA' AND is_ig_to_hy AND action_date=DATE'{{demo_as_of}}'),
covz AS (SELECT count(*) bad FROM (SELECT covenant_zscore, lag(covenant_zscore) OVER (ORDER BY filed_date) p FROM {{ns}}.silver_extracted_sentiment WHERE ticker='BA') WHERE p IS NOT NULL AND covenant_zscore>p),
wl AS (SELECT max(conviction_rank) r FROM {{ns}}.gold_daily_watchlist WHERE ticker='BA' AND date_key>=date_sub(DATE'{{demo_as_of}}',7)),
bt AS (SELECT hit_rate_pct h FROM {{ns}}.gold_alert_backtest_summary),
fm AS (SELECT max(CASE WHEN model_variant='altsig' THEN r2 END)-max(CASE WHEN model_variant='baseline' THEN r2 END) lift FROM {{ns}}.gold_factor_model_metrics),
exp AS (SELECT sharpe FROM {{ns}}.gold_experiment_runs WHERE is_recommended),
brk AS (SELECT breach_flag, hour(breach_ts) h, driver_weight_pct FROM {{ns}}.gold_strategy_drift WHERE constraint_type='IG_ONLY' AND strategy_id='STRAT_ACTDUR'),
green AS (SELECT sum(CASE WHEN strategy_id<>'STRAT_ACTDUR' AND rag_status='GREEN' THEN 1 ELSE 0 END) g FROM {{ns}}.strategy_metrics_daily WHERE date_key=DATE'{{demo_as_of}}'),
opt AS (SELECT te_bps FROM {{ns}}.opt_summary WHERE solution_id='OPT_BASE'),
strs AS (SELECT max(abs(relative_return_pct)) m FROM {{ns}}.opt_stress_tests),
orph AS (SELECT count(*) c FROM {{ns}}.alert_citations c LEFT JOIN {{ns}}.bronze_documents d ON d.doc_id=c.doc_id WHERE d.doc_id IS NULL OR c.page_no>d.page_count),
lead AS (SELECT lead_ticker lt FROM {{ns}}.app_morning_briefings QUALIFY row_number() OVER (ORDER BY section_order)=1),
-- freshness / completeness
fresh AS (SELECT
  (SELECT max(date_key) FROM {{ns}}.silver_issuer_spread_daily) s1,
  (SELECT max(date_key) FROM {{ns}}.bronze_macro_daily) s2,
  (SELECT max(date_key) FROM {{ns}}.silver_signal_features_daily) s3),
recon AS (SELECT
  (SELECT round(sum(weight_pct),3) FROM {{ns}}.strategy_holdings WHERE strategy_id='STRAT_ACTDUR' AND ticker='BA') hw,
  (SELECT driver_weight_pct FROM {{ns}}.gold_strategy_drift WHERE constraint_type='IG_ONLY') dw),
cov44 AS (SELECT count(DISTINCT ticker) c FROM {{ns}}.silver_issuer_spread_daily)
SELECT 'D1 · 44 issuers, BA Industrials, 1 control' AS assertion, IF((SELECT n FROM issuers)=44 AND (SELECT ba FROM issuers)=1 AND (SELECT ctrl FROM issuers)=1,'PASS','FAIL') AS result
UNION ALL SELECT 'D3 · BA door-plug +42bps (±5)', IF(abs((SELECT dp FROM ba_arc)-42)<=5,'PASS','FAIL')
UNION ALL SELECT 'D3 · BA IG→HY on DEMO_AS_OF', IF((SELECT c FROM ig2hy)=1,'PASS','FAIL')
UNION ALL SELECT 'D5 · BA covenant z monotonic ↓', IF((SELECT bad FROM covz)=0,'PASS','FAIL')
UNION ALL SELECT 'D6 · BA watchlist top-3 final week', IF((SELECT r FROM wl)<=3,'PASS','FAIL')
UNION ALL SELECT 'D6 · alert backtest 100% hit', IF((SELECT h FROM bt)=100,'PASS','FAIL')
UNION ALL SELECT 'D6 · AltSig R² lift > 0', IF((SELECT lift FROM fm)>0,'PASS','FAIL')
UNION ALL SELECT 'D7 · recommended experiment Sharpe ~0.98', IF((SELECT sharpe FROM exp)>=0.9,'PASS','FAIL')
UNION ALL SELECT 'D8 · IG-only breach on DEMO_AS_OF AM', IF((SELECT breach_flag FROM brk) AND (SELECT h FROM brk)<12,'PASS','FAIL')
UNION ALL SELECT 'D8 · other 4 strategies GREEN', IF((SELECT g FROM green)=4,'PASS','FAIL')
UNION ALL SELECT 'D9 · base TE ≤ 25bps', IF((SELECT te_bps FROM opt)<=25,'PASS','FAIL')
UNION ALL SELECT 'D9 · stress within ±15%', IF((SELECT m FROM strs)<=15,'PASS','FAIL')
UNION ALL SELECT 'D10 · briefing leads with Boeing', IF((SELECT lt FROM lead)='BA','PASS','FAIL')
UNION ALL SELECT 'D10 · 0 orphan citations', IF((SELECT c FROM orph)=0,'PASS','FAIL')
UNION ALL SELECT 'FRESH · daily tables end at DEMO_AS_OF', IF((SELECT s1 FROM fresh)=DATE'{{demo_as_of}}' AND (SELECT s2 FROM fresh)=DATE'{{demo_as_of}}' AND (SELECT s3 FROM fresh)=DATE'{{demo_as_of}}','PASS','FAIL')
UNION ALL SELECT 'RECON · BA exposure reconciles (holdings=drift)', IF((SELECT hw FROM recon)=(SELECT dw FROM recon),'PASS','FAIL')
UNION ALL SELECT 'COVERAGE · all 44 issuers in spread history', IF((SELECT c FROM cov44)=44,'PASS','FAIL');
