-- FR-6. Read-only replay of one proposed routing over a window of labeled history. The Python
-- reference is src/agent/replay_reference.py; tests/unit/test_replay_reference.py pins them equal.
-- Current decision: the segment's active fraud.rule_version row (network_di_rules decides on
-- authorization.fraud_score, equal to auth_status under version 1). Declined means score at or
-- above the decline threshold. The window is half-open: [window_start, window_end).
-- avg_fraud_amount is additive to the PRD signature: the app's Replay model carries it.
-- Revenue kept (DEMO-PRD S14-S16, Spencer 10/21): fewer good customers declined x the mean recovered ticket
-- x 2%, minus the fraud-loss change. avg_ticket is that mean: good, declined today, not declined as proposed.
CREATE OR REPLACE FUNCTION `${catalog}`.`fraud`.`replay_routing`(
    segment_codes ARRAY<STRING>, deciding_source STRING, decline_threshold DOUBLE,
    review_threshold DOUBLE, window_start TIMESTAMP, window_end TIMESTAMP)
RETURNS TABLE (segment_code STRING, n_auth BIGINT, n_good BIGINT, n_fraud BIGINT,
               declined_good_current BIGINT, declined_good_proposed BIGINT, approvals_recovered BIGINT,
               newly_declined_good BIGINT, net_good_declines_avoided BIGINT,
               fraud_caught_current BIGINT, fraud_caught_proposed BIGINT,
               fraud_loss_current DOUBLE, fraud_loss_proposed DOUBLE, fraud_loss_delta DOUBLE,
               avg_ticket DOUBLE, revenue_kept DOUBLE, avg_fraud_amount DOUBLE)
COMMENT 'Read-only replay of a proposed segment routing over labeled history (simulator ground truth). One row per segment plus ALL. Revenue assumes a 2% interchange rate.'
RETURN
WITH cur AS (
  SELECT get_json_object(condition_logic, '$.segment_code') AS seg,
         get_json_object(condition_logic, '$.deciding_source') AS cur_source,
         CAST(get_json_object(condition_logic, '$.decline_threshold') AS DOUBLE) AS cur_decline
  FROM `${catalog}`.`fraud`.`rule_version`
  WHERE rule_version_status = 'active' AND NOT is_fallback_rule
),
a AS (
  SELECT e.segment_code AS seg, e.is_fraud, CAST(e.amount_requested AS DECIMAL(18, 2)) AS amount,
         CASE c.cur_source
           WHEN 'network_di_rules' THEN CAST(e.fraud_score AS DOUBLE)
           WHEN 'network_di' THEN CAST(w.network_di_score AS DOUBLE)
           WHEN 'plaid' THEN CAST(w.plaid_score AS DOUBLE)
           WHEN 'ews' THEN CAST(w.ews_score AS DOUBLE)
           WHEN 'issuer_inhouse' THEN CAST(w.issuer_inhouse_score AS DOUBLE)
         END AS cur_score,
         c.cur_decline,
         CASE replay_routing.deciding_source
           WHEN 'network_di' THEN CAST(w.network_di_score AS DOUBLE)
           WHEN 'plaid' THEN CAST(w.plaid_score AS DOUBLE)
           WHEN 'ews' THEN CAST(w.ews_score AS DOUBLE)
           WHEN 'issuer_inhouse' THEN CAST(w.issuer_inhouse_score AS DOUBLE)
         END AS prop_score
  FROM `${catalog}`.`idm_ext`.`v_authorization_enriched` e
  JOIN `${catalog}`.`idm_ext`.`v_score_wide` w ON w.authorization_id = e.authorization_id
  JOIN cur c ON c.seg = e.segment_code
  WHERE array_contains(replay_routing.segment_codes, e.segment_code)
    AND e.request_timestamp >= replay_routing.window_start
    AND e.request_timestamp < replay_routing.window_end
    AND (CASE WHEN replay_routing.deciding_source IN ('issuer_inhouse', 'plaid', 'ews', 'network_di')
                   AND 0 <= replay_routing.review_threshold
                   AND replay_routing.review_threshold <= replay_routing.decline_threshold
                   AND replay_routing.decline_threshold <= 999
              THEN TRUE
              ELSE raise_error('replay_routing: deciding_source must be issuer_inhouse, plaid, ews or network_di, and 0 <= review_threshold <= decline_threshold <= 999') END)
),
d AS (
  SELECT seg, is_fraud, amount,
         coalesce(cur_score >= cur_decline, FALSE) AS cur_declined,
         coalesce(prop_score >= replay_routing.decline_threshold, FALSE) AS prop_declined,
         coalesce(prop_score < replay_routing.review_threshold, FALSE) AS prop_approved
  FROM a
),
g AS (
  SELECT coalesce(seg, 'ALL') AS segment_code,
         count(*) AS n_auth,
         count_if(NOT is_fraud) AS n_good,
         count_if(is_fraud) AS n_fraud,
         count_if(NOT is_fraud AND cur_declined) AS declined_good_current,
         count_if(NOT is_fraud AND prop_declined) AS declined_good_proposed,
         count_if(NOT is_fraud AND cur_declined AND prop_approved) AS approvals_recovered,
         count_if(NOT is_fraud AND NOT cur_declined AND prop_declined) AS newly_declined_good,
         count_if(is_fraud AND cur_declined) AS fraud_caught_current,
         count_if(is_fraud AND prop_declined) AS fraud_caught_proposed,
         coalesce(sum(CASE WHEN is_fraud AND NOT cur_declined THEN amount END), 0) AS loss_cur,
         coalesce(sum(CASE WHEN is_fraud AND NOT prop_declined THEN amount END), 0) AS loss_prop,
         round(avg(CASE WHEN NOT is_fraud AND cur_declined AND NOT prop_declined THEN amount END), 2) AS avg_ticket,
         round(avg(CASE WHEN is_fraud THEN amount END), 2) AS avg_fraud_amount
  FROM d
  GROUP BY GROUPING SETS ((seg), ())
)
SELECT segment_code, n_auth, n_good, n_fraud, declined_good_current, declined_good_proposed,
       approvals_recovered, newly_declined_good,
       declined_good_current - declined_good_proposed AS net_good_declines_avoided,
       fraud_caught_current, fraud_caught_proposed,
       CAST(round(loss_cur, 2) AS DOUBLE) AS fraud_loss_current,
       CAST(round(loss_prop, 2) AS DOUBLE) AS fraud_loss_proposed,
       CAST(round(loss_prop - loss_cur, 2) AS DOUBLE) AS fraud_loss_delta,
       CAST(avg_ticket AS DOUBLE) AS avg_ticket,
       CAST(CASE WHEN n_good > 0 THEN round((declined_good_current - declined_good_proposed) * coalesce(avg_ticket, 0)
                                            * 0.02 - (loss_prop - loss_cur), 2) END AS DOUBLE) AS revenue_kept,
       CAST(avg_fraud_amount AS DOUBLE) AS avg_fraud_amount
FROM g
ORDER BY segment_code = 'ALL', segment_code;
