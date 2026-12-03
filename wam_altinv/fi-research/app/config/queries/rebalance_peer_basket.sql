-- S4 Option 2 (peer rotation) live weights — the A&D/industrial basket replacing BA's 2.50%.
SELECT ticker, display_name, sector, credit_rating, esg_composite, weight_pct, factor_match, sort_order
FROM state_street_demo_catalog.fi_demo.gold_rebalance_peer_basket
ORDER BY sort_order
