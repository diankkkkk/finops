-- Practice-grain portfolio roll-up for the Delivery-VP persona. One row per
-- practice: revenue, revenue-weighted blended margin + delta to the contract
-- target, ARR at renewal risk, engagement + scope-creep counts, and the
-- delivery pyramid. Everything is computed in gold_practice_rollup from
-- engagements + contracts + analyst skill mix — no scripted figures.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT
  p.practice,
  p.accounts,
  p.revenue_usd,
  p.delivered_cost_usd,
  p.blended_margin_pct,
  p.margin_target_pct,
  p.margin_delta_pct,
  p.q1_margin_pct,
  p.q3_margin_pct,
  p.margin_delta_bps_vs_q1,
  p.engagements,
  p.fixed_fee_engagements,
  p.avg_scope_creep_pct,
  p.accounts_at_risk,
  p.arr_at_risk_usd,
  p.practice_arr_usd,
  p.junior, p.mid, p.senior,
  p.pyramid_ratio,
  p.baseline_quarter,
  p.current_quarter
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_practice_rollup') p
ORDER BY p.blended_margin_pct DESC
