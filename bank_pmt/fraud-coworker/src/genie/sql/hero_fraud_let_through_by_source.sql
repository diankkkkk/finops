WITH hero_fraud_scores AS (
  SELECT r.rule_code AS segment_code, CASE pmod(s.score_event_id, 4) WHEN 0 THEN 'Network score' WHEN 1 THEN 'Consortium score' WHEN 2 THEN 'Bureau score' ELSE 'Issuer model' END AS score_source,
         s.fraud_score, m.threshold_used
  FROM ${catalog}.dispute.dispute_case d
  JOIN ${catalog}.transaction.authorization a ON a.authorization_id = d.authorization_id AND a.payment_txn_id = d.payment_txn_id
  JOIN ${catalog}.fraud.score_event s ON s.authorization_id = a.authorization_id AND s.payment_txn_id = a.payment_txn_id
  JOIN ${catalog}.fraud.fraud_rule r ON r.fraud_rule_id = s.fraud_rule_id
  JOIN (SELECT * FROM ${catalog}.fraud_ops.t4_source_matrix WHERE plant = 'none' QUALIFY row_number() OVER (PARTITION BY segment_code, source ORDER BY run_ts DESC) = 1) m ON m.segment_code = r.rule_code AND m.source = CASE pmod(s.score_event_id, 4) WHEN 0 THEN 'network_di' WHEN 1 THEN 'plaid' WHEN 2 THEN 'ews' ELSE 'issuer_inhouse' END
  WHERE a.auth_status = 'approved' AND d.dispute_type = 'fraud' AND r.rule_code IN ('T3PXTRV', 'T3OXTRV', 'T3MXTRV')
)
SELECT segment_code, score_source, COUNT(*) AS fraud_chargebacks, SUM(CASE WHEN fraud_score < threshold_used THEN 1 ELSE 0 END) AS fraud_let_through,
       ROUND(100.0 * SUM(CASE WHEN fraud_score < threshold_used THEN 1 ELSE 0 END) / COUNT(*), 1) AS fraud_let_through_pct
FROM hero_fraud_scores GROUP BY segment_code, score_source ORDER BY segment_code, fraud_let_through_pct
