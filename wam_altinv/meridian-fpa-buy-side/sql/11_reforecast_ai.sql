-- =====================================================================================
-- Meridian FP&A — precomputed AI for the Reforecast tab, so the app reads instantly (no
-- live ai_query on chip-click). Materializes: per-metric "recommended actions" and the
-- consolidated "board brief". Re-run to refresh. Requires the reforecast tables (sql/10).
-- Replace {{CATALOG}}/{{SCHEMA}}.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- -------------------------------------------------------------------------------------
-- v_reforecast_context — one grounded context string per metric (Dec point forecast +
-- FY reforecast vs plan), the numbers the AI is allowed to use. LEVEL metrics average,
-- FLOW metrics sum; plan baseline = the approved H1 run-rate carried through the year.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_reforecast_context AS
WITH meta AS (
  SELECT * FROM VALUES
    ('aum','AUM','$B','level'), ('net_flows','Net flows','$M','flow'),
    ('mgmt_fees','Management fees','$M','flow'), ('perf_fees','Performance fees','$M','flow'),
    ('comp','Compensation','$M','flow'), ('op_margin','Operating margin','%','level'),
    ('expense_ratio','Expense ratio','bps','level')
  AS t(metric, label, unit, agg)
),
h1 AS (  -- H1 actuals from the observed series
  SELECT metric, SUM(y) AS h1_sum, AVG(y) AS h1_avg
  FROM v_reforecast_series WHERE ds BETWEEN '2026-01-01' AND '2026-06-01' GROUP BY metric
),
h2 AS (  -- H2 ai_forecast()
  SELECT metric, SUM(forecast) AS h2_sum, AVG(forecast) AS h2_avg,
         MAX(CASE WHEN period='2026-12' THEN forecast END) AS dec_fc
  FROM fact_reforecast_metrics GROUP BY metric
)
SELECT m.metric, m.label, m.unit, m.agg,
  ROUND(CASE WHEN m.agg='level' THEN (h1.h1_avg + h2.h2_avg)/2 ELSE h1.h1_sum + h2.h2_sum END, 1) AS fy_reforecast,
  ROUND(CASE WHEN m.agg='level' THEN h1.h1_avg ELSE h1.h1_sum * 2 END, 1) AS fy_plan,
  ROUND(h2.dec_fc, 1) AS dec_forecast,
  concat(
    m.label, ' (', m.unit, '). December 2026 point forecast ', cast(ROUND(h2.dec_fc,1) as string), ' ', m.unit,
    '. FY2026 ', CASE WHEN m.agg='level' THEN 'average' ELSE 'total' END, ' reforecast ',
    cast(ROUND(CASE WHEN m.agg='level' THEN (h1.h1_avg + h2.h2_avg)/2 ELSE h1.h1_sum + h2.h2_sum END,1) as string),
    ' vs plan ', cast(ROUND(CASE WHEN m.agg='level' THEN h1.h1_avg ELSE h1.h1_sum * 2 END,1) as string),
    ' ', m.unit, '. Forecast from ai_forecast() over 30 months of governed history with a 95% CI.'
  ) AS context
FROM meta m JOIN h1 USING (metric) JOIN h2 USING (metric);

-- -------------------------------------------------------------------------------------
-- fact_reforecast_actions — per-metric "recommended actions" JSON (title / why / impact).
-- One grouped ai_query over the seven context strings.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE fact_reforecast_actions AS
SELECT metric,
  ai_query(
    'databricks-claude-sonnet-4-6',
    concat(
      'You are the VP of FP&A advising the CFO of Meridian Capital ($190B AUM buy-side asset ',
      'manager). A CFO forecasts in order to DECIDE, so translate the forecast for "', label,
      '" into action. Return ONLY a raw JSON object as the entire response (no preamble, no ',
      'markdown fence) with keys: "summary" (ONE plain sentence on where this metric is heading ',
      'vs plan) and "actions" (array of 2-3 objects, each with "title" — a specific decision the ',
      'CFO can take now, max ~12 words; "why" — one sentence tying it to the numbers; and ',
      '"impact" — a SHORT quantified tag, at most 5 words, e.g. "approx 2 bps" or "+$6M/yr", ',
      'never a sentence). Be concrete and specific to this metric; no generic advice. Measured, ',
      'numbers-led buy-side CFO voice. Use ONLY these numbers, no invention: ', context
    )
  ) AS narrative
FROM v_reforecast_context;

-- -------------------------------------------------------------------------------------
-- fact_reforecast_board_brief — the single consolidated board narrative (opening + talking
-- points + decisions). One row.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE fact_reforecast_board_brief AS
WITH ctx AS (
  SELECT concat_ws(' ', collect_list(concat(label, ': FY reforecast ', cast(fy_reforecast as string),
    ' vs plan ', cast(fy_plan as string), ' ', unit, '.'))) AS all_ctx
  FROM v_reforecast_context
)
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the CFO of Meridian Capital, a $190B AUM buy-side asset manager, preparing the ',
    'reforecast section of your board deck. Voice: measured, precise, numbers-led, quietly ',
    'confident — a seasoned buy-side CFO, never hype, no exclamation marks. The firm is ',
    'fundamentally healthy and roughly on plan, with performance fees the one soft spot and a ',
    'modest efficiency opportunity. Return ONLY a raw JSON object as the entire response (no ',
    'preamble, no markdown fence) with keys: "opening" (2-3 sentence paragraph on where FY2026 ',
    'lands vs plan and why), "talking_points" (array of 4 first-person board-ready sentences, ',
    'each a crisp claim with a number), and "decisions" (array of 2-3 short strings — the ',
    'actions you are bringing to the board). Use ONLY these full-year figures, no invention: ',
    (SELECT all_ctx FROM ctx)
  )
) AS brief;

-- -------------------------------------------------------------------------------------
-- fact_scenario_ai — per-scenario AI: a resilience verdict + one board sentence for each
-- of the three firm scenarios (Base / AUM Stress / Efficiency Target). Grounded in the
-- scenario outputs. Read instantly by the Scenario mode of the Reforecast tab.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE fact_scenario_ai AS
SELECT scenario,
  ai_query(
    'databricks-claude-sonnet-4-6',
    concat(
      'You are the CFO of Meridian Capital, a $190B AUM buy-side asset manager, assessing a ',
      'firm-wide scenario for the board. Voice: measured, numbers-led, quietly confident. ',
      'Scenario "', scenario, '" (', note, '): quarterly revenue $',
      cast(round(CAST(revenue_usd AS DOUBLE)/1e6,0) as string), 'M, operating expense $',
      cast(round(CAST(opex_usd AS DOUBLE)/1e6,0) as string), 'M, operating margin ',
      cast(round((CAST(revenue_usd AS DOUBLE)-CAST(opex_usd AS DOUBLE))/CAST(revenue_usd AS DOUBLE)*100,1) as string), '%, expense ratio ',
      cast(round(CAST(expense_ratio_bps AS DOUBLE),1) as string), ' bps (through-cycle target 48 bps). ',
      'Return ONLY a raw JSON object (no preamble, no markdown fence) with keys: "verdict" ',
      '(2-4 word resilience call, e.g. "Comfortably resilient" or "Manageable, watch costs"), ',
      '"assessment" (ONE sentence on whether the firm holds up — profitability, margin, ',
      'dividend coverage), and "board" (ONE first-person board sentence for this scenario). ',
      'Use ONLY these numbers, no invention.'
    )
  ) AS narrative
FROM v_scenarios;
