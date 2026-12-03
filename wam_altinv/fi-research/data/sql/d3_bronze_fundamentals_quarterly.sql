-- ============================================================================
-- D3 · bronze_fundamentals_quarterly — quarterly credit fundamentals per issuer
-- (2023Q1..2026Q1, 13 quarters). BA leverage rises and covenant headroom
-- deteriorates MONOTONICALLY across the arc (door-plug -> fallen-angel ->
-- fresh escalation). Others: smooth, plausible, stable. covenant_headroom =
-- max_leverage_covenant - debt_to_ebitda (cushion; <0 = breached).
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.bronze_fundamentals_quarterly
COMMENT 'Quarterly credit fundamentals per issuer. BA covenant headroom deteriorates monotonically across the arc; covenant_headroom<0 indicates a leverage-covenant breach.'
AS
WITH quarters AS (
  SELECT * FROM VALUES
    (0,'2023Q1',DATE'2023-03-31'),(1,'2023Q2',DATE'2023-06-30'),(2,'2023Q3',DATE'2023-09-30'),(3,'2023Q4',DATE'2023-12-31'),
    (4,'2024Q1',DATE'2024-03-31'),(5,'2024Q2',DATE'2024-06-30'),(6,'2024Q3',DATE'2024-09-30'),(7,'2024Q4',DATE'2024-12-31'),
    (8,'2025Q1',DATE'2025-03-31'),(9,'2025Q2',DATE'2025-06-30'),(10,'2025Q3',DATE'2025-09-30'),(11,'2025Q4',DATE'2025-12-31'),
    (12,'2026Q1',DATE'2026-03-31')
  AS q(qidx, fiscal_quarter, period_end_date)
),
base AS (
  SELECT ticker, sector,
    CASE sector WHEN 'Financials' THEN 3.0 WHEN 'Industrials' THEN 2.6 WHEN 'TMT' THEN 1.8
                WHEN 'Energy' THEN 1.5 WHEN 'Utilities' THEN 4.2 ELSE 3.8 END AS d2e_base,
    pmod(abs(hash(ticker)), 628)/100.0 AS phase
  FROM {{ns}}.dim_issuer
)
SELECT
  b.ticker,
  q.fiscal_quarter,
  q.period_end_date,
  CASE WHEN b.ticker='BA'
       THEN ROUND(4.0 + 0.18*q.qidx, 2)
       ELSE ROUND(b.d2e_base + 0.30*sin(q.qidx/2.0 + b.phase), 2) END                         AS debt_to_ebitda,
  CASE WHEN b.ticker='BA'
       THEN ROUND(7.0 - 0.30*q.qidx, 2)
       ELSE ROUND(9.0 + 2.0*sin(q.qidx/2.0 + b.phase + 1.0), 2) END                            AS interest_coverage_ratio,
  CASE WHEN b.ticker='BA'
       THEN ROUND(6.0 - 0.55*q.qidx, 2)
       ELSE ROUND(12.0 + 4.0*sin(q.qidx/3.0 + b.phase), 2) END                                 AS fcf_margin_pct,
  CASE WHEN b.ticker='BA'
       THEN ROUND(8.0 - 0.40*q.qidx, 2)
       ELSE ROUND(5.0 + 3.0*sin(q.qidx/2.5 + b.phase + 2.0), 2) END                            AS rev_growth_yoy_pct,
  CASE WHEN b.ticker='BA' THEN 6.00 ELSE ROUND(b.d2e_base + 3.0, 2) END                        AS max_leverage_covenant,
  CASE WHEN b.ticker='BA'
       THEN ROUND(6.00 - (4.0 + 0.18*q.qidx), 2)
       ELSE ROUND((b.d2e_base + 3.0) - (b.d2e_base + 0.30*sin(q.qidx/2.0 + b.phase)), 2) END    AS covenant_headroom,
  true AS is_synthetic
FROM base b CROSS JOIN quarters q;

ALTER TABLE {{ns}}.bronze_fundamentals_quarterly ALTER COLUMN ticker COMMENT 'Issuer ticker — FK to dim_issuer.';
ALTER TABLE {{ns}}.bronze_fundamentals_quarterly ALTER COLUMN debt_to_ebitda COMMENT 'Gross leverage (net debt / EBITDA). BA rises monotonically across the arc.';
ALTER TABLE {{ns}}.bronze_fundamentals_quarterly ALTER COLUMN covenant_headroom COMMENT 'max_leverage_covenant - debt_to_ebitda. BA deteriorates monotonically; <0 = covenant breach.';
