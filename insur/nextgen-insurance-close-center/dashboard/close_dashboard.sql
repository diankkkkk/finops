-- Databricks notebook source
-- ============================================================
-- NextGen Life Insurance Co. — Financial Close Dashboard
-- Databricks SQL — Q1 2026
-- Import these queries as tiles in a Databricks SQL Dashboard
-- ============================================================
-- Brand: #FF3621 (DB red), #1B2133 (dark), DM Sans
-- Dashboard name: "NextGen Life — Q1 2026 Close Dashboard"
-- ============================================================


-- ┌─────────────────────────────────────────────────────────────┐
-- │  TILE 1: Close Cycle Tracker                                │
-- │  Type: Counter / Big Number                                 │
-- │  Shows Day X of 15 (legacy) vs Day X of 7 (Databricks)     │
-- └─────────────────────────────────────────────────────────────┘

-- Tile 1a: Current Close Day
SELECT
  current_close_day                          AS `Current Close Day`,
  target_close_days                          AS `Target (Days)`,
  legacy_close_days                          AS `Legacy Baseline (Days)`,
  projected_close_day                        AS `Projected Close Day`,
  days_saved                                 AS `Days Saved vs. Legacy`,
  ai_resolution_rate_pct                     AS `AI Resolution Rate (%)`,
  CASE WHEN on_track THEN 'ON TRACK ✓' ELSE 'AT RISK ⚠' END  AS `Close Status`,
  period                                     AS `Period`
FROM the-premiums_catalog.close_demo.gold_close_summary
ORDER BY as_of_ts DESC
LIMIT 1;


-- Tile 1b: Close Cycle Progress (for gauge / bar chart)
SELECT
  'Current'  AS metric, current_close_day    AS day_value FROM the-premiums_catalog.close_demo.gold_close_summary ORDER BY as_of_ts DESC LIMIT 1
UNION ALL
SELECT 'Target',   target_close_days         AS day_value FROM the-premiums_catalog.close_demo.gold_close_summary ORDER BY as_of_ts DESC LIMIT 1
UNION ALL
SELECT 'Legacy',   legacy_close_days         AS day_value FROM the-premiums_catalog.close_demo.gold_close_summary ORDER BY as_of_ts DESC LIMIT 1;


-- ┌─────────────────────────────────────────────────────────────┐
-- │  TILE 2: Workstream Health — Traffic Light                  │
-- │  Type: Table with conditional formatting                    │
-- └─────────────────────────────────────────────────────────────┘

SELECT
  workstream                                                          AS `Workstream`,
  CASE status
    WHEN 'COMPLETE'    THEN '🟢 Complete'
    WHEN 'IN_PROGRESS' THEN '🟡 In Progress'
    WHEN 'AT_RISK'     THEN '🔴 At Risk'
    WHEN 'NOT_STARTED' THEN '⚫ Not Started'
    ELSE status
  END                                                                  AS `Status`,
  day_target                                                           AS `Day Target`,
  day_actual                                                           AS `Day Actual`,
  day_actual - day_target                                              AS `Variance (Days)`,
  COALESCE(blocker, '—')                                               AS `Blocker`,
  CASE
    WHEN status = 'COMPLETE'                  THEN 0
    WHEN status = 'IN_PROGRESS' AND day_actual <= day_target THEN 1
    WHEN status = 'AT_RISK'                   THEN 2
    WHEN status = 'NOT_STARTED'               THEN 3
    ELSE 4
  END                                                                  AS `sort_order`
FROM the-premiums_catalog.close_demo.close_status
ORDER BY sort_order, day_target;


-- ┌─────────────────────────────────────────────────────────────┐
-- │  TILE 3: Recon Breaks — Count, $ Exposure, AI Resolution    │
-- │  Type: Bar chart + summary counters                         │
-- └─────────────────────────────────────────────────────────────┘

-- Tile 3a: Breaks by domain and type
SELECT
  domain                                              AS `Domain`,
  break_type                                          AS `Break Type`,
  break_count                                         AS `Break Count`,
  ROUND(total_amount, 0)                              AS `Total Amount ($)`,
  ROUND(auto_resolved_amount, 0)                      AS `AI Resolved ($)`,
  ROUND(human_review_amount, 0)                       AS `Needs Human Review ($)`,
  COALESCE(resolution_rate_pct, 0)                    AS `AI Resolution Rate (%)`,
  period                                              AS `Period`
FROM the-premiums_catalog.close_demo.gold_recon_breaks_by_type
ORDER BY total_amount DESC;

-- Tile 3b: Break detail with root cause (for tooltip / expandable)
SELECT
  break_id                                            AS `Break ID`,
  break_type                                          AS `Type`,
  source_reference                                    AS `Source`,
  item_reference                                      AS `Item`,
  ROUND(amount, 2)                                    AS `Amount ($)`,
  status                                              AS `Status`,
  identified_date                                     AS `Identified`,
  LEFT(root_cause_draft, 200)                         AS `Root Cause (Summary)`
FROM the-premiums_catalog.close_demo.recon_breaks
ORDER BY amount DESC;


-- ┌─────────────────────────────────────────────────────────────┐
-- │  TILE 4: LDTI CSM Roll-Forward Waterfall                    │
-- │  Type: Waterfall / stacked bar by product                   │
-- └─────────────────────────────────────────────────────────────┘

-- Tile 4a: Waterfall components by product (for chart)
SELECT
  product_type                                        AS `Product`,
  ROUND(opening_csm / 1e6, 2)                         AS `Opening CSM ($M)`,
  ROUND(new_business / 1e6, 2)                        AS `New Business ($M)`,
  ROUND(csm_release / 1e6, 2)                         AS `CSM Release ($M)`,
  ROUND(experience_adj / 1e6, 2)                      AS `Experience Adj ($M)`,
  ROUND(assumption_changes / 1e6, 2)                  AS `Assumption Changes ($M)`,
  ROUND(oci_adjustment / 1e6, 2)                      AS `OCI Rate Adj ($M)`,
  ROUND(fx_oci / 1e6, 2)                              AS `FX / Other OCI ($M)`,
  ROUND(closing_csm / 1e6, 2)                         AS `Closing CSM ($M)`,
  cohort_count                                        AS `Cohort Count`,
  period                                              AS `Period`
FROM the-premiums_catalog.close_demo.gold_csm_waterfall
ORDER BY closing_csm DESC;

-- Tile 4b: Total CSM summary
SELECT
  SUM(opening_csm)          AS `Total Opening CSM ($)`,
  SUM(new_business)         AS `Total New Business ($)`,
  SUM(csm_release)          AS `Total CSM Release ($)`,
  SUM(assumption_changes)   AS `Total Assumption Changes ($)`,
  SUM(closing_csm)          AS `Total Closing CSM ($)`,
  SUM(closing_csm) - SUM(opening_csm)   AS `Net CSM Change ($)`,
  SUM(cohort_count)         AS `Total Cohorts`
FROM the-premiums_catalog.close_demo.gold_csm_waterfall;


-- ┌─────────────────────────────────────────────────────────────┐
-- │  TILE 5: AI Resolution Rate                                 │
-- │  Type: Donut / counter showing % auto-resolved by agent     │
-- └─────────────────────────────────────────────────────────────┘

-- Tile 5a: AI vs. Human resolution breakdown
SELECT
  'AI Auto-Resolved'    AS resolution_type,
  auto_resolved_count   AS break_count,
  ROUND(auto_resolved_count * 100.0 / total_break_count, 1) AS pct_of_total
FROM the-premiums_catalog.close_demo.gold_close_summary
ORDER BY as_of_ts DESC LIMIT 1
UNION ALL
SELECT
  'Human Review Required',
  human_review_count,
  ROUND(human_review_count * 100.0 / total_break_count, 1)
FROM the-premiums_catalog.close_demo.gold_close_summary
ORDER BY as_of_ts DESC LIMIT 1;

-- Tile 5b: Reinsurance variance by treaty (for CFO drill-through)
SELECT
  ceded_treaty_id                                     AS `Treaty`,
  ROUND(total_ceded, 0)                               AS `Total Ceded ($)`,
  ROUND(total_settled, 0)                             AS `Total Settled ($)`,
  ROUND(net_variance, 0)                              AS `Net Variance ($)`,
  break_count                                         AS `Breaks`,
  ROUND(treaty_mismatch_amt, 0)                       AS `Treaty Mismatch ($)`,
  ROUND(timing_diff_amt, 0)                           AS `Timing Difference ($)`,
  CAST(variance_pct AS STRING) || '%'                 AS `Variance %`,
  period                                              AS `Period`
FROM the-premiums_catalog.close_demo.gold_reinsurance_variance_by_treaty
WHERE ceded_treaty_id IS NOT NULL
ORDER BY ABS(net_variance) DESC;


-- ┌─────────────────────────────────────────────────────────────┐
-- │  SUPPLEMENTAL: Day-over-Day Close Progress (time series)    │
-- │  Use if running demo across multiple days / snapshots       │
-- └─────────────────────────────────────────────────────────────┘

SELECT
  snapshot_ts                                         AS `Snapshot Time`,
  current_day                                         AS `Close Day`,
  open_break_count                                    AS `Open Breaks`,
  ROUND(open_break_amount, 0)                         AS `Open Break Amount ($)`,
  auto_resolved_count                                 AS `AI Resolved`,
  projected_close_day                                 AS `Projected Close Day`,
  CASE WHEN on_track THEN 'On Track' ELSE 'At Risk' END AS `Status`
FROM the-premiums_catalog.close_demo.orchestration_snapshot
ORDER BY snapshot_ts;
