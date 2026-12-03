-- D9 Story Checks — PASS/FAIL per assertion.
WITH base AS (SELECT * FROM {{ns}}.opt_summary WHERE solution_id='OPT_BASE'),
var  AS (SELECT * FROM {{ns}}.opt_summary WHERE solution_id='OPT_ESG_VARIANT'),
ba   AS (SELECT active_weight_pct FROM {{ns}}.opt_solution WHERE ticker='BA'),
stress AS (SELECT
  max(abs(relative_return_pct)) max_abs_rel,
  max(CASE WHEN is_worst_case THEN relative_return_pct END) worst_rel,
  sum(CASE WHEN is_worst_case THEN 1 ELSE 0 END) n_worst,
  sum(CASE WHEN scenario='2022_RATE_SHOCK' AND is_worst_case THEN 1 ELSE 0 END) worst_is_2022
  FROM {{ns}}.opt_stress_tests),
inputs AS (SELECT
  (SELECT count(*) FROM {{ns}}.esg_scores_v3 WHERE NOT is_certified) esg_uncert,
  (SELECT count(*) FROM {{ns}}.live_holdings WHERE lineage_ref IS NULL) lh_nolineage,
  (SELECT count(*) FROM {{ns}}.client_ips_table) ips_rows)
SELECT 'base TE ≤ 25bps' AS assertion, concat(CAST((SELECT te_bps FROM base) AS STRING),'bps') AS observed, IF((SELECT te_bps FROM base)<=25,'PASS','FAIL') AS result
UNION ALL SELECT 'base name count ≤ cap (80)', CAST((SELECT name_count FROM base) AS STRING), IF((SELECT name_count FROM base)<=80,'PASS','FAIL')
UNION ALL SELECT 'base all constraints satisfied', CAST((SELECT all_constraints_ok FROM base) AS STRING), IF((SELECT all_constraints_ok FROM base),'PASS','FAIL')
UNION ALL SELECT 'BA active weight managed down (<0)', CAST((SELECT active_weight_pct FROM ba) AS STRING), IF((SELECT active_weight_pct FROM ba) < 0,'PASS','FAIL')
UNION ALL SELECT 'variant fewer names than base', concat(CAST((SELECT name_count FROM var) AS STRING),' < ',CAST((SELECT name_count FROM base) AS STRING)), IF((SELECT name_count FROM var) < (SELECT name_count FROM base),'PASS','FAIL')
UNION ALL SELECT 'variant TE within 25bps', concat(CAST((SELECT te_bps FROM var) AS STRING),'bps'), IF((SELECT te_bps FROM var)<=25,'PASS','FAIL')
UNION ALL SELECT 'all stress within ±15% of bench', concat(CAST((SELECT max_abs_rel FROM stress) AS STRING),'% max'), IF((SELECT max_abs_rel FROM stress)<=15,'PASS','FAIL')
UNION ALL SELECT 'worst case ≈ 2022 rate shock', concat('2022 = ',CAST((SELECT worst_rel FROM stress) AS STRING),'%'), IF((SELECT worst_is_2022 FROM stress)=1 AND (SELECT worst_rel FROM stress)<=-2.0 AND (SELECT worst_rel FROM stress)>=-2.5,'PASS','FAIL')
UNION ALL SELECT 'ESG inputs certified', concat(CAST((SELECT esg_uncert FROM inputs) AS STRING),' uncertified'), IF((SELECT esg_uncert FROM inputs)=0,'PASS','FAIL')
UNION ALL SELECT 'holdings + IPS carry lineage/rules', concat('lh_nolineage=',CAST((SELECT lh_nolineage FROM inputs) AS STRING),', ips_rows=',CAST((SELECT ips_rows FROM inputs) AS STRING)), IF((SELECT lh_nolineage FROM inputs)=0 AND (SELECT ips_rows FROM inputs)>0,'PASS','FAIL');
