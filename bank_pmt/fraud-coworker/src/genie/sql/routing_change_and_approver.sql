-- What changed and who approved it: the latest approved routing change only (latest executed_at, the approval
-- time), one row per segment, in the current demo run (approvals at or after the latest fraud_ops.demo_run started_at). The
-- audit is append-only and keeps every earlier approval, rehearsals and earlier demo runs included.
WITH latest AS (
  SELECT proposal_id FROM ${catalog}.fraud_ops.routing_change_audit
  WHERE executed_at >= COALESCE((SELECT max(started_at) FROM ${catalog}.fraud_ops.demo_run WHERE presenter IS NULL), TIMESTAMP '1900-01-01 00:00:00')
  ORDER BY executed_at DESC LIMIT 1
)
SELECT a.segment_code, concat(CASE substr(a.segment_code, 1, 2) WHEN 'T1' THEN 'cardholders under 1 year' WHEN 'T2' THEN '1 to 5 year cardholders' ELSE '5+ year cardholders' END, ', ', CASE substr(a.segment_code, 3, 1) WHEN 'P' THEN 'in person' WHEN 'O' THEN 'online' ELSE 'mobile' END, ', ', CASE substr(a.segment_code, 4, 1) WHEN 'X' THEN 'cross-border' ELSE 'domestic' END, ' ', CASE substr(a.segment_code, 5) WHEN 'TRV' THEN 'travel' WHEN 'GRO' THEN 'grocery' WHEN 'DIG' THEN 'digital goods' ELSE 'general retail' END) AS segment_name, a.version_number AS new_routing_version,
       get_json_object(p.card, '$.the_change') AS the_change,
       p.proposed_by_name AS proposed_by, p.created_at AS proposed_at,
       a.approver_email AS approved_by, a.executed_at AS approved_at, a.proposal_id
FROM ${catalog}.fraud_ops.routing_change_audit a
JOIN latest l ON l.proposal_id = a.proposal_id
JOIN ${catalog}.fraud_ops.routing_proposal p ON p.proposal_id = a.proposal_id
ORDER BY a.segment_code
