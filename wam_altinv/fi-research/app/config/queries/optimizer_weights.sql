-- Position-level weights for a solution (base or variant). Boeing is actively
-- underweighted in base and excluded in the ESG-tightened variant.
-- @param solution_id STRING
SELECT solution_id, ticker, sector, tenor_years, target_weight_pct, benchmark_weight_pct,
       active_weight_pct, duration_contribution, is_ig, esg_composite
FROM state_street_demo_catalog.fi_demo.opt_solution WHERE solution_id = :solution_id
UNION ALL
SELECT solution_id, ticker, sector, tenor_years, target_weight_pct, benchmark_weight_pct,
       active_weight_pct, duration_contribution, is_ig, esg_composite
FROM state_street_demo_catalog.fi_demo.opt_solution_variant WHERE solution_id = :solution_id
ORDER BY active_weight_pct DESC
