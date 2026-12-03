WITH authorization_segments AS (
  SELECT a.authorization_id, r.rule_code AS segment_code
  FROM ${catalog}.transaction.authorization a
  JOIN ${catalog}.fraud.score_event s ON s.authorization_id = a.authorization_id AND pmod(s.score_event_id, 4) = 0
  JOIN ${catalog}.fraud.fraud_rule r ON r.fraud_rule_id = s.fraud_rule_id
  WHERE a.auth_status = 'approved'
), rates AS (
  SELECT x.segment_code, COUNT(*) AS approved_authorizations, COUNT(d.dispute_case_id) AS fraud_chargebacks
  FROM authorization_segments x LEFT JOIN ${catalog}.dispute.dispute_case d ON d.authorization_id = x.authorization_id AND d.dispute_type = 'fraud'
  GROUP BY x.segment_code
)
SELECT r.segment_code, s.segment_name, r.approved_authorizations, r.fraud_chargebacks, ROUND(10000.0 * r.fraud_chargebacks / r.approved_authorizations, 2) AS fraud_chargebacks_per_10000_approved
FROM rates r LEFT JOIN ${catalog}.cardholder.segment s ON s.segment_code = r.segment_code
ORDER BY fraud_chargebacks_per_10000_approved DESC
