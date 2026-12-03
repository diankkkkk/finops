-- Genie helper views for the AWM Advisor Genie space ({{SCHEMA_FQN}})
-- Purpose: give the Genie space simple, pre-joined/derived tables so common
-- book-of-business questions (wallet-share growth QoQ, forward projection,
-- pipeline-weighted Next Best Actions) resolve without complex ad-hoc SQL.
-- Idempotent (CREATE OR REPLACE) and additive only. No seed data is altered.

-- 1) Advisor wallet-share growth, month-over-month + vs first month.
--    Source: gold_app_leadership_growth (advisor_id, month, sort_order, wallet_share).
--    "This quarter" growth is approximated as latest month vs. first month of the
--    available Jan..May series (there is no explicit quarter dimension in the seed).
CREATE OR REPLACE VIEW {{SCHEMA_FQN}}.gold_app_advisor_wallet_growth AS
WITH g AS (
  SELECT
    lg.advisor_id,
    a.full_name AS advisor,
    lg.month,
    CAST(lg.sort_order AS INT) AS sort_order,
    CAST(lg.wallet_share AS DOUBLE) AS wallet_share
  FROM {{SCHEMA_FQN}}.gold_app_leadership_growth lg
  LEFT JOIN {{SCHEMA_FQN}}.advisors a ON a.advisor_id = lg.advisor_id
),
bounds AS (
  SELECT advisor_id,
         MIN(sort_order) AS first_so,
         MAX(sort_order) AS last_so
  FROM g GROUP BY advisor_id
)
SELECT
  g.advisor_id,
  g.advisor,
  g.month,
  g.sort_order,
  g.wallet_share,
  g.wallet_share - LAG(g.wallet_share) OVER (PARTITION BY g.advisor_id ORDER BY g.sort_order) AS mom_change,
  (g.wallet_share - first_g.wallet_share) AS growth_since_start,
  (last_g.wallet_share - first_g.wallet_share) AS period_growth
FROM g
JOIN bounds b ON b.advisor_id = g.advisor_id
JOIN g first_g ON first_g.advisor_id = g.advisor_id AND first_g.sort_order = b.first_so
JOIN g last_g  ON last_g.advisor_id  = g.advisor_id AND last_g.sort_order  = b.last_so;

-- 2) Simple forward projection of advisor wallet share for the next month.
--    Projection = latest wallet_share + average month-over-month change so far.
--    Deterministic, no external inputs. Useful for "what would we forecast next month".
CREATE OR REPLACE VIEW {{SCHEMA_FQN}}.gold_app_advisor_wallet_projection AS
WITH g AS (
  SELECT
    lg.advisor_id,
    a.full_name AS advisor,
    CAST(lg.sort_order AS INT) AS sort_order,
    CAST(lg.wallet_share AS DOUBLE) AS wallet_share
  FROM {{SCHEMA_FQN}}.gold_app_leadership_growth lg
  LEFT JOIN {{SCHEMA_FQN}}.advisors a ON a.advisor_id = lg.advisor_id
),
stats AS (
  SELECT advisor_id,
         MAX(sort_order) AS last_so,
         AVG(wallet_share - lag_ws) AS avg_mom_change
  FROM (
    SELECT advisor_id, sort_order, wallet_share,
           LAG(wallet_share) OVER (PARTITION BY advisor_id ORDER BY sort_order) AS lag_ws
    FROM g
  ) x
  WHERE lag_ws IS NOT NULL
  GROUP BY advisor_id
)
SELECT
  g.advisor_id,
  g.advisor,
  g.wallet_share AS current_wallet_share,
  s.avg_mom_change,
  g.wallet_share + s.avg_mom_change AS projected_next_month_wallet_share
FROM g
JOIN stats s ON s.advisor_id = g.advisor_id AND g.sort_order = s.last_so;

-- 3) Next Best Actions enriched with the household pipeline value they act on,
--    so "which NBAs are most meaningful to the pipeline" can rank by dollars.
--    Source: gold_app_next_best_actions + household-level opportunity totals.
CREATE OR REPLACE VIEW {{SCHEMA_FQN}}.gold_app_next_best_actions_ranked AS
WITH hh_pipeline AS (
  SELECT
    household_id,
    SUM(total_potential)        AS household_total_potential,
    SUM(est_value)              AS household_est_value,
    SUM(est_value * conversion_prob) AS household_weighted_pipeline
  FROM {{SCHEMA_FQN}}.gold_app_opportunities
  GROUP BY household_id
)
SELECT
  nba.household_id,
  h.name AS household_name,
  h.advisor_id,
  nba.title,
  nba.body,
  nba.priority,
  nba.agent_generated,
  COALESCE(p.household_total_potential, 0)   AS household_total_potential,
  COALESCE(p.household_est_value, 0)         AS household_est_value,
  COALESCE(p.household_weighted_pipeline, 0) AS household_weighted_pipeline
FROM {{SCHEMA_FQN}}.gold_app_next_best_actions nba
LEFT JOIN hh_pipeline p ON p.household_id = nba.household_id
LEFT JOIN {{SCHEMA_FQN}}.gold_app_households h ON h.household_id = nba.household_id;
