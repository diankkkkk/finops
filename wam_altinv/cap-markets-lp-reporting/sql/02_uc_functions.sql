-- Phase 2: governed metric functions.
-- CLAUDE.md rule 3: ONE implementation. Genie, the agents, and the app all call
-- these. lib/metrics.py owns the Python side (generation); these own the SQL side
-- (query time). Check UC-PARITY in validate.py asserts they agree.
--
-- {{SCHEMA}} is substituted from config/demo_config.py -- never hard-code it.

-- ---------------------------------------------------------------- ratios
CREATE OR REPLACE FUNCTION {{SCHEMA}}.fn_dpi(contributed DOUBLE, distributed DOUBLE)
RETURNS DOUBLE
COMMENT 'Distributions to Paid-In. NULL when contributed is zero.'
RETURN CASE WHEN contributed IS NULL OR contributed = 0 THEN NULL
            ELSE distributed / contributed END;

CREATE OR REPLACE FUNCTION {{SCHEMA}}.fn_rvpi(contributed DOUBLE, nav DOUBLE)
RETURNS DOUBLE
COMMENT 'Residual Value to Paid-In. NULL when contributed is zero.'
RETURN CASE WHEN contributed IS NULL OR contributed = 0 THEN NULL
            ELSE nav / contributed END;

CREATE OR REPLACE FUNCTION {{SCHEMA}}.fn_tvpi(contributed DOUBLE, distributed DOUBLE, nav DOUBLE)
RETURNS DOUBLE
COMMENT 'Total Value to Paid-In. Identity: TVPI = DPI + RVPI.'
RETURN CASE WHEN contributed IS NULL OR contributed = 0 THEN NULL
            ELSE (distributed + nav) / contributed END;

CREATE OR REPLACE FUNCTION {{SCHEMA}}.fn_moic(cost DOUBLE, fair_value DOUBLE, realized DOUBLE)
RETURNS DOUBLE
COMMENT 'Multiple on Invested Capital for a portfolio position.'
RETURN CASE WHEN cost IS NULL OR cost = 0 THEN NULL
            ELSE (fair_value + COALESCE(realized, 0)) / cost END;

-- ---------------------------------------------------------------- XIRR
-- Bisection on NPV over ACT/365 year fractions. Deliberately mirrors
-- lib/metrics.xirr: calls negative, distributions positive, NAV a terminal
-- inflow. Returns NULL rather than a misleading number when IRR is not
-- meaningful (no sign change, or a horizon under one year -- an annualised rate
-- over 90 days is an artefact, which is why ILPA reports ITD IRR only).
--
-- Implementation note: SQL forbids subqueries inside higher-order functions, so
-- the flows are pre-reduced to an ARRAY<STRUCT<t,a>> and the bisection loop uses
-- only array expressions. 60 steps over [-0.9999, 100.0] resolves to ~1e-16.
CREATE OR REPLACE FUNCTION {{SCHEMA}}.fn_xirr(
    dates ARRAY<DATE>, amounts ARRAY<DOUBLE>, min_days INT DEFAULT 365)
RETURNS DOUBLE
COMMENT 'XIRR (ACT/365, daily compounding). NULL when undefined or horizon < min_days.'
RETURN (
  WITH prep AS (
    SELECT
      array_min(dates) AS d0,
      datediff(array_max(dates), array_min(dates)) AS span_days,
      array_min(amounts) AS min_a,
      array_max(amounts) AS max_a,
      size(dates) AS n,
      zip_with(dates, amounts,
               (d, a) -> named_struct('t', datediff(d, array_min(dates)) / 365.0, 'a', a)) AS fl
  ),
  ok AS (
    SELECT fl, (n >= 2 AND min_a < 0 AND max_a > 0 AND span_days >= min_days) AS valid FROM prep
  ),
  solved AS (
    SELECT valid,
      aggregate(
        sequence(1, 60),
        named_struct('lo', -0.9999D, 'hi', 100.0D),
        (acc, i) ->
          CASE
            WHEN aggregate(fl, 0.0D, (s, f) -> s + f.a / pow(1 + acc.lo, f.t))
               * aggregate(fl, 0.0D, (s, f) -> s + f.a / pow(1 + (acc.lo + acc.hi) / 2, f.t)) < 0
            THEN named_struct('lo', acc.lo, 'hi', (acc.lo + acc.hi) / 2)
            ELSE named_struct('lo', (acc.lo + acc.hi) / 2, 'hi', acc.hi)
          END,
        acc -> (acc.lo + acc.hi) / 2
      ) AS irr
    FROM ok
  )
  SELECT CASE WHEN valid THEN irr ELSE NULL END FROM solved
);
