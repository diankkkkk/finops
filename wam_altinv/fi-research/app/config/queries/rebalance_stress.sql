-- S4 Option 2 stress: peer-rotation book vs current BA-held book across 3 scenarios.
SELECT scenario, description, ba_held_relative_pct, peer_rotation_relative_pct,
       improvement_pp, is_worst_case
FROM state_street_demo_catalog.fi_demo.gold_rebalance_stress
ORDER BY is_worst_case DESC, scenario
