-- Per-feature AltSig contribution for Boeing (bps, summed across the arc).
-- Stacked as rows for a bar chart.
SELECT 'Covenant z-score' AS feature, ROUND(SUM(attr_covenant_bps), 1) AS contribution_bps
  FROM state_street_demo_catalog.fi_demo.gold_altsig_attribution_daily WHERE ticker = 'BA'
UNION ALL
SELECT 'Management tone', ROUND(SUM(attr_tone_bps), 1)
  FROM state_street_demo_catalog.fi_demo.gold_altsig_attribution_daily WHERE ticker = 'BA'
UNION ALL
SELECT 'OAS momentum', ROUND(SUM(attr_momentum_bps), 1)
  FROM state_street_demo_catalog.fi_demo.gold_altsig_attribution_daily WHERE ticker = 'BA'
UNION ALL
SELECT 'Cross-source agreement', ROUND(SUM(attr_xsource_bps), 1)
  FROM state_street_demo_catalog.fi_demo.gold_altsig_attribution_daily WHERE ticker = 'BA'
