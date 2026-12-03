# Data Consistency & Completeness Plan (data generation + pipeline)

Goal: every number in the app comes from a computed column, every metric has ONE
definition used everywhere, and the raw data contains everything needed for the
UI to go fully dynamic. The UI work comes after this plan is done.

> **Status (data phase complete):** generator, silver, gold, findings, metric view, Genie and supervisor are all computed — no story literals. Validation: `python data_generation/run_validate.py` → 31/31 pass. Contract: `specifications/app/04_DATA_CONTRACT.md`. Remaining: UI phase (vpData.ts, KPI labels, `client_weekly.sql` / `vertical_weekly.sql` still use `current_date()`), then redeploy.

## Phase 0 — Metric contract (decide once, apply everywhere)

| Metric | Definition | Window |
|---|---|---|
| FCR % | resolved AND fcr_flag / resolved (open incidents excluded from both sides) | same window on both sides |
| Handoffs / incident | SUM(handoff_count) / COUNT(*) | same window |
| Cohort | non-affected clients, same practice + same category set (payments) | same window as the affected side |
| Current window | trailing 28 days | — |
| Prior window | days 29–56 (for ▲/▼ deltas) | — |
| Baseline | pre-wave weeks (wave start minus 10 weeks) | — |
| Rates | pooled (sum/sum), never an average of per-client percentages | — |
| Mistriage | silver rule: payments incident, first queue Tier 1, ≥3 handoffs | — |
| Breach window | days until the contract-level SLA attainment drops below target at the current run rate (computed, not a literal) | — |
| Health status | computed from metrics vs contract targets (not the seeded `role`) | trailing 30 days |

The metric view `mv_service`, the Genie instructions, the scorecard, the findings and the dashboard all use these definitions.

## Phase 1 — Generator fixes (`data_generation/generate_data.py`)

1. **FCR decoupled from handoffs.** P(FCR) depends on intake correctness, priority and handoffs, plus noise. Target: cohort ~65%, affected clients in the wave ~56% (−8 to −10 pts). Set `fcr_flag` only on resolved incidents.
2. **Volume vs wave.** Confirm the story: volume is flat and handoffs/backlog spike. Model the backlog wave through MTTR growth, so that open backlog peaks about 3 weeks ago at roughly 3× normal.
3. **Story targets tuned to the README, or the README to the data:** handoffs (affected ≈ 2.8–3.1 vs cohort ≈ 1.4–1.6), credits ≈ $650K, Sterling Mutual ≈ 1.2.
4. **New client attributes:**
   - `intake_design` (single-stage / two-stage);
   - `queue_count`;
   - `kb_coverage_pct`;
   - `auto_resolve_target`.

   These feed the Benchmarking tiles. Add incident-level flags `kb_article_used` and `auto_resolved` so the rates are computed, not seeded.
5. **Analysts:**
   - explicit `seniority` (junior/mid/senior/architect);
   - `account_assignment`, so an analyst can serve several accounts (for "38% of senior architects on 3 accounts");
   - a weekly `analyst_utilization_weekly` history (for the "▲ 7 pts" delta).

   The over-utilized pair must sit on the client the FND-02 story names.
6. **Quarterly economics.** Add `engagement_quarterly` (FY26 Q1–Q3 revenue, delivered cost, effort hours). This enables margin deltas (bps vs Q1), scope-creep $ and annualized margin leak.
7. **ARR history.** Add `arr_quarterly` per client (starting ARR, expansion, contraction, churn) to compute NRR and the "ARR at renewal risk" deltas.
8. **SLA breach clock.** Replace the forced Meridian override with natural data, so the breach window is derived from contract SLA attainment.
9. **Shift coverage.** Generate incidents by hour plus specialist shift rosters, so "14:00–22:00 coverage gap" and "specialists with >20 pts SLA headroom" (Path B) are computable.
10. **Contracts.** Keep the full P1–P4 credit schedule in silver. `gold_sla_exposure` currently multiplies the P2 rate; fix that.

## Phase 2 — Pipeline fixes (`pipeline/transformations/*.sql`)

1. **Silver:**
   - carry `credit_p1..p4`, the new client/analyst attributes and the new datasets;
   - read `clients` once as `silver_client`, not `read_files` inside gold.
2. **Shared FCR/handoff logic.** Use the Phase-0 definitions in `gold_client_scorecard`, `gold_cohort_benchmark` (fix the partial-week 91.8% FCR), `gold_signal_*` and `mv_service`.
3. **Computed instead of literal:**
   - `breach_window_days`;
   - `escalating_weeks` (consecutive weeks the affected handoff rate exceeds cohort + threshold);
   - `health_status`;
   - FND-02 `fcr_delta`;
   - FND-03's benchmark client (pick by lowest handoffs, not `'Sterling Mutual'`);
   - CLT-01/02/03 lookups in remediation paths (use the affected set).
4. **New fact columns on `gold_findings_facts`:**
   - `mistriage_pct`;
   - `handoff_excess_pct`;
   - `handoff_growth_from_mistriage_pct` (the "71%");
   - `top_categories`;
   - `benchmark_client`, `benchmark_hpi`, `benchmark_fcr_pct`;
   - `cohort_fcr_pct`, `aff_fcr_pct`;
   - `over_utilized_analysts`, `analysts`, `avg_util`, `avg_csat`, `csat_delta`;
   - `open_breach_count`;
   - `volume_change_pct`.

   The `evidence` text and the remediation paths are built only from these.
5. **Expected impact** becomes a formula: benchmark gap × adoption share, stored as `expected_fcr_gain_low/high` and `expected_backlog_change_pct`.
6. **New gold tables:**
   - `gold_kpi_trend` (weekly portfolio + client KPIs, current vs prior; feeds the KPI-tile deltas);
   - `gold_client_ops_profile` (queues, KB %, auto-resolve %, intake design);
   - `gold_practice_quarterly` plus a VP KPI view (blended margin, bps deltas, NRR, ARR at risk with delta and account count, senior utilization, pyramid);
   - `gold_vp_findings_facts` (scope-creep margin leak, senior concentration, pyramid portability).
7. **Validation expectations** (SDP `EXPECT`) on ranges and on reconciliation. Example: the scorecard FCR for the affected clients must equal the findings FCR when computed on the same window.

## Phase 3 — Validation gate (before any UI work)

- A SQL check script (`data_generation/validate.sql`) asserts:
  - story ranges: FCR delta in [−12, −6]; affected handoffs in [2.6, 3.2]; cohort in [1.3, 1.6]; credits within $600–700K; breach window > 0;
  - cross-table reconciliation: scorecard vs findings vs `mv_service` vs `gold_kpi_trend`, same number for the same definition and window.
- A **label → column map** (`specifications/app/04_DATA_CONTRACT.md`) lists every UI value with its table.column. Any label without a column is either backed by data or dropped.
- Then:
  - restart the app so Lakebase re-syncs;
  - update the Genie instructions (`build_genie.py` still says 1.6 / 68.4%);
  - update the supervisor prompt;
  - check the dashboard;
  - update the README Key Numbers from the actual computed values.

## Rollout

1. Regenerate the raw data.
2. Run a full pipeline refresh.
3. Run the validation script.
4. Restart the preview app, then redeploy.

Resource IDs stay unchanged (same pipeline, tables, Genie space, dashboard).
