WITH latest_matrix AS (SELECT * FROM ${catalog}.fraud_ops.t4_source_matrix WHERE plant = 'none' QUALIFY row_number() OVER (PARTITION BY segment_code, source ORDER BY run_ts DESC) = 1)
SELECT m.segment_code, s.segment_name,
       CASE m.source WHEN 'network_di' THEN 'Network score' WHEN 'plaid' THEN 'Consortium score' WHEN 'ews' THEN 'Bureau score' ELSE 'Issuer model' END AS score_source,
       ROUND(100.0 * m.fdr, 3) AS false_decline_rate_pct, ROUND(100.0 * m.catch, 1) AS fraud_catch_pct, m.threshold_used
FROM latest_matrix m
LEFT JOIN ${catalog}.cardholder.segment s ON s.segment_code = m.segment_code
WHERE m.is_lowest_fdr
ORDER BY m.segment_code, false_decline_rate_pct
