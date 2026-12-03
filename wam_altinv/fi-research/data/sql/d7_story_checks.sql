-- D7 Story Checks — PASS/FAIL per assertion.
WITH rec AS (SELECT * FROM {{ns}}.gold_experiment_runs WHERE is_recommended),
maxs AS (SELECT max(sharpe) ms FROM {{ns}}.gold_experiment_runs),
twin AS (  -- same params as recommended but NLP off
  SELECT e.sharpe AS off_sharpe
  FROM {{ns}}.gold_experiment_runs e JOIN rec
    ON e.universe=rec.universe AND e.lookback_days=rec.lookback_days AND e.objective=rec.objective
   AND e.nlp_signals = false),
mem AS (SELECT count(*) c FROM {{ns}}.gold_research_memory)
SELECT 'recommended has best Sharpe' AS assertion,
       concat('rec ',CAST((SELECT sharpe FROM rec) AS STRING),' = max ',CAST((SELECT ms FROM maxs) AS STRING)) AS observed,
       IF((SELECT sharpe FROM rec) = (SELECT ms FROM maxs),'PASS','FAIL') AS result
UNION ALL SELECT 'NLP-on beats NLP-off by ~0.31',
       concat(CAST((SELECT sharpe FROM rec) AS STRING),' − ',CAST((SELECT off_sharpe FROM twin) AS STRING),' = ',CAST(round((SELECT sharpe FROM rec)-(SELECT off_sharpe FROM twin),3) AS STRING)),
       IF(abs(((SELECT sharpe FROM rec)-(SELECT off_sharpe FROM twin)) - 0.31) <= 0.05,'PASS','FAIL')
UNION ALL SELECT 'NLP-off baseline ~0.67', CAST((SELECT off_sharpe FROM twin) AS STRING), IF(abs((SELECT off_sharpe FROM twin)-0.67)<=0.05,'PASS','FAIL')
UNION ALL SELECT 'recommended turnover ≤ 15%', CAST((SELECT turnover_pct FROM rec) AS STRING), IF((SELECT turnover_pct FROM rec)<=15,'PASS','FAIL')
UNION ALL SELECT 'recommended catches BA blowout', CAST((SELECT catches_ba_blowout FROM rec) AS STRING), IF((SELECT catches_ba_blowout FROM rec),'PASS','FAIL')
UNION ALL SELECT 'recommended is certified', concat(coalesce((SELECT certified_by FROM rec),'NULL'),' @ ',CAST((SELECT certified_date FROM rec) AS STRING)), IF((SELECT certified_by FROM rec) IS NOT NULL,'PASS','FAIL')
UNION ALL SELECT 'Boeing hypothesis among runs', CAST((SELECT count(*) FROM {{ns}}.gold_experiment_runs WHERE catches_ba_blowout) AS STRING), IF((SELECT count(*) FROM {{ns}}.gold_experiment_runs WHERE catches_ba_blowout)>0,'PASS','FAIL')
UNION ALL SELECT 'research_memory row per run (72)', CAST((SELECT c FROM mem) AS STRING), IF((SELECT c FROM mem)=72,'PASS','FAIL');
