-- S2 Boeing breach context: BA option-adjusted credit spread (OAS) trajectory — the
-- market's read on the deterioration that ends in the IG→HY downgrade. Primary chart
-- for the credit-breach workspace (mirrors the duration drift chart).
SELECT date_key, oas_bps
FROM state_street_demo_catalog.fi_demo.silver_issuer_spread_daily
WHERE ticker = 'BA'
ORDER BY date_key
