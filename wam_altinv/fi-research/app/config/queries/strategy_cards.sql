-- S2 surveillance: the 5 monitored FI strategy sleeves with RAG status on DEMO_AS_OF.
-- RED first. The grid renders these 5 + an "Add strategy" card for a symmetric 2×3
-- (Private Credit Income is excluded from the surveillance view — it is realism filler
-- for the holdings book, not one of the monitored sleeves).
-- Within RED, the non-Boeing (duration-band) sleeve sorts first so it is the default
-- open workspace — the demo opens on the duration breach, then clicks into Boeing.
SELECT m.strategy_id, s.strategy_name, s.strategy_type, s.holds_boeing,
       m.aum_musd, m.duration_yrs, m.duration_vs_bench_yrs, m.tracking_error_bps,
       m.esg_drift, m.rag_status
FROM state_street_demo_catalog.fi_demo.strategy_metrics_daily m
JOIN state_street_demo_catalog.fi_demo.dim_strategy s USING (strategy_id)
WHERE m.date_key = DATE '2026-06-03'
  AND m.strategy_id <> 'STRAT_PC'
ORDER BY CASE m.rag_status WHEN 'RED' THEN 0 WHEN 'AMBER' THEN 1 ELSE 2 END,
         CASE WHEN m.rag_status = 'RED' AND s.holds_boeing THEN 1 ELSE 0 END,
         m.aum_musd DESC
