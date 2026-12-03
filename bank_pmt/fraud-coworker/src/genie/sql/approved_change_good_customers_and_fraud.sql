-- The replay of the latest approved routing change, per segment and in total (segment_code 'ALL').
WITH latest AS (
  SELECT proposal_id FROM ${catalog}.fraud_ops.routing_change_audit
  WHERE executed_at >= COALESCE((SELECT max(started_at) FROM ${catalog}.fraud_ops.demo_run WHERE presenter IS NULL), TIMESTAMP '1900-01-01 00:00:00')
  ORDER BY executed_at DESC LIMIT 1
), replay AS (
  SELECT CAST(get_json_object(p.card, '$.numbers.n_days') AS INT) AS replay_days,
         explode(from_json(get_json_object(p.card, '$.replay_rows'),
           'array<struct<segment_code:string,approvals_recovered:bigint,newly_declined_good:bigint,net_good_declines_avoided:bigint,fraud_caught_current:bigint,fraud_caught_proposed:bigint,n_fraud:bigint,revenue_kept:double,fraud_loss_delta:double,avg_ticket:double>>')) AS r
  FROM ${catalog}.fraud_ops.routing_proposal p JOIN latest l ON l.proposal_id = p.proposal_id
)
SELECT r.segment_code, CASE WHEN r.segment_code = 'ALL' THEN 'all segments in the change' ELSE concat(CASE substr(r.segment_code, 1, 2) WHEN 'T1' THEN 'cardholders under 1 year' WHEN 'T2' THEN '1 to 5 year cardholders' ELSE '5+ year cardholders' END, ', ', CASE substr(r.segment_code, 3, 1) WHEN 'P' THEN 'in person' WHEN 'O' THEN 'online' ELSE 'mobile' END, ', ', CASE substr(r.segment_code, 4, 1) WHEN 'X' THEN 'cross-border' ELSE 'domestic' END, ' ', CASE substr(r.segment_code, 5) WHEN 'TRV' THEN 'travel' WHEN 'GRO' THEN 'grocery' WHEN 'DIG' THEN 'digital goods' ELSE 'general retail' END) END AS segment_name, replay_days,
       r.approvals_recovered AS good_customers_now_approved, r.newly_declined_good AS good_customers_newly_declined,
       r.net_good_declines_avoided AS net_fewer_good_declines,
       r.fraud_caught_current AS fraud_caught_before, r.fraud_caught_proposed AS fraud_caught_after, r.n_fraud AS fraud_total,
       ROUND(r.fraud_loss_delta, 2) AS fraud_loss_change_usd
FROM replay
ORDER BY r.segment_code = 'ALL', r.segment_code
