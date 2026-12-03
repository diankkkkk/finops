-- S1 Document Delta — KPI prior/current/Δ table for an issuer (FINANCIALS +
-- AEROSPACE_HEALTH blocks). value_kind + severity drive the Δ cell display/colour.
-- @param ticker STRING
SELECT ticker, block, kpi_label, value_kind, sort_order, higher_is_better,
       value_prior, value_current, delta_abs, pct_change,
       period_prior, period_current, delta_label, direction, severity
FROM state_street_demo_catalog.fi_demo.gold_issuer_kpi_delta
WHERE ticker = :ticker
ORDER BY sort_order
