-- Constrain step: governed inputs pulled from Unity Catalog (with lineage).
SELECT 'esg_scores_v3' AS source, 'Certified ESG scores' AS label, COUNT(*) AS n,
       MAX(CASE WHEN is_certified THEN 1 ELSE 0 END) AS certified
FROM state_street_demo_catalog.fi_demo.esg_scores_v3
UNION ALL
SELECT 'client_ips_table', 'Client IPS rules', COUNT(*), 0
FROM state_street_demo_catalog.fi_demo.client_ips_table
UNION ALL
SELECT 'live_holdings', 'Current holdings', COUNT(*),
       MAX(CASE WHEN is_certified THEN 1 ELSE 0 END)
FROM state_street_demo_catalog.fi_demo.live_holdings
