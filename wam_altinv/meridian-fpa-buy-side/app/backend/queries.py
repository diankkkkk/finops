"""SQL query builders for each view. Centralized so the glass-box SQL shown in the UI is
the SAME text that runs. Uses the semantic-layer views/functions from sql/01,02."""
from . import config

C = config


def cockpit_kpis():
    return f"""
SELECT * FROM {C.fq('v_expense_ratio_quarterly')} ORDER BY fiscal_quarter"""


def expense_ratio_trend():
    return f"""
SELECT period, period_date, expense_ratio_bps, plan_expense_ratio_bps
FROM {C.fq('v_expense_ratio_monthly')} ORDER BY period"""


def qoq_waterfall(prior_q="2026-Q1", curr_q="2026-Q2"):
    return f"""
SELECT driver, bps, kind
FROM {C.fq('fn_qoq_waterfall')}('{prior_q}', '{curr_q}')"""


def unit_economics(period="2026-06"):
    return f"""
SELECT fund_name, strategy, asset_class, aum_usd, revenue_usd, cost_to_serve_usd,
       contribution_margin_usd, margin_pct, cost_to_serve_bps
FROM {C.fq('v_unit_economics')}
WHERE period = '{period}' ORDER BY contribution_margin_usd DESC"""


def variance_by_category(period="2026-06"):
    return f"""
SELECT cost_category, actual_usd, budget_usd, variance_usd, variance_pct, variance_flag
FROM {C.fq('v_variance_by_category')}
WHERE period = '{period}' ORDER BY variance_usd DESC"""


def tco_by_vendor(period="2026-06"):
    return f"""
SELECT vendor_name, vendor_category, cost_category, spend_usd
FROM {C.fq('v_tco_by_vendor')}
WHERE period = '{period}' ORDER BY spend_usd DESC"""


def reforecast():
    return f"""
SELECT period, period_date, forecast_ratio_bps, forecast_ratio_lo_bps,
       forecast_ratio_hi_bps, plan_ratio_bps
FROM {C.fq('v_reforecast_expense_ratio')} ORDER BY period"""


def budget_seed():
    return f"""
SELECT cost_category, period, forecast_opex_usd, trailing_avg, seeded_budget_usd
FROM {C.fq('v_budget_seed')} ORDER BY period, cost_category"""


# ---- Multi-metric reforecast (the Reforecast tab: chip per topic) ----------------------
# Valid metric keys in v_reforecast_series / fact_reforecast_metrics.
REFORECAST_METRICS = ['aum', 'net_flows', 'mgmt_fees', 'perf_fees', 'comp', 'op_margin', 'expense_ratio']


# Per-metric display config used by the walk + narrative (units, how the FY number rolls up,
# and the plan baseline). LEVEL metrics (margin/expense ratio) average; FLOW metrics ($/mo) sum.
REFORECAST_META = {
    'aum':           {'unit': '$B',  'agg': 'level', 'label': 'AUM'},
    'net_flows':     {'unit': '$M',  'agg': 'flow',  'label': 'Net flows'},
    'mgmt_fees':     {'unit': '$M',  'agg': 'flow',  'label': 'Management fees'},
    'perf_fees':     {'unit': '$M',  'agg': 'flow',  'label': 'Performance fees'},
    'comp':          {'unit': '$M',  'agg': 'flow',  'label': 'Compensation'},
    'op_margin':     {'unit': '%',   'agg': 'level', 'label': 'Operating margin'},
    'expense_ratio': {'unit': 'bps', 'agg': 'level', 'label': 'Expense ratio'},
}


def reforecast_walk(metric):
    """FY2026 Plan → Reforecast 'walk' for one metric. FY reforecast = H1 actual + H2
    ai_forecast(); plan baseline = the approved H1 run-rate carried forward (how annual
    budgets are set). Returns three numbers (plan_fy, h1_actual, fy_reforecast) + agg/unit
    so the frontend can render the bridge and the delta decomposition."""
    m = metric.replace("'", "''")
    agg = REFORECAST_META.get(metric, {}).get('agg', 'flow')
    # LEVEL metrics: FY figure = avg of the 12 monthly points; plan = avg of H1.
    # FLOW metrics:  FY figure = sum of the 12 monthly points; plan = H1 monthly avg × 12.
    if agg == 'level':
        return f"""
WITH h AS (SELECT ds, y FROM {C.fq('v_reforecast_series')} WHERE metric='{m}' AND ds >= '2026-01-01'),
     f AS (SELECT period_date AS ds, forecast AS y FROM {C.fq('fact_reforecast_metrics')} WHERE metric='{m}'),
     yr AS (SELECT ds, y FROM h UNION ALL SELECT ds, y FROM f)
SELECT
  ROUND((SELECT AVG(y) FROM h WHERE ds BETWEEN '2026-01-01' AND '2026-06-01'), 2) AS plan_fy,
  ROUND((SELECT AVG(y) FROM h WHERE ds BETWEEN '2026-01-01' AND '2026-06-01'), 2) AS h1_actual,
  ROUND((SELECT AVG(y) FROM yr WHERE ds BETWEEN '2026-01-01' AND '2026-12-01'), 2) AS fy_reforecast"""
    return f"""
WITH h AS (SELECT ds, y FROM {C.fq('v_reforecast_series')} WHERE metric='{m}' AND ds BETWEEN '2026-01-01' AND '2026-06-01'),
     f AS (SELECT forecast AS y FROM {C.fq('fact_reforecast_metrics')} WHERE metric='{m}')
SELECT
  ROUND((SELECT SUM(y) FROM h) * 2, 1)                              AS plan_fy,
  ROUND((SELECT SUM(y) FROM h), 1)                                  AS h1_actual,
  ROUND((SELECT SUM(y) FROM h) + (SELECT SUM(y) FROM f), 1)         AS fy_reforecast"""


def reforecast_metric_narrative(metric, context):
    """Chip-aware, ACTION-oriented AI output for the selected reforecast topic. Returns STRICT
    JSON: a one-line read + 2-3 concrete actions the CFO can take, each with a board-ready
    talking point. Grounded in the metric's numbers — the point of forecasting is to decide."""
    label = REFORECAST_META.get(metric, {}).get('label', metric).replace("'", "''")
    ctx = context.replace("'", "''")
    return f"""
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the VP of FP&A advising the CFO of Meridian Capital ($190B AUM asset manager). ',
    'A CFO forecasts in order to DECIDE and to brief the board — so translate the "{label}" ',
    'forecast into action. Return STRICT JSON only (no prose, no markdown fence) with keys: ',
    '"summary" (ONE plain sentence on where this metric is heading vs plan), and "actions" ',
    '(array of 2-3 objects). Each action object has: "title" (a specific decision/action the ',
    'CFO can take now, max ~12 words), "why" (one sentence tying it to the numbers), and ',
    '"board" (a crisp board-ready talking point, first person, e.g. "We are holding the comp ',
    'ratio at 33% to protect margin"). Be concrete and specific to this metric; no generic ',
    'advice. Use ONLY these numbers, no invention: {ctx}'
  )
) AS narrative"""


def scenario_ai_cached():
    """Per-scenario resilience verdict + board sentence (precomputed by sql/11)."""
    return f"SELECT scenario, narrative FROM {C.fq('fact_scenario_ai')}"


def board_brief_cached():
    """Read the precomputed board brief (materialized by sql/11 via ai_query at load time) —
    instant, no live model call."""
    return f"SELECT brief AS narrative FROM {C.fq('fact_reforecast_board_brief')}"


def reforecast_actions_cached(metric):
    """Read the precomputed per-metric recommended actions (materialized by sql/11)."""
    m = metric.replace("'", "''")
    return f"SELECT narrative FROM {C.fq('fact_reforecast_actions')} WHERE metric = '{m}'"


def board_brief():
    """Consolidated, board-ready reforecast narrative across ALL metrics. The agent rolls the
    full-year reforecast (H1 actuals + H2 ai_forecast()) vs plan into: an opening paragraph,
    3-5 first-person board talking points, and the decisions the CFO is bringing. Buy-side CFO
    voice — measured, numbers-led, confident. Returns STRICT JSON. Grounded in the live data."""
    return f"""
WITH pnl AS (
  SELECT
    ROUND(SUM(CASE WHEN line_type='Revenue' THEN actual_usd END)/1e6,0) AS rev_h1,
    ROUND(SUM(CASE WHEN line_type='Revenue' THEN plan_usd END)/1e6,0)   AS rev_plan_h1,
    ROUND(SUM(CASE WHEN line_type='Expense' THEN actual_usd END)/1e6,0) AS exp_h1,
    ROUND(SUM(CASE WHEN line_item='Performance fees' THEN actual_usd END)/1e6,0) AS perf_h1,
    ROUND(SUM(CASE WHEN line_item='Performance fees' THEN plan_usd END)/1e6,0)   AS perf_plan_h1,
    ROUND(SUM(CASE WHEN line_item='Management fees' THEN actual_usd END)/1e6,0)  AS mgmt_h1,
    ROUND(SUM(CASE WHEN line_item='Compensation' THEN actual_usd END)/1e6,0)     AS comp_h1
  FROM {C.fq('fact_pnl')} WHERE period BETWEEN '2026-01' AND '2026-06'
),
er AS (SELECT MAX(CASE WHEN fiscal_quarter='2026-Q2' THEN expense_ratio_bps END) AS er_q2
       FROM {C.fq('v_expense_ratio_quarterly')}),
fc AS (   -- H2 ai_forecast() totals for the revenue-ish lines
  SELECT
    ROUND(SUM(CASE WHEN metric='mgmt_fees' THEN forecast END),0) AS mgmt_h2,
    ROUND(SUM(CASE WHEN metric='perf_fees' THEN forecast END),0) AS perf_h2,
    ROUND(SUM(CASE WHEN metric='comp' THEN forecast END),0)      AS comp_h2,
    ROUND(AVG(CASE WHEN metric='op_margin' THEN forecast END),1) AS margin_h2,
    ROUND(AVG(CASE WHEN metric='aum' THEN forecast END),1)       AS aum_h2
  FROM {C.fq('fact_reforecast_metrics')}
)
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the CFO of Meridian Capital, a $190B AUM buy-side asset manager, preparing the ',
    'reforecast section of your board deck. Voice: measured, precise, numbers-led, quietly ',
    'confident — a seasoned buy-side CFO, not a salesperson; never hype, no exclamation marks, ',
    'no jargon padding. The firm is fundamentally healthy and roughly on plan, with performance ',
    'fees the one soft spot and a modest efficiency opportunity. Return ONLY a raw JSON object ',
    'as the entire response — no preamble, no explanation, no markdown fence, start with a brace. ',
    'Keys: "opening" (2-3 sentence paragraph framing where FY2026 lands vs ',
    'plan and why), "talking_points" (array of 4 first-person board-ready sentences, each a ',
    'crisp claim with a number), and "decisions" (array of 2-3 short strings — the actions you ',
    'are bringing to the board). Use ONLY these figures ($M unless noted), no invention. ',
    'H1 actuals: revenue ', (SELECT cast(rev_h1 as string) FROM pnl), ' vs plan ',
    (SELECT cast(rev_plan_h1 as string) FROM pnl), '; management fees ', (SELECT cast(mgmt_h1 as string) FROM pnl),
    '; performance fees ', (SELECT cast(perf_h1 as string) FROM pnl), ' vs plan ', (SELECT cast(perf_plan_h1 as string) FROM pnl),
    '; compensation ', (SELECT cast(comp_h1 as string) FROM pnl), '; Q2 expense ratio ',
    (SELECT cast(er_q2 as string) FROM er), ' bps vs 48 bps target. H2 ai_forecast(): management fees ',
    (SELECT cast(mgmt_h2 as string) FROM fc), ', performance fees ', (SELECT cast(perf_h2 as string) FROM fc),
    ', compensation ', (SELECT cast(comp_h2 as string) FROM fc), ', operating margin avg ',
    (SELECT cast(margin_h2 as string) FROM fc), '%, AUM avg ', (SELECT cast(aum_h2 as string) FROM fc), 'B.'
  )
) AS brief"""


def reforecast_metric(metric):
    """History (observed, last 30m) + ai_forecast() forward line & 95% CI for one metric,
    as a single ordered timeline. `kind` distinguishes 'actual' vs 'forecast' rows."""
    m = metric.replace("'", "''")
    return f"""
WITH hist AS (
  SELECT metric, ds AS period_date, date_format(ds,'yyyy-MM') AS period,
         ROUND(y, 3) AS value, CAST(NULL AS DOUBLE) AS lo, CAST(NULL AS DOUBLE) AS hi, 'actual' AS kind
  FROM {C.fq('v_reforecast_series')} WHERE metric = '{m}'
    AND ds >= add_months((SELECT MAX(ds) FROM {C.fq('v_reforecast_series')} WHERE metric='{m}'), -29)
),
fc AS (
  SELECT metric, period_date, period,
         ROUND(forecast,3) AS value, ROUND(forecast_lo,3) AS lo, ROUND(forecast_hi,3) AS hi, 'forecast' AS kind
  FROM {C.fq('fact_reforecast_metrics')} WHERE metric = '{m}'
)
SELECT period, value, lo, hi, kind FROM (SELECT * FROM hist UNION ALL SELECT * FROM fc)
ORDER BY period"""


# --- glass-box drill-through: the driver query behind the research-cloud narrative -------
def cloud_spike_drivers():
    return f"""
SELECT b.period, v.vendor_name, SUM(b.amount_usd) AS cloud_usd
FROM {C.fq('fact_cloud_billing')} b
JOIN {C.fq('dim_vendor')} v USING (vendor_id)
WHERE b.cost_center_id = 'CC11'          -- Quant Research
GROUP BY b.period, v.vendor_name
ORDER BY b.period, cloud_usd DESC"""


def research_headcount_drivers():
    return f"""
SELECT period, headcount, comp_usd
FROM {C.fq('fact_headcount')}
WHERE team = 'Quant Research' ORDER BY period"""


# ---- Command Center: P&L line-item breakdowns ("why") ---------------------------------
# The Live P&L lets you expand any line to see its sub-components from real data. Q2 vs Q1.
Q2 = "('2026-04','2026-05','2026-06')"
Q1 = "('2026-01','2026-02','2026-03')"


def line_mgmt_fees():
    return f"""
SELECT s.strategy, s.asset_class,
       ROUND(SUM(CASE WHEN r.period IN {Q1} THEN r.mgmt_fee_usd END), 0) AS q1_usd,
       ROUND(SUM(CASE WHEN r.period IN {Q2} THEN r.mgmt_fee_usd END), 0) AS q2_usd
FROM {C.fq('fact_revenue')} r JOIN {C.fq('dim_fund')} f USING (fund_id)
JOIN {C.fq('dim_strategy')} s ON f.strategy_id = s.strategy_id
GROUP BY s.strategy, s.asset_class ORDER BY q2_usd DESC"""


def line_perf_fees():
    # Only strategies that actually charge carry (perf_fee_rate > 0). Long-only strategies
    # (equity/IG/EM debt) structurally earn no performance fee — listing them at $0 is noise.
    return f"""
SELECT s.strategy,
       ROUND(SUM(CASE WHEN r.period IN {Q1} THEN r.perf_fee_usd END), 0) AS q1_usd,
       ROUND(SUM(CASE WHEN r.period IN {Q2} THEN r.perf_fee_usd END), 0) AS q2_usd
FROM {C.fq('fact_revenue')} r JOIN {C.fq('dim_fund')} f USING (fund_id)
JOIN {C.fq('dim_strategy')} s ON f.strategy_id = s.strategy_id
WHERE s.perf_fee_rate > 0
GROUP BY s.strategy ORDER BY q2_usd DESC"""


def line_net_interest():
    # Only strategies that earn net interest income (private credit / distressed / real assets).
    return f"""
SELECT s.strategy,
       ROUND(SUM(CASE WHEN r.period IN {Q1} THEN r.net_interest_usd END), 0) AS q1_usd,
       ROUND(SUM(CASE WHEN r.period IN {Q2} THEN r.net_interest_usd END), 0) AS q2_usd
FROM {C.fq('fact_revenue')} r JOIN {C.fq('dim_fund')} f USING (fund_id)
JOIN {C.fq('dim_strategy')} s ON f.strategy_id = s.strategy_id
WHERE s.net_interest_bps > 0
GROUP BY s.strategy ORDER BY q2_usd DESC"""


def line_compensation():
    return f"""
SELECT h.team,
       ROUND(SUM(CASE WHEN h.period IN {Q1} THEN h.comp_usd END), 0) AS q1_comp,
       ROUND(SUM(CASE WHEN h.period IN {Q2} THEN h.comp_usd END), 0) AS q2_comp,
       MAX(CASE WHEN h.period = '2026-06' THEN h.headcount END) AS headcount_jun
FROM {C.fq('fact_headcount')} h GROUP BY h.team ORDER BY q2_comp DESC"""


def line_gl_by_vendor(category):
    cat = category.replace("'", "''")
    return f"""
SELECT v.vendor_name,
       ROUND(SUM(CASE WHEN g.period IN {Q1} THEN g.amount_usd END), 0) AS q1_usd,
       ROUND(SUM(CASE WHEN g.period IN {Q2} THEN g.amount_usd END), 0) AS q2_usd
FROM {C.fq('fact_gl')} g JOIN {C.fq('dim_vendor')} v USING (vendor_id)
WHERE g.cost_category = '{cat}'
GROUP BY v.vendor_name ORDER BY q2_usd DESC"""


def line_gl_by_costcenter(category):
    cat = category.replace("'", "''")
    return f"""
SELECT cc.cost_center, cc.function,
       ROUND(SUM(CASE WHEN g.period IN {Q1} THEN g.amount_usd END), 0) AS q1_usd,
       ROUND(SUM(CASE WHEN g.period IN {Q2} THEN g.amount_usd END), 0) AS q2_usd
FROM {C.fq('fact_gl')} g JOIN {C.fq('dim_cost_center')} cc USING (cost_center_id)
WHERE g.cost_category = '{cat}'
GROUP BY cc.cost_center, cc.function ORDER BY q2_usd DESC"""


def improvement_plan():
    return f"""
WITH pnl AS (
  SELECT concat_ws('; ', collect_list(concat(
    line_item, ' (', line_type, '): actual $', cast(round(actual_usd/1e6, 1) as string),
    'M vs plan $', cast(round(plan_usd/1e6, 1) as string), 'M, ',
    cast(var_vs_plan_pct as string), '% var'))) AS ctx
  FROM {C.fq('v_pnl_quarter')}
)
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the CFO of Meridian Capital, a $190B AUM asset manager. Based ONLY on this Q2 2026 ',
    'P&L vs plan, propose an improvement plan. Return STRICT JSON only (no prose, no markdown code fence) ',
    'with exactly two keys: "reduce_cost" and "grow_revenue". Each is an array of 3 objects with keys ',
    '"action" (specific string), "impact" (string like "-2.3 bps" or "+$8M"), and "rationale" ',
    '(one sentence grounded in the data). Be concrete and tie each to an actual line. Data: ',
    (SELECT ctx FROM pnl)
  )
) AS plan"""


# ---- Financials: Balance Sheet + Cash Flow (sub-tabs of the P&L tab) --------------------
# Both return a MONTHLY pivot (Jan–Jun columns + latest) so the statements read like the P&L.
_FIN_MONTHS = ['2026-01', '2026-02', '2026-03', '2026-04', '2026-05', '2026-06']


def _month_cols(val='amount_musd', agg='SUM'):
    return ",\n".join(f"ROUND({agg}(CASE WHEN period='{m}' THEN {val} END), 1) AS `{m}`" for m in _FIN_MONTHS)


def balance_sheet_monthly():
    # month-by-month balance sheet by line; latest = Jun. Point-in-time (MAX per month per line).
    return f"""
SELECT line_item, section, subsection, MAX(line_order) AS line_order,
{_month_cols('amount_musd', 'MAX')},
ROUND(MAX(CASE WHEN period='2026-06' THEN amount_musd END), 1) AS latest
FROM {C.fq('fact_balance_sheet')} WHERE period BETWEEN '2026-01' AND '2026-06'
GROUP BY line_item, section, subsection ORDER BY line_order"""


def balance_sheet_trend():
    return f"""
SELECT period,
  ROUND(SUM(CASE WHEN section='Assets' THEN amount_musd END), 1) AS total_assets,
  ROUND(SUM(CASE WHEN section='Equity' THEN amount_musd END), 1) AS total_equity,
  ROUND(SUM(CASE WHEN line_item LIKE 'Long-term debt%' THEN amount_musd END), 1) AS debt,
  ROUND(SUM(CASE WHEN line_item LIKE 'Investments%' THEN amount_musd END), 1) AS seed_investments
FROM {C.fq('fact_balance_sheet')} GROUP BY period ORDER BY period"""


def cash_flow_monthly():
    # month-by-month cash flow by line; latest = Jun, ytd = H1 sum (flows sum, unlike B/S levels).
    return f"""
SELECT line_item, section, MAX(line_order) AS line_order,
{_month_cols('amount_musd', 'SUM')},
ROUND(SUM(amount_musd), 1) AS ytd,
ROUND(SUM(CASE WHEN period='2026-06' THEN amount_musd END), 1) AS latest
FROM {C.fq('fact_cash_flow')} WHERE period BETWEEN '2026-01' AND '2026-06'
GROUP BY line_item, section ORDER BY line_order"""


def cash_flow_trend():
    return f"""
SELECT period,
  ROUND(MAX(CASE WHEN line_item='Cash from operations' THEN amount_musd END), 1) AS op_cf,
  ROUND(MAX(CASE WHEN line_item='Free cash flow' THEN amount_musd END), 1) AS fcf,
  ROUND(-SUM(CASE WHEN line_item IN ('Dividends paid','Share buybacks') THEN amount_musd END), 1) AS capital_return
FROM {C.fq('fact_cash_flow')} GROUP BY period ORDER BY period"""


# ---- Home / Executive Command Center ---------------------------------------------------
def home_metrics():
    """One row of the headline numbers the CFO lands on: H1 P&L rollup, comp ratio, expense
    ratio (Q2 + QoQ), avg AUM, and annualized organic growth. Drives the KPI strip and the
    computed Financial Health Score pillars (scoring happens client-side, transparently)."""
    return f"""
WITH pnl AS (
  SELECT
    SUM(CASE WHEN line_type='Revenue' THEN actual_usd END)/1e6 AS rev_ytd,
    SUM(CASE WHEN line_type='Revenue' THEN plan_usd   END)/1e6 AS rev_plan_ytd,
    SUM(CASE WHEN line_type='Expense' THEN actual_usd END)/1e6 AS exp_ytd,
    SUM(CASE WHEN line_type='Expense' THEN plan_usd   END)/1e6 AS exp_plan_ytd,
    SUM(CASE WHEN line_item='Compensation' THEN actual_usd END)/1e6 AS comp_ytd
  FROM {C.fq('fact_pnl')} WHERE period BETWEEN '2026-01' AND '2026-06'
),
er AS (
  SELECT
    MAX(CASE WHEN fiscal_quarter='2026-Q2' THEN expense_ratio_bps END) AS er_q2,
    MAX(CASE WHEN fiscal_quarter='2026-Q1' THEN expense_ratio_bps END) AS er_q1,
    MAX(CASE WHEN fiscal_quarter='2026-Q2' THEN plan_expense_ratio_bps END) AS er_q2_plan
  FROM {C.fq('v_expense_ratio_quarterly')}
),
aum AS (
  SELECT AVG(aum) AS avg_aum, AVG(organic_growth_pct_annualized) AS organic_growth
  FROM {C.fq('v_flows_monthly')} WHERE period IN ('2026-04','2026-05','2026-06')
)
SELECT
  ROUND(rev_ytd,1) AS rev_ytd, ROUND(rev_plan_ytd,1) AS rev_plan_ytd,
  ROUND(exp_ytd,1) AS exp_ytd, ROUND(exp_plan_ytd,1) AS exp_plan_ytd,
  ROUND(rev_ytd-exp_ytd,1) AS op_income_ytd,
  ROUND((rev_ytd-exp_ytd)/NULLIF(rev_ytd,0)*100,1) AS margin_pct,
  ROUND((rev_plan_ytd-exp_plan_ytd)/NULLIF(rev_plan_ytd,0)*100,1) AS margin_plan_pct,
  ROUND(comp_ytd/NULLIF(rev_ytd,0)*100,1) AS comp_ratio_pct,
  er_q2, er_q1, er_q2_plan,
  ROUND(avg_aum/1e9,1) AS avg_aum_b,
  ROUND(organic_growth,1) AS organic_growth_pct
FROM pnl, er, aum"""


def home_digest():
    """The 'Morning Digest' — what actually needs the CFO's attention today, pulled from data:
    the biggest unfavorable P&L variance line, assumptions pending sign-off, agent proposals
    awaiting a decision, and the Investor Day package status. Each row carries a 'tab' key so
    the UI can deep-link. Returns a UNION so it's one governed query."""
    return f"""
SELECT * FROM (
  -- biggest unfavorable variance line (expense over plan, or revenue under plan)
  SELECT 'variance' AS kind, 1 AS ord, tab, headline, detail, magnitude FROM (
    SELECT 'pnl' AS tab,
      concat(line_item, ' is ',
        CASE WHEN line_type='Expense' THEN 'over' ELSE 'under' END, ' plan') AS headline,
      concat('$', format_number(abs(SUM(actual_usd)-SUM(plan_usd))/1e6,1), 'M ',
        CASE WHEN line_type='Expense' THEN 'unfavorable' ELSE 'shortfall' END,
        ' YTD — click to see why') AS detail,
      abs(SUM(actual_usd)-SUM(plan_usd)) AS magnitude,
      CASE WHEN line_type='Expense' THEN SUM(actual_usd)-SUM(plan_usd)
           ELSE SUM(plan_usd)-SUM(actual_usd) END AS unfav
    FROM {C.fq('fact_pnl')} WHERE period BETWEEN '2026-01' AND '2026-06'
    GROUP BY line_item, line_type
    HAVING unfav > 0 ORDER BY unfav DESC LIMIT 1
  )
  UNION ALL
  SELECT 'approval' AS kind, 2 AS ord, 'pnl' AS tab,
    concat(count(*), ' assumption', CASE WHEN count(*)=1 THEN '' ELSE 's' END, ' pending your sign-off') AS headline,
    concat_ws('; ', collect_list(name)) AS detail,
    count(*) * 1e9 AS magnitude
  FROM {C.fq('fact_assumption')} WHERE status='pending' HAVING count(*) > 0
  UNION ALL
  SELECT 'agent' AS kind, 3 AS ord, 'agent' AS tab,
    concat(count(*), ' agent proposal', CASE WHEN count(*)=1 THEN '' ELSE 's' END, ' awaiting a decision') AS headline,
    concat('≈', format_number(sum(bps_impact),1), ' bps of expense-ratio impact on the table') AS detail,
    count(*) * 1e9 AS magnitude
  FROM {C.fq('fact_agent_action')} WHERE status='proposed' HAVING count(*) > 0
  UNION ALL
  SELECT 'investorday' AS kind, 4 AS ord, 'investorday' AS tab,
    concat('Investor Day package: ', status) AS headline,
    'Path to FY2029 — reconcile, model, draft, sign off' AS detail,
    5e8 AS magnitude
  FROM {C.fq('fact_investor_day_signoff')} WHERE package_id='IDPKG-2026'
) ORDER BY ord"""


# One breakdown per Home KPI tile — the table shown in the metric detail modal. Each returns
# a small, human-readable breakdown from governed data.
def home_full_brief():
    """The long-form 'What's happening' narrative for the Morning Brief modal — read the
    precomputed prose (materialized by sql/13 via ai_query at load time); instant, no live
    model call."""
    return f"SELECT brief FROM {C.fq('fact_home_full_brief')}"


def home_metric_detail(key):
    if key == 'aum':   # AUM by fund (latest month)
        return f"""
SELECT f.fund_name, s.strategy, ROUND(a.aum_usd/1e9,2) AS aum_b
FROM {C.fq('fact_aum')} a JOIN {C.fq('dim_fund')} f USING (fund_id)
JOIN {C.fq('dim_strategy')} s ON f.strategy_id = s.strategy_id
WHERE a.period = '2026-06' ORDER BY a.aum_usd DESC"""
    if key == 'organic_growth':   # net flows by asset class (Q2)
        return f"""
SELECT s.asset_class,
       ROUND(SUM(fl.net_flow_usd)/1e6,1) AS net_flow_m,
       ROUND(SUM(fl.gross_inflow_usd)/1e6,1) AS gross_in_m,
       ROUND(SUM(fl.gross_outflow_usd)/1e6,1) AS gross_out_m
FROM {C.fq('fact_flows')} fl JOIN {C.fq('dim_fund')} f USING (fund_id)
JOIN {C.fq('dim_strategy')} s ON f.strategy_id = s.strategy_id
WHERE fl.period IN {Q2} GROUP BY s.asset_class ORDER BY net_flow_m DESC"""
    if key in ('revenue', 'op_income', 'margin'):   # P&L lines, actual vs plan (H1)
        return f"""
SELECT line_item, line_type,
       ROUND(SUM(actual_usd)/1e6,1) AS actual_m,
       ROUND(SUM(plan_usd)/1e6,1) AS plan_m,
       ROUND((SUM(actual_usd)-SUM(plan_usd))/1e6,1) AS var_m
FROM {C.fq('fact_pnl')} WHERE period BETWEEN '2026-01' AND '2026-06'
GROUP BY line_item, line_type ORDER BY line_type DESC, actual_m DESC"""
    if key == 'expense_ratio':   # opex by category, Q2 vs Q1
        return f"""
SELECT g.cost_category,
       ROUND(SUM(CASE WHEN g.period IN {Q1} THEN g.amount_usd END)/1e6,1) AS q1_m,
       ROUND(SUM(CASE WHEN g.period IN {Q2} THEN g.amount_usd END)/1e6,1) AS q2_m
FROM {C.fq('fact_gl')} g GROUP BY g.cost_category ORDER BY q2_m DESC"""
    return None


def home_briefing():
    """Grounded 'Executive Briefing' — read the precomputed one-line state-of-the-business
    (materialized by sql/13 via ai_query at load time), so the landing page renders instantly
    with no live model call."""
    return f"SELECT briefing FROM {C.fq('fact_home_briefing')}"


def metric_action_plan(metric_label, context):
    """Grounded 'action plan to improve this number' — ai_query returns STRICT JSON with 3
    ranked actions (action / impact / rationale), tied to the metric's live context."""
    ml = metric_label.replace("'", "''")
    ctx = context.replace("'", "''")
    return f"""
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the VP of FP&A advising the CFO of Meridian Capital ($190B AUM asset manager) on ',
    'how to improve one metric: "{ml}". Return STRICT JSON only (no prose, no markdown fence) ',
    'with one key "actions": an array of exactly 3 objects, each with "action" (specific, ',
    'concrete string, max ~14 words), "impact" (a SHORT quantified tag of at most 6 words, ',
    'e.g. "≈2 bps" or "+$6M/yr" — never a sentence) and "rationale" (one sentence grounded in ',
    'the numbers). Rank most impactful first. Use ONLY this context, no invention: {ctx}'
  )
) AS plan"""


def home_metric_chat(metric_label, context, question):
    """Grounded 'Ask about this metric' chat — ai_query answers a CFO's question about ONE
    metric, given the metric's live context string. No invention beyond the provided numbers."""
    ml = metric_label.replace("'", "''")
    ctx = context.replace("'", "''")
    q = question.replace("'", "''")
    return f"""
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the VP of FP&A answering the CFO of Meridian Capital ($190B AUM asset manager) ',
    'about one metric on her morning dashboard: "{ml}". Answer in 2-4 sentences of calm, ',
    'confident prose (no markdown, no bullet symbols). Use ONLY the context numbers provided; ',
    'do not invent figures. If asked for something not in the context, say what you would need ',
    'to pull. CONTEXT: {ctx}. QUESTION: {q}'
  )
) AS answer"""


def reforecast_narrative():
    return f"""
WITH f AS (
  SELECT concat_ws('; ', collect_list(concat(
    period, ': forecast ', cast(round(forecast_ratio_bps, 1) as string), ' bps (',
    cast(round(forecast_ratio_lo_bps, 1) as string), '-', cast(round(forecast_ratio_hi_bps, 1) as string),
    '), plan ', coalesce(cast(round(plan_ratio_bps, 1) as string), 'n/a')))) AS ctx
  FROM {C.fq('v_reforecast_expense_ratio')}
)
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the CFO of Meridian Capital. In 2-3 sentences of confident CFO prose, explain what this ',
    'expense-ratio forecast implies vs the plan and give ONE concrete recommended action. Use ONLY these ',
    'numbers, no invention. Forecast (annualized bps): ',
    (SELECT ctx FROM f)
  )
) AS narrative"""


# ---- Investor Day Studio ---------------------------------------------------------------
def investor_day_targets():
    return f"""
SELECT metric, unit, current_value, base_target, downside_target, upside_target, framing, source, horizon
FROM {C.fq('v_investor_day_targets')}"""


def flows_monthly():
    return f"""
SELECT period, gross_in, gross_out, net_flow, aum, organic_growth_pct_annualized
FROM {C.fq('v_flows_monthly')} ORDER BY period"""


def flows_by_asset_class(period="2026-06"):
    return f"""
SELECT asset_class, net_flow_usd, gross_in_usd, gross_out_usd
FROM {C.fq('v_flows_by_asset_class')} WHERE period = '{period}' ORDER BY net_flow_usd DESC"""


def investor_day_trajectory():
    return f"""
SELECT fiscal_year, aum_b, alts_aum_b, liquid_aum_b, private_aum_b, alts_share_pct,
       mgmt_fee_b, perf_fee_b, net_interest_b, total_revenue_b, net_flow_b, organic_growth_pct,
       effective_fee_bps, operating_margin_pct, dividends_b, buybacks_b, capital_return_b,
       payout_pct, dividend_per_share
FROM {C.fq('fact_investor_day_trajectory')} ORDER BY fiscal_year"""


def investor_day_narrative():
    # Precomputed buy-side CFO narrative (JSON: equity_story / growth_engine / fee_and_margin /
    # capital_return / pull_quotes) — materialized by sql/12 via ai_query at load, read instantly.
    return f"SELECT narrative FROM {C.fq('fact_investor_day_narrative')}"


# ---- Investor Day agent tools (the UC functions the MAS orchestrates) -------------------
# The "Prep Investor Day" button calls these per-step so each step is a real, fast, live
# governed call. The MAS supervisor (mas-*-endpoint) orchestrates the same functions and is
# demoable on its own; we don't block the button on its 2-5 min run.
def agent_step_reconcile():
    return f"SELECT * FROM {C.fq('reconcile_segments')}() ORDER BY aum_usd DESC"


def agent_step_targets():
    return f"SELECT metric, unit, current_value, base_target, downside_target, upside_target, framing FROM {C.fq('build_targets')}()"


def agent_step_scenario():
    return f"SELECT scenario, note, revenue_usd, opex_usd, expense_ratio_bps FROM {C.fq('scenario_engine')}()"


def agent_step_narrative():
    return f"SELECT {C.fq('draft_narrative')}() AS narrative"


def agent_step_assemble():
    return f"SELECT {C.fq('assemble_document')}() AS document"


def investor_day_signoff():
    return f"SELECT package_id, title, status, approved_by, approved_at, note FROM {C.fq('fact_investor_day_signoff')}"


def update_investor_day_signoff(package_id, status, approved_by, note):
    p = package_id.replace("'", "''"); st = status.replace("'", "''")
    by = (approved_by or "").replace("'", "''"); nt = (note or "").replace("'", "''")
    return f"""
UPDATE {C.fq('fact_investor_day_signoff')}
SET status='{st}', approved_by='{by}', note='{nt}', approved_at=current_timestamp()
WHERE package_id='{p}'"""


# ---- Agent actions + write-back --------------------------------------------------------
def agent_actions():
    return f"""
SELECT action_id, title, description, spend_class, business_capability,
       annual_savings_usd, bps_impact, status, reviewer, rationale, decided_at, evidence_sql
FROM {C.fq('fact_agent_action')} ORDER BY bps_impact DESC"""


def agent_decision_log():
    """The governed decision log — every agent proposal that a human has decided (approved or
    rejected), newest first. This is the segregation-of-duties / audit-trail proof."""
    return f"""
SELECT action_id, title, status, reviewer, rationale, decided_at, bps_impact, annual_savings_usd
FROM {C.fq('fact_agent_action')}
WHERE status IN ('approved','rejected') AND decided_at IS NOT NULL
ORDER BY decided_at DESC"""


# ---- PRD Scene 2: Live P&L Tracker -----------------------------------------------------
def pnl_quarter():
    return f"""
SELECT line_item, line_type, plan_usd, reforecast_usd, actual_usd, var_vs_plan_usd, var_vs_plan_pct
FROM {C.fq('v_pnl_quarter')}
ORDER BY line_type DESC, abs(actual_usd) DESC"""


def pnl_monthly():
    return f"""
SELECT period, revenue_actual, expense_actual, revenue_plan, expense_plan, revenue_refc, expense_refc
FROM {C.fq('v_pnl_monthly')} ORDER BY period"""


def pnl_monthly_detail():
    # fact_pnl is monthly; pivot H1 2026 actuals into month columns + YTD + plan YTD + variance.
    months = ['2026-01', '2026-02', '2026-03', '2026-04', '2026-05', '2026-06']
    cols = ",\n".join(
        f"ROUND(SUM(CASE WHEN period='{m}' THEN actual_usd END)/1e6, 1) AS `{m}`" for m in months)
    return f"""
SELECT line_item, line_type,
{cols},
ROUND(SUM(actual_usd)/1e6, 1) AS ytd,
ROUND(SUM(plan_usd)/1e6, 1) AS plan_ytd,
ROUND((SUM(actual_usd) - SUM(plan_usd))/1e6, 1) AS var_usd,
ROUND(SUM(actual_usd)/NULLIF(SUM(plan_usd), 0)*100 - 100, 1) AS var_pct
FROM {C.fq('fact_pnl')}
WHERE period BETWEEN '2026-01' AND '2026-06'
GROUP BY line_item, line_type"""


def revenue_monthly():
    return f"""
SELECT period, mgmt_fee_usd, perf_fee_usd, net_interest_usd, revenue_usd
FROM {C.fq('v_revenue_monthly')} ORDER BY period"""


# ---- PRD Scene 3: full unit economics --------------------------------------------------
def unit_economics_full(period="2026-06"):
    return f"""
SELECT strategy, aum_usd, mgmt_fee_usd, perf_fee_usd, net_interest_usd, revenue_usd,
       cost_to_serve_usd, contribution_margin_usd, margin_pct, margin_bps_of_aum, cost_to_serve_bps
FROM {C.fq('v_unit_economics_full')}
WHERE period = '{period}' ORDER BY contribution_margin_usd DESC"""


def strategy_cost_lineage(strategy, period="2026-06"):
    s = strategy.replace("'", "''")
    return f"""
SELECT cost_category, basis, allocated_usd
FROM {C.fq('v_strategy_cost_lineage')}
WHERE period = '{period}' AND strategy = '{s}' ORDER BY allocated_usd DESC"""


# ---- PRD Scene 1: governed assumptions -------------------------------------------------
def assumptions():
    return f"""
SELECT assumption_id, category, name, value, prior_value, unit, owner, business_line, status,
       impact_usd, impact_bps, basis, comment, last_updated, version
FROM {C.fq('fact_assumption')} ORDER BY category, assumption_id"""


def assumption_detail(aid):
    a = aid.replace("'", "''")
    return f"""
SELECT component, driver, delta_usd, note
FROM {C.fq('fact_assumption_detail')}
WHERE assumption_id = '{a}' ORDER BY abs(delta_usd) DESC"""


def update_assumption(aid, value, status, comment):
    a = aid.replace("'", "''")
    st = (status or "pending").replace("'", "''")
    cm = (comment or "").replace("'", "''")
    return f"""
UPDATE {C.fq('fact_assumption')}
SET value = {float(value)}, status = '{st}', comment = '{cm}',
    version = version + 1, last_updated = date_format(current_date(), 'yyyy-MM-dd')
WHERE assumption_id = '{a}'"""


# ---- PRD Scene 4: scenarios ------------------------------------------------------------
def scenarios():
    return f"""
SELECT scenario, note, aum_delta_pct, perf_fee_mult_pct, cost_delta_pct,
       expense_ratio_bps, revenue_usd, opex_usd, avg_aum_usd
FROM {C.fq('v_scenarios')}"""


def agent_action_detail(aid):
    a = aid.replace("'", "''")
    return f"""
SELECT item, kind, amount_usd, note
FROM {C.fq('fact_agent_action_detail')}
WHERE action_id = '{a}' ORDER BY abs(amount_usd) DESC"""


def update_agent_action(action_id, status, reviewer, rationale):
    aid = action_id.replace("'", "''")
    st = status.replace("'", "''")
    rv = (reviewer or "").replace("'", "''")
    rn = (rationale or "").replace("'", "''")
    return f"""
UPDATE {C.fq('fact_agent_action')}
SET status = '{st}', reviewer = '{rv}', rationale = '{rn}', decided_at = current_timestamp()
WHERE action_id = '{aid}'"""
