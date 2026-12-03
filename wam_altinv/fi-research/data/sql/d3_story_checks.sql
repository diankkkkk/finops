-- D3 Story Checks — PASS/FAIL per assertion.
WITH ba AS (SELECT date_key, oas_bps FROM {{ns}}.silver_issuer_spread_daily WHERE ticker='BA'),
dp AS (SELECT (SELECT avg(oas_bps) FROM ba WHERE date_key BETWEEN DATE'2024-02-27' AND DATE'2024-02-29')
            - (SELECT avg(oas_bps) FROM ba WHERE date_key BETWEEN DATE'2024-01-02' AND DATE'2024-01-05') AS d),
fa AS (SELECT (SELECT avg(oas_bps) FROM ba WHERE date_key BETWEEN DATE'2025-10-29' AND DATE'2025-10-31')
            - (SELECT avg(oas_bps) FROM ba WHERE date_key BETWEEN DATE'2025-08-27' AND DATE'2025-08-29') AS d),
fw AS (SELECT (SELECT oas_bps FROM ba WHERE date_key=DATE'{{demo_as_of}}')
            - (SELECT avg(oas_bps) FROM ba WHERE date_key BETWEEN DATE'2026-05-20' AND DATE'2026-05-26') AS d),
msd AS (SELECT stddev(oas_bps) sd FROM {{ns}}.silver_issuer_spread_daily WHERE ticker='MSFT'),
hr AS (SELECT count(*) bad FROM (
  SELECT covenant_headroom, LAG(covenant_headroom) OVER (ORDER BY period_end_date) prev
  FROM {{ns}}.bronze_fundamentals_quarterly WHERE ticker='BA')
  WHERE prev IS NOT NULL AND covenant_headroom >= prev),
ig AS (SELECT count(*) c FROM {{ns}}.bronze_rating_actions
       WHERE ticker='BA' AND is_ig_to_hy AND action_date=DATE'{{demo_as_of}}' AND prior_rating='BBB-' AND new_rating='BB+'),
-- BA distance-to-default falls into demo day vs a year earlier
dd AS (SELECT (SELECT distance_to_default FROM {{ns}}.silver_distance_to_default_daily WHERE ticker='BA' AND date_key=DATE'2025-06-03')
            - (SELECT distance_to_default FROM {{ns}}.silver_distance_to_default_daily WHERE ticker='BA' AND date_key=DATE'{{demo_as_of}}') AS drop),
-- consistency: no nulls in key derived columns, FKs resolve
np AS (SELECT count(*) c FROM {{ns}}.bronze_bond_pricing_daily WHERE ytm_pct IS NULL OR bond_oas_bps IS NULL OR clean_price IS NULL),
orphan AS (SELECT count(*) c FROM {{ns}}.bronze_bond_pricing_daily p
           LEFT JOIN {{ns}}.dim_bond b ON p.bond_id=b.bond_id WHERE b.bond_id IS NULL),
cnt AS (SELECT
  (SELECT count(*) FROM {{ns}}.bronze_bond_pricing_daily) pricing,
  (SELECT count(*) FROM {{ns}}.bronze_cds_daily) cds,
  (SELECT count(*) FROM {{ns}}.bronze_equity_daily) eq,
  (SELECT count(*) FROM {{ns}}.silver_bond_curve_daily) curve,
  (SELECT count(*) FROM {{ns}}.silver_distance_to_default_daily) dd)
SELECT 'BA door-plug OAS +42 (±5)'         AS assertion, CAST(round((SELECT d FROM dp),1) AS STRING) AS observed, IF(abs((SELECT d FROM dp)-42)<=5,'PASS','FAIL') AS result
UNION ALL SELECT 'BA fallen-angel OAS +110 (±8)', CAST(round((SELECT d FROM fa),1) AS STRING), IF(abs((SELECT d FROM fa)-110)<=8,'PASS','FAIL')
UNION ALL SELECT 'BA fresh-week widening (>5)',    CAST(round((SELECT d FROM fw),1) AS STRING), IF((SELECT d FROM fw)>5,'PASS','FAIL')
UNION ALL SELECT 'MSFT control near-flat (σ<8)',   CAST(round((SELECT sd FROM msd),2) AS STRING), IF((SELECT sd FROM msd)<8,'PASS','FAIL')
UNION ALL SELECT 'BA covenant headroom monotonic ↓', CAST((SELECT bad FROM hr) AS STRING), IF((SELECT bad FROM hr)=0,'PASS','FAIL')
UNION ALL SELECT 'BA IG→HY on DEMO_AS_OF',         CAST((SELECT c FROM ig) AS STRING), IF((SELECT c FROM ig)=1,'PASS','FAIL')
UNION ALL SELECT 'BA distance-to-default falls YoY', CAST(round((SELECT drop FROM dd),2) AS STRING), IF((SELECT drop FROM dd)>0,'PASS','FAIL')
UNION ALL SELECT 'bond pricing no nulls',          CAST((SELECT c FROM np) AS STRING), IF((SELECT c FROM np)=0,'PASS','FAIL')
UNION ALL SELECT 'bond pricing FK resolves',       CAST((SELECT c FROM orphan) AS STRING), IF((SELECT c FROM orphan)=0,'PASS','FAIL')
UNION ALL SELECT 'derived row counts (157k/39k/39k/39k/39k)',
  concat_ws('/', CAST((SELECT pricing FROM cnt) AS STRING),(SELECT CAST(cds AS STRING) FROM cnt),(SELECT CAST(eq AS STRING) FROM cnt),(SELECT CAST(curve AS STRING) FROM cnt),(SELECT CAST(dd AS STRING) FROM cnt)),
  IF((SELECT pricing FROM cnt)=176*893 AND (SELECT cds FROM cnt)=44*893 AND (SELECT eq FROM cnt)=44*893 AND (SELECT curve FROM cnt)=44*893 AND (SELECT dd FROM cnt)=44*893,'PASS','FAIL');
