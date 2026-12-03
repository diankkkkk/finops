WITH scored_chargebacks AS (
  SELECT d.authorization_id, d.chargeback_reason_code, r.rule_code AS segment_code,
         pmod(s.score_event_id, 4) AS source_index, s.fraud_score, m.threshold_used
  FROM ${catalog}.dispute.dispute_case d
  JOIN ${catalog}.transaction.authorization a ON a.authorization_id = d.authorization_id AND a.payment_txn_id = d.payment_txn_id
  JOIN ${catalog}.fraud.score_event s ON s.authorization_id = a.authorization_id AND s.payment_txn_id = a.payment_txn_id
  JOIN ${catalog}.fraud.fraud_rule r ON r.fraud_rule_id = s.fraud_rule_id
  JOIN (SELECT * FROM ${catalog}.fraud_ops.t4_source_matrix WHERE plant = 'none' QUALIFY row_number() OVER (PARTITION BY segment_code, source ORDER BY run_ts DESC) = 1) m ON m.segment_code = r.rule_code AND m.source = CASE pmod(s.score_event_id, 4) WHEN 0 THEN 'network_di' WHEN 1 THEN 'plaid' WHEN 2 THEN 'ews' ELSE 'issuer_inhouse' END
  WHERE a.auth_status = 'approved' AND d.dispute_type = 'fraud'
)
SELECT chargeback_reason_code, segment_code, COUNT(DISTINCT authorization_id) AS fraud_chargebacks,
       COUNT(DISTINCT CASE WHEN source_index = 0 AND fraud_score >= threshold_used THEN authorization_id END) AS caught_by_network_score,
       COUNT(DISTINCT CASE WHEN source_index = 1 AND fraud_score >= threshold_used THEN authorization_id END) AS caught_by_consortium_score,
       COUNT(DISTINCT CASE WHEN source_index = 2 AND fraud_score >= threshold_used THEN authorization_id END) AS caught_by_bureau_score,
       COUNT(DISTINCT CASE WHEN source_index = 3 AND fraud_score >= threshold_used THEN authorization_id END) AS caught_by_issuer_model
FROM scored_chargebacks GROUP BY chargeback_reason_code, segment_code ORDER BY fraud_chargebacks DESC
