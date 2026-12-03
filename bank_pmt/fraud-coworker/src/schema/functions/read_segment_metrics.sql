-- FR-6. Read-only: the latest F7 refresh of fraud.segment_metrics for one scope ('segment' or 'hero').
CREATE OR REPLACE FUNCTION `${catalog}`.`fraud`.`read_segment_metrics`(scope STRING)
RETURNS TABLE (metrics_run_id STRING, window_label STRING, window_start TIMESTAMP, window_end TIMESTAMP,
               segment_code STRING, score_source STRING, n_auth BIGINT, n_good BIGINT, n_fraud BIGINT,
               declined_good BIGINT, declined_fraud BIGINT, false_decline_rate DOUBLE, fraud_catch DOUBLE,
               approval_rate DOUBLE, is_hero_segment BOOLEAN, t_star DOUBLE, t4_run_id STRING)
COMMENT 'Read-only. False-decline rate, fraud catch and approval rate by segment and score source from the latest F7 refresh, on labeled history (simulator ground truth).'
RETURN
SELECT m.metrics_run_id, m.window_label, m.window_start, m.window_end, m.segment_code, m.score_source,
       m.n_auth, m.n_good, m.n_fraud, m.declined_good, m.declined_fraud,
       -- Six decimals (src/common/t7safe.py): a full-precision double in the agent's logged prompt reads as a
       -- 16-digit run to T7.
       ROUND(m.false_decline_rate, 6) AS false_decline_rate, ROUND(m.fraud_catch, 6) AS fraud_catch,
       ROUND(m.approval_rate, 6) AS approval_rate, m.is_hero_segment, ROUND(m.t_star, 6) AS t_star, m.t4_run_id
FROM `${catalog}`.`fraud`.`segment_metrics` m
WHERE m.scope = (CASE WHEN read_segment_metrics.scope IN ('segment', 'hero') THEN read_segment_metrics.scope
                      ELSE raise_error('read_segment_metrics: scope must be segment or hero') END)
  AND m.metrics_run_id = (SELECT max_by(metrics_run_id, computed_at) FROM `${catalog}`.`fraud`.`segment_metrics`)
ORDER BY m.segment_code, m.score_source;
