-- Factor-model R^2 by sector: baseline vs with-AltSig. Lift concentrates in
-- Industrials (where the Boeing credit event lives); ~0 elsewhere.
SELECT sector, r2_baseline, r2_altsig, r2_lift
FROM state_street_demo_catalog.fi_demo.gold_factor_model_lift_by_sector
ORDER BY r2_lift DESC
