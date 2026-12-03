-- Sector allocation (target vs benchmark vs active) for a solution.
-- @param solution_id STRING
WITH s AS (
  SELECT sector, target_weight_pct, benchmark_weight_pct, active_weight_pct
  FROM state_street_demo_catalog.fi_demo.opt_solution WHERE solution_id = :solution_id
  UNION ALL
  SELECT sector, target_weight_pct, benchmark_weight_pct, active_weight_pct
  FROM state_street_demo_catalog.fi_demo.opt_solution_variant WHERE solution_id = :solution_id
)
SELECT sector,
       ROUND(SUM(target_weight_pct), 2) AS target_pct,
       ROUND(SUM(benchmark_weight_pct), 2) AS benchmark_pct,
       ROUND(SUM(active_weight_pct), 2) AS active_pct
FROM s GROUP BY sector ORDER BY active_pct DESC
