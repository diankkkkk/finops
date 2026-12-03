-- =====================================================================================
-- Meridian FP&A — precomputed Command Center briefings, so the landing page (Home) renders
-- instantly instead of waiting on live ai_query() calls on every login. Both the one-line
-- Executive Briefing and the long-form Morning Brief are materialized here at load time and
-- read back as plain table selects. Re-run to refresh. Replace {{CATALOG}}/{{SCHEMA}}.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- fact_home_briefing — the structured one-line Executive Briefing (headline + 3 highlights +
-- watch), as STRICT JSON. Grounded strictly in the governed H1 P&L, no invention.
CREATE OR REPLACE TABLE fact_home_briefing AS
WITH m AS (
  SELECT
    ROUND(SUM(CASE WHEN line_type='Revenue' THEN actual_usd END)/1e6,1) AS rev,
    ROUND(SUM(CASE WHEN line_type='Revenue' THEN plan_usd   END)/1e6,1) AS rev_plan,
    ROUND(SUM(CASE WHEN line_type='Expense' THEN actual_usd END)/1e6,1) AS exp,
    ROUND(SUM(CASE WHEN line_type='Expense' THEN plan_usd   END)/1e6,1) AS exp_plan,
    ROUND(SUM(CASE WHEN line_item='Performance fees' THEN actual_usd END)/1e6,1) AS perf,
    ROUND(SUM(CASE WHEN line_item='Performance fees' THEN plan_usd END)/1e6,1) AS perf_plan,
    ROUND(SUM(CASE WHEN line_item='Compensation' THEN actual_usd END)/1e6,1) AS comp
  FROM fact_pnl WHERE period BETWEEN '2026-01' AND '2026-06'
)
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the VP of FP&A briefing the CFO of Meridian Capital ($190B AUM asset manager) first ',
    'thing in the morning. Return STRICT JSON only (no prose, no markdown fence) with exactly ',
    'these keys: "headline" (one calm, confident sentence — the state of the business in a line), ',
    '"highlights" (array of exactly 3 objects, each with "label" (2-4 word tag like ',
    '"Revenue vs plan"), "value" (short like "$806M, -$107M") and "tone" (one of "pos","neg",',
    '"warn","neutral")), and "watch" (one sentence naming the single thing to watch). ',
    'Use ONLY these numbers ($M), no invention: revenue ', cast(rev as string), ' vs plan ',
    cast(rev_plan as string), '; operating expense ', cast(exp as string), ' vs plan ',
    cast(exp_plan as string), '; performance fees ', cast(perf as string), ' vs plan ',
    cast(perf_plan as string), '; compensation ', cast(comp as string),
    '. Operating income is revenue minus expense.'
  )
) AS briefing FROM m;

-- fact_home_full_brief — the long-form Morning Brief narrative (4-6 sentences of prose).
CREATE OR REPLACE TABLE fact_home_full_brief AS
WITH m AS (
  SELECT
    ROUND(SUM(CASE WHEN line_type='Revenue' THEN actual_usd END)/1e6,1) AS rev,
    ROUND(SUM(CASE WHEN line_type='Revenue' THEN plan_usd   END)/1e6,1) AS rev_plan,
    ROUND(SUM(CASE WHEN line_type='Expense' THEN actual_usd END)/1e6,1) AS exp,
    ROUND(SUM(CASE WHEN line_type='Expense' THEN plan_usd   END)/1e6,1) AS exp_plan,
    ROUND(SUM(CASE WHEN line_item='Management fees' THEN actual_usd END)/1e6,1) AS mgmt,
    ROUND(SUM(CASE WHEN line_item='Management fees' THEN plan_usd END)/1e6,1) AS mgmt_plan,
    ROUND(SUM(CASE WHEN line_item='Performance fees' THEN actual_usd END)/1e6,1) AS perf,
    ROUND(SUM(CASE WHEN line_item='Performance fees' THEN plan_usd END)/1e6,1) AS perf_plan,
    ROUND(SUM(CASE WHEN line_item='Compensation' THEN actual_usd END)/1e6,1) AS comp,
    ROUND(SUM(CASE WHEN line_item='Technology & data' THEN actual_usd END)/1e6,1) AS tech,
    ROUND(SUM(CASE WHEN line_item='Technology & data' THEN plan_usd END)/1e6,1) AS tech_plan
  FROM fact_pnl WHERE period BETWEEN '2026-01' AND '2026-06'
)
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the VP of FP&A giving the CFO of Meridian Capital ($190B AUM asset manager) her ',
    'morning read on the business. Write 4-6 sentences of calm, confident prose (no markdown, ',
    'no bullets, no headings) covering: overall H1 performance vs plan, what drove the revenue ',
    'picture (management vs performance fees), where costs stand, and the one thing that matters ',
    'most today. Use ONLY these numbers ($M), no invention: revenue ', cast(rev as string),
    ' vs plan ', cast(rev_plan as string), '; management fees ', cast(mgmt as string), ' vs plan ',
    cast(mgmt_plan as string), '; performance fees ', cast(perf as string), ' vs plan ',
    cast(perf_plan as string), '; operating expense ', cast(exp as string), ' vs plan ',
    cast(exp_plan as string), '; compensation ', cast(comp as string), '; technology & data ',
    cast(tech as string), ' vs plan ', cast(tech_plan as string),
    '. Operating income is revenue minus expense.'
  )
) AS brief FROM m;
