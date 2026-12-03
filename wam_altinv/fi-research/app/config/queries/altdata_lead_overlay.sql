-- S3 lead overlay (V1): blended alt-signal bearish-z vs Boeing OAS, weekly — the
-- signal rises ~46d BEFORE each spread blowout. Two y-scales (z left, bps right).
WITH sig AS (
  SELECT date_trunc('WEEK', date_key) AS week_start, AVG(blended_bearish_z) AS z
  FROM state_street_demo_catalog.fi_demo.gold_altdata_signal_daily GROUP BY 1
),
oas AS (
  SELECT date_trunc('WEEK', date_key) AS week_start, AVG(oas_bps) AS ba_oas
  FROM state_street_demo_catalog.fi_demo.silver_issuer_spread_daily WHERE ticker = 'BA' GROUP BY 1
)
SELECT sig.week_start, ROUND(sig.z, 2) AS blended_bearish_z, ROUND(oas.ba_oas, 1) AS ba_oas
FROM sig JOIN oas USING (week_start)
ORDER BY sig.week_start
