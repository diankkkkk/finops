-- T4 on the hero cohort: the latest unplanted T4 gate row measured on the current test window (its good count
-- equals the window's), so the answer always matches the tables the app reads.
WITH w AS (
  SELECT window_start, window_end FROM ${catalog}.fraud.segment_metrics ORDER BY computed_at DESC LIMIT 1
), current_window AS (
  SELECT count_if(NOT e.is_fraud) AS n_good
  FROM ${catalog}.idm_ext.v_authorization_enriched e CROSS JOIN w
  WHERE e.is_hero_cohort AND e.is_fraud IS NOT NULL AND e.request_timestamp BETWEEN w.window_start AND w.window_end
), t4 AS (
  SELECT g.*, CAST(get_json_object(g.metrics, '$.n_good') AS BIGINT) AS n_good
  FROM ${catalog}.fraud_ops.gate_run g
  WHERE g.gate_id = 'T4' AND g.plant = 'none'
)
SELECT t4.run_ts, left(t4.git_sha, 7) AS git_sha, t4.passed, t4.n_good AS good_authorizations,
       CAST(get_json_object(t4.metrics, '$.n_fraud') AS BIGINT) AS fraud_authorizations,
       ROUND(100 * CAST(get_json_object(t4.metrics, '$.fdr_baseline') AS DOUBLE), 1) AS false_decline_pct_network_rules,
       ROUND(100 * CAST(get_json_object(t4.metrics, '$.fdr_inhouse') AS DOUBLE), 1) AS false_decline_pct_issuer_model,
       ROUND(100 * CAST(get_json_object(t4.metrics, '$.relative_reduction') AS DOUBLE), 1) AS fewer_false_declines_pct,
       ROUND(100 * CAST(get_json_object(t4.metrics, '$.ci_low') AS DOUBLE), 1) AS ci_low_pct,
       ROUND(100 * CAST(get_json_object(t4.metrics, '$.ci_high') AS DOUBLE), 1) AS ci_high_pct,
       ROUND(100 * CAST(get_json_object(t4.metrics, '$.catch_baseline') AS DOUBLE), 1) AS fraud_catch_pct_network_rules,
       ROUND(100 * CAST(get_json_object(t4.metrics, '$.catch_inhouse') AS DOUBLE), 1) AS fraud_catch_pct_issuer_model
FROM t4 JOIN current_window c ON c.n_good = t4.n_good
ORDER BY t4.run_ts DESC
LIMIT 1
