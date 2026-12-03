-- D8 Story Checks — PASS/FAIL per assertion.
WITH
flagged AS (SELECT strategy_id FROM {{ns}}.dim_strategy WHERE holds_boeing),
ba_held AS (SELECT count(*) c, round(sum(weight_pct),3) w FROM {{ns}}.strategy_holdings
            WHERE strategy_id=(SELECT strategy_id FROM flagged) AND ticker='BA'),
ba_else AS (SELECT count(*) c FROM {{ns}}.strategy_holdings WHERE ticker='BA' AND strategy_id<>(SELECT strategy_id FROM flagged)),
brk AS (SELECT breach_flag, magnitude, breach_ts, driver_ticker, driver_positions, driver_weight_pct
        FROM {{ns}}.gold_strategy_drift WHERE constraint_type='IG_ONLY' AND strategy_id='STRAT_ACTDUR'),
rag AS (SELECT
  sum(CASE WHEN strategy_id='STRAT_ACTDUR' AND rag_status='RED' THEN 1 ELSE 0 END) actdur_red,
  sum(CASE WHEN strategy_id<>'STRAT_ACTDUR' AND rag_status='GREEN' THEN 1 ELSE 0 END) others_green,
  count(*) total
  FROM {{ns}}.strategy_metrics_daily WHERE date_key=DATE'{{demo_as_of}}')
SELECT 'flagged strategy holds BA' AS assertion, concat((SELECT strategy_id FROM flagged),' / ',CAST((SELECT c FROM ba_held) AS STRING),' lots') AS observed,
       IF((SELECT c FROM ba_held)>=1,'PASS','FAIL') AS result
UNION ALL SELECT 'BA held ONLY in flagged strategy', CAST((SELECT c FROM ba_else) AS STRING), IF((SELECT c FROM ba_else)=0,'PASS','FAIL')
UNION ALL SELECT 'IG-only mandate breached', CAST((SELECT breach_flag FROM brk) AS STRING), IF((SELECT breach_flag FROM brk),'PASS','FAIL')
UNION ALL SELECT 'breach_ts on DEMO_AS_OF morning', CAST((SELECT breach_ts FROM brk) AS STRING), IF(to_date((SELECT breach_ts FROM brk))=DATE'{{demo_as_of}}' AND hour((SELECT breach_ts FROM brk)) < 12,'PASS','FAIL')
UNION ALL SELECT 'flagged strategy RED on demo day', CAST((SELECT actdur_red FROM rag) AS STRING), IF((SELECT actdur_red FROM rag)=1,'PASS','FAIL')
UNION ALL SELECT 'other 4 strategies GREEN on demo day', CAST((SELECT others_green FROM rag) AS STRING), IF((SELECT others_green FROM rag)=4,'PASS','FAIL')
UNION ALL SELECT 'drift root-cause = BA', (SELECT driver_ticker FROM brk), IF((SELECT driver_ticker FROM brk)='BA','PASS','FAIL')
UNION ALL SELECT 'drift quantifies exposure across N positions', concat(CAST((SELECT driver_positions FROM brk) AS STRING),' lots / ',CAST((SELECT driver_weight_pct FROM brk) AS STRING),'%'), IF((SELECT driver_positions FROM brk)=3 AND (SELECT driver_weight_pct FROM brk)>0,'PASS','FAIL')
UNION ALL SELECT 'consistency: drift weight = holdings BA weight', concat(CAST((SELECT driver_weight_pct FROM brk) AS STRING),' vs ',CAST((SELECT w FROM ba_held) AS STRING)), IF((SELECT driver_weight_pct FROM brk)=(SELECT w FROM ba_held),'PASS','FAIL');
