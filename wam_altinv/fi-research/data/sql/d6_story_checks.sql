-- D6 Story Checks — PASS/FAIL per assertion.
WITH m AS (
  SELECT max(CASE WHEN model_variant='baseline' THEN r2 END) r2_base,
         max(CASE WHEN model_variant='altsig'   THEN r2 END) r2_alt
  FROM {{ns}}.gold_factor_model_metrics),
ind AS (SELECT r2_lift FROM {{ns}}.gold_factor_model_lift_by_sector WHERE sector='Industrials'),
bbb AS (SELECT r2_lift FROM {{ns}}.gold_factor_model_lift_by_rating WHERE credit_rating='BBB-'),
-- BA watchlist rank over the final 5 trading days
ba_rank AS (SELECT max(conviction_rank) worst_rank
            FROM {{ns}}.gold_daily_watchlist WHERE ticker='BA' AND date_key >= date_sub(DATE'{{demo_as_of}}',7)),
-- case-study capture
caps AS (SELECT
  sum(CASE WHEN case_id='BA_DOOR_PLUG_2024Q1' AND captured AND lead_time_days>0 THEN 1 ELSE 0 END) dp,
  sum(CASE WHEN case_id='BA_FALLEN_ANGEL_2025Q3' AND captured AND lead_time_days>0 THEN 1 ELSE 0 END) fa,
  min(lead_time_days) min_lead
  FROM {{ns}}.gold_case_study_timeline),
bt AS (SELECT hit_rate_pct, avg_lead_time_days FROM {{ns}}.gold_alert_backtest_summary)
SELECT 'AltSig R² ≥ baseline (overall)' AS assertion,
       concat(CAST((SELECT r2_base FROM m) AS STRING),' → ',CAST((SELECT r2_alt FROM m) AS STRING)) AS observed,
       IF((SELECT r2_alt FROM m) >= (SELECT r2_base FROM m),'PASS','FAIL') AS result
UNION ALL SELECT 'AltSig lift positive on Industrials', CAST((SELECT r2_lift FROM ind) AS STRING), IF((SELECT r2_lift FROM ind)>0,'PASS','FAIL')
UNION ALL SELECT 'AltSig lift positive on BBB-', CAST((SELECT r2_lift FROM bbb) AS STRING), IF((SELECT r2_lift FROM bbb)>0,'PASS','FAIL')
UNION ALL SELECT 'BA top-3 on watchlist final week', concat('worst rank ',CAST((SELECT worst_rank FROM ba_rank) AS STRING)), IF((SELECT worst_rank FROM ba_rank)<=3,'PASS','FAIL')
UNION ALL SELECT 'door-plug captured w/ positive lead', CAST((SELECT dp FROM caps) AS STRING), IF((SELECT dp FROM caps)=1,'PASS','FAIL')
UNION ALL SELECT 'fallen-angel captured w/ positive lead', CAST((SELECT fa FROM caps) AS STRING), IF((SELECT fa FROM caps)=1,'PASS','FAIL')
UNION ALL SELECT 'all alerts fire before peak (lead>0)', CAST((SELECT min_lead FROM caps) AS STRING), IF((SELECT min_lead FROM caps)>0,'PASS','FAIL')
UNION ALL SELECT 'backtest hit rate = 100%', concat(CAST((SELECT hit_rate_pct FROM bt) AS STRING),'%'), IF((SELECT hit_rate_pct FROM bt)=100,'PASS','FAIL');
