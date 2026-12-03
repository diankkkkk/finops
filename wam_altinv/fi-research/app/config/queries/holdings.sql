-- S1 Document Delta — Holdings sidebar list. One row per watchlist issuer with
-- sector + rating tags and an alert flag (deteriorating credit). Ranked by conviction.
SELECT
  wl.conviction_rank,
  wl.ticker,
  wl.issuer_name,
  wl.sector,
  wl.credit_rating,
  wl.covenant_zscore,
  CASE WHEN wl.covenant_zscore < 0 THEN true ELSE false END AS is_flagged
FROM state_street_demo_catalog.fi_demo.gold_daily_watchlist wl
WHERE wl.date_key = DATE '2026-06-03'
ORDER BY wl.conviction_rank
