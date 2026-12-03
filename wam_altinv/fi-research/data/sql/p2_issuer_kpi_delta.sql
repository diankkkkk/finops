-- ============================================================================
-- P2 (Master Plan 2.0) · gold_issuer_kpi_delta — the "Document Delta" KPI table
-- for Screen 1 (Research Accelerator), mirroring the Goldman/FSK Document-Delta
-- deep-dive, recast for Boeing. Prior-vs-current-vs-Δ per KPI, in two blocks:
--   FINANCIALS      — sourced from bronze_fundamentals_quarterly (REAL, reconciles
--                     with the credit arc the rest of the demo tells).
--   AEROSPACE_HEALTH — engineered Boeing-specific operating metrics (deliveries,
--                     backlog, undelivered inventory, covenant headroom). Directionally
--                     consistent with the arc (all deteriorating into 2026Q1).
-- Comparison is YoY: 2025Q1 → 2026Q1 (how a credit analyst frames deterioration;
-- also makes the single-quarter monotonic slope read dramatically).
-- delta_label / severity are value-kind aware so % / pp / x / count all display sanely.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.gold_issuer_kpi_delta
COMMENT 'Document-Delta KPI table (Screen 1): per-issuer prior(2025Q1)/current(2026Q1)/Δ across a FINANCIALS block (from bronze_fundamentals_quarterly) and an engineered AEROSPACE_HEALTH block (BA). higher_is_better + value_kind drive severity colouring. BA deteriorates across every row.'
AS
WITH f AS (
  SELECT ticker, fiscal_quarter,
         debt_to_ebitda, interest_coverage_ratio, fcf_margin_pct,
         rev_growth_yoy_pct, covenant_headroom
  FROM {{ns}}.bronze_fundamentals_quarterly
  WHERE fiscal_quarter IN ('2025Q1','2026Q1')
),
piv AS (
  SELECT ticker,
    MAX(CASE WHEN fiscal_quarter='2025Q1' THEN debt_to_ebitda END)          AS d2e_p,
    MAX(CASE WHEN fiscal_quarter='2026Q1' THEN debt_to_ebitda END)          AS d2e_c,
    MAX(CASE WHEN fiscal_quarter='2025Q1' THEN interest_coverage_ratio END) AS icr_p,
    MAX(CASE WHEN fiscal_quarter='2026Q1' THEN interest_coverage_ratio END) AS icr_c,
    MAX(CASE WHEN fiscal_quarter='2025Q1' THEN fcf_margin_pct END)          AS fcf_p,
    MAX(CASE WHEN fiscal_quarter='2026Q1' THEN fcf_margin_pct END)          AS fcf_c,
    MAX(CASE WHEN fiscal_quarter='2025Q1' THEN rev_growth_yoy_pct END)      AS rev_p,
    MAX(CASE WHEN fiscal_quarter='2026Q1' THEN rev_growth_yoy_pct END)      AS rev_c,
    MAX(CASE WHEN fiscal_quarter='2025Q1' THEN covenant_headroom END)       AS cov_p,
    MAX(CASE WHEN fiscal_quarter='2026Q1' THEN covenant_headroom END)       AS cov_c
  FROM f GROUP BY ticker
),
-- FINANCIALS block (all issuers) — unpivoted into one row per KPI.
fin AS (
  SELECT ticker, 'FINANCIALS' AS block, 'Net Debt / EBITDA' AS kpi_label, 'x' AS value_kind,
         d2e_p AS value_prior, d2e_c AS value_current, false AS higher_is_better, 1 AS sort_order FROM piv
  UNION ALL SELECT ticker,'FINANCIALS','Interest Coverage','x', icr_p, icr_c, true, 2 FROM piv
  UNION ALL SELECT ticker,'FINANCIALS','FCF Margin','pct', fcf_p, fcf_c, true, 3 FROM piv
  UNION ALL SELECT ticker,'FINANCIALS','Revenue Growth (YoY)','pct', rev_p, rev_c, true, 4 FROM piv
),
-- AEROSPACE_HEALTH block — BA only. Covenant headroom is REAL (from fundamentals);
-- deliveries / backlog / undelivered inventory are engineered, directionally consistent.
aero AS (
  SELECT 'BA' AS ticker, 'AEROSPACE_HEALTH' AS block, k.kpi_label, k.value_kind,
         k.value_prior, k.value_current, k.higher_is_better, k.sort_order
  FROM (
    SELECT 'Covenant Headroom' AS kpi_label, 'x_abs' AS value_kind,
           p.cov_p AS value_prior, p.cov_c AS value_current, true AS higher_is_better, 5 AS sort_order
    FROM piv p WHERE p.ticker='BA'
    UNION ALL SELECT 'Commercial Deliveries (/qtr)','count', 130, 92, true, 6
    UNION ALL SELECT 'Order Backlog','usd_b', 540, 519, true, 7
    UNION ALL SELECT 'Undelivered 737 Inventory','count', 95, 138, false, 8
  ) k
),
all_kpis AS (SELECT * FROM fin UNION ALL SELECT * FROM aero),
calc AS (
  SELECT *,
    ROUND(value_current - value_prior, 2) AS delta_abs,
    ROUND((value_current - value_prior) / nullif(abs(value_prior),0) * 100, 1) AS pct_change
  FROM all_kpis
)
SELECT
  ticker, block, kpi_label, value_kind, sort_order, higher_is_better,
  ROUND(value_prior, 2)   AS value_prior,
  ROUND(value_current, 2) AS value_current,
  delta_abs,
  pct_change,
  '2025Q1' AS period_prior, '2026Q1' AS period_current,
  -- value-kind-aware Δ label
  concat(
    CASE WHEN delta_abs >= 0 THEN '+' ELSE '-' END,
    CASE value_kind
      WHEN 'pct'   THEN concat(format_number(abs(delta_abs),1), 'pp')
      WHEN 'x_abs' THEN concat(format_number(abs(delta_abs),2), 'x')
      ELSE concat(format_number(abs(pct_change),1), '%')
    END
  ) AS delta_label,
  -- direction + severity (favourable vs unfavourable, value-kind-aware magnitude)
  CASE WHEN value_current > value_prior THEN 'up'
       WHEN value_current < value_prior THEN 'down' ELSE 'flat' END AS direction,
  CASE
    WHEN value_kind='x_abs' AND value_current < 0 THEN 'bad'   -- covenant breach
    WHEN abs(delta_abs) < 0.001 THEN 'neutral'
    WHEN (higher_is_better AND delta_abs > 0) OR (NOT higher_is_better AND delta_abs < 0) THEN 'good'
    WHEN (CASE value_kind WHEN 'pct' THEN abs(delta_abs)
                          WHEN 'x_abs' THEN abs(delta_abs)
                          ELSE abs(pct_change) END)
         >= (CASE value_kind WHEN 'pct' THEN 2.0 WHEN 'x_abs' THEN 0.3 ELSE 20.0 END) THEN 'bad'
    ELSE 'warn'
  END AS severity
FROM calc;

ALTER TABLE {{ns}}.gold_issuer_kpi_delta ALTER COLUMN ticker COMMENT 'Issuer ticker — FK to dim_issuer.';
ALTER TABLE {{ns}}.gold_issuer_kpi_delta ALTER COLUMN block COMMENT 'FINANCIALS (from fundamentals) or AEROSPACE_HEALTH (BA operating metrics).';
ALTER TABLE {{ns}}.gold_issuer_kpi_delta ALTER COLUMN value_kind COMMENT 'x | pct (percentage points) | x_abs (absolute x change) | count | usd_b — drives Δ display + severity thresholds.';
ALTER TABLE {{ns}}.gold_issuer_kpi_delta ALTER COLUMN severity COMMENT 'good | warn | bad | neutral — colour for the Δ cell. bad on covenant breach (headroom<0) or a large unfavourable move.';
