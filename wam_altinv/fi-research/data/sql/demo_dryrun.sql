-- ============================================================================
-- D11 · demo_dryrun.sql — walk the happy path table-by-table in screen order
-- (S1→S2→S3→S4) returning the exact hero rows each screen displays. Eyeball
-- that the Boeing narrative reads coherently end-to-end. Not PASS/FAIL — visual.
-- ============================================================================

-- S1 · Research Accelerator — Boeing is the #1 ranked credit ------------------
SELECT 'S1 watchlist' panel, conviction_rank, ticker, issuer_name, credit_rating, round(oas_bps) oas, round(conviction_score,2) conviction
FROM {{ns}}.gold_daily_watchlist WHERE date_key=DATE'{{demo_as_of}}' AND conviction_rank<=5 ORDER BY conviction_rank;

SELECT 'S1 briefing lead' panel, section_title, lead_ticker, body_md
FROM {{ns}}.app_morning_briefings WHERE section_order=1;

SELECT 'S1 BA signals' panel, doc_type, filed_date, mgmt_tone_score, covenant_zscore
FROM {{ns}}.silver_extracted_sentiment WHERE ticker='BA' ORDER BY filed_date DESC LIMIT 3;

-- S2 · Strategy Sentinel — the IG-only breach + escalation --------------------
SELECT 'S2 strategy RAG' panel, strategy_id, rag_status, round(tracking_error_bps) te, duration_vs_bench_yrs
FROM {{ns}}.strategy_metrics_daily WHERE date_key=DATE'{{demo_as_of}}' ORDER BY rag_status DESC;

SELECT 'S2 breach' panel, strategy_id, constraint_type, breach_ts, driver_ticker, driver_positions, driver_weight_pct, severity
FROM {{ns}}.gold_strategy_drift WHERE breach_flag;

SELECT 'S2 escalation memo' panel, memo_id, breached_constraint, recommended_action, lineage_ref
FROM {{ns}}.escalation_memos WHERE ticker='BA';

-- S3 · Alternative Signal Engine — factor lift + recommended experiment -------
SELECT 'S3 factor metrics' panel, model_variant, r2, rmse FROM {{ns}}.gold_factor_model_metrics ORDER BY model_variant;

SELECT 'S3 recommended exp' panel, run_id, universe, lookback_days, objective, nlp_signals, sharpe, turnover_pct
FROM {{ns}}.gold_experiment_runs WHERE is_recommended;

SELECT 'S3 alert lead time' panel, case_id, event_type, lead_time_days, pct_move_captured
FROM {{ns}}.gold_case_study_timeline ORDER BY start_date;

-- S4 · Portfolio Construction — solution, BA managed down, stress -------------
SELECT 'S4 opt summary' panel, solution_id, name_count, te_bps, esg_weighted, all_constraints_ok FROM {{ns}}.opt_summary ORDER BY solution_id;

SELECT 'S4 BA managed down' panel, bond_id, target_weight_pct, benchmark_weight_pct, active_weight_pct
FROM {{ns}}.opt_solution WHERE ticker='BA';

SELECT 'S4 stress' panel, scenario, relative_return_pct, is_worst_case FROM {{ns}}.opt_stress_tests ORDER BY relative_return_pct;
