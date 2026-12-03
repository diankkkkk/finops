-- S4 Boeing rebalancing — the 3 comparable options (hedge / peer rotation / quality).
-- talking_points joined with a sentinel (sentences contain commas) — app splits on ' ||| '.
SELECT option_id, option_name, objective, structure,
       array_join(talking_points, ' ||| ') AS talking_points,
       is_solved, is_recommended,
       ba_weight_before, ba_weight_after, single_name_conc_after_pct, te_bps,
       var_reduction_pct, avg_rating_after, idiosyncratic_risk, turnover_pct
FROM state_street_demo_catalog.fi_demo.gold_rebalance_options
ORDER BY option_id
