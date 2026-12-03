-- Beat 2 at the close: at the same 80% fraud catch, how far the network score's false declines sit above the
-- best source in each segment. Latest unplanted matrix run per segment and source.
WITH latest AS (
  SELECT * FROM ${catalog}.fraud_ops.t4_source_matrix WHERE plant = 'none'
  QUALIFY row_number() OVER (PARTITION BY segment_code, source ORDER BY run_ts DESC) = 1
), net AS (
  SELECT segment_code, fdr AS network_fdr FROM latest WHERE source = 'network_di'
), best AS (
  SELECT segment_code, source AS best_source, fdr AS best_fdr FROM latest
  QUALIFY row_number() OVER (PARTITION BY segment_code ORDER BY fdr, source) = 1
)
SELECT n.segment_code, concat(CASE substr(n.segment_code, 1, 2) WHEN 'T1' THEN 'cardholders under 1 year' WHEN 'T2' THEN '1 to 5 year cardholders' ELSE '5+ year cardholders' END, ', ', CASE substr(n.segment_code, 3, 1) WHEN 'P' THEN 'in person' WHEN 'O' THEN 'online' ELSE 'mobile' END, ', ', CASE substr(n.segment_code, 4, 1) WHEN 'X' THEN 'cross-border' ELSE 'domestic' END, ' ', CASE substr(n.segment_code, 5) WHEN 'TRV' THEN 'travel' WHEN 'GRO' THEN 'grocery' WHEN 'DIG' THEN 'digital goods' ELSE 'general retail' END) AS segment_name,
       n.segment_code IN ('T3PXTRV', 'T3OXTRV', 'T3MXTRV') AS is_hero_segment,
       ROUND(100 * n.network_fdr, 1) AS network_score_false_decline_pct,
       CASE b.best_source WHEN 'network_di' THEN 'Network score' WHEN 'plaid' THEN 'Consortium score'
                          WHEN 'ews' THEN 'Bureau score' ELSE 'Issuer model' END AS lowest_false_decline_source,
       ROUND(100 * b.best_fdr, 1) AS lowest_false_decline_pct,
       ROUND(100 * (n.network_fdr - b.best_fdr), 1) AS excess_false_decline_points
FROM net n JOIN best b USING (segment_code)
ORDER BY excess_false_decline_points DESC
