-- S1 Document Delta — Management-Tone panel for an issuer (doc-type tabs ×
-- Prepared Remarks / Q&A / Overall sentiment split + narrative + deteriorating delta).
-- @param ticker STRING
SELECT ticker, doc_type, doc_order, section, section_order, section_label,
       pct_positive, pct_neutral, pct_negative, tone_label, delta_label,
       delta_summary, narrative, as_of_period
FROM state_street_demo_catalog.fi_demo.gold_mgmt_tone_breakdown
WHERE ticker = :ticker
ORDER BY doc_order, section_order
