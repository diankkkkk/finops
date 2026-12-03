-- S4 optimizer summary: base vs ESG-tightened variant (name count, TE, turnover).
SELECT solution_id, name_count, te_bps, turnover_pct, esg_weighted, all_constraints_ok
FROM state_street_demo_catalog.fi_demo.opt_summary
ORDER BY solution_id
