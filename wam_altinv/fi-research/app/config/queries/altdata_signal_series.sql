-- S3 alt-data trend (weekly-averaged) for the blended bearish signal + the 3 heroes.
-- Shows the alt signal rising AHEAD of each Boeing credit event.
SELECT
  date_trunc('WEEK', date_key)              AS week_start,
  ROUND(AVG(supplier_credit_stress), 1)     AS supplier_credit_stress,
  ROUND(AVG(air_travel_demand), 1)          AS air_travel_demand,
  ROUND(AVG(safety_sentiment), 3)           AS safety_sentiment,
  ROUND(AVG(blended_bearish_z), 2)          AS blended_bearish_z
FROM state_street_demo_catalog.fi_demo.gold_altdata_signal_daily
GROUP BY date_trunc('WEEK', date_key)
ORDER BY week_start
