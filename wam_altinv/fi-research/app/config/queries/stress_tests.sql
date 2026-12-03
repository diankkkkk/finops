-- Validate step: 3 stress scenarios with return attribution; worst case flagged.
SELECT scenario, description, portfolio_return_pct, benchmark_return_pct,
       relative_return_pct, rates_attribution_pct, spread_attribution_pct, is_worst_case
FROM state_street_demo_catalog.fi_demo.opt_stress_tests
ORDER BY relative_return_pct
