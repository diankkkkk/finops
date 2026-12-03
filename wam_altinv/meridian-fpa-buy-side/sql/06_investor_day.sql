-- =====================================================================================
-- Meridian FP&A — Investor Day Studio: organic growth from flows, targets, and the
-- AI-generated Investor Day narrative (grounded ai_query). Replace {{CATALOG}}/{{SCHEMA}}.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- Firm flows + organic growth by month (organic growth = net flow / beginning AUM, annualized).
CREATE OR REPLACE VIEW v_flows_monthly AS
WITH f AS (
  SELECT period, to_date(concat(period,'-01')) AS period_date,
         SUM(gross_inflow_usd) AS gross_in, SUM(gross_outflow_usd) AS gross_out,
         SUM(net_flow_usd) AS net_flow
  FROM fact_flows GROUP BY period
),
a AS (SELECT period, SUM(aum_usd) AS aum FROM fact_aum GROUP BY period)
SELECT f.period, f.period_date, f.gross_in, f.gross_out, f.net_flow, a.aum,
       round(f.net_flow / a.aum * 12 * 100, 2) AS organic_growth_pct_annualized
FROM f JOIN a USING (period);

-- Flows by asset class (for the Investor Day segment story).
CREATE OR REPLACE VIEW v_flows_by_asset_class AS
SELECT fl.period, s.asset_class,
       SUM(fl.net_flow_usd) AS net_flow_usd,
       SUM(fl.gross_inflow_usd) AS gross_in_usd, SUM(fl.gross_outflow_usd) AS gross_out_usd
FROM fact_flows fl JOIN dim_fund f USING (fund_id) JOIN dim_strategy s USING (strategy)
GROUP BY fl.period, s.asset_class;

-- Investor Day targets passthrough.
CREATE OR REPLACE VIEW v_investor_day_targets AS
SELECT metric, unit, current_value, base_target, downside_target, upside_target,
       framing, source, horizon FROM fact_investor_day_target;

-- -------------------------------------------------------------------------------------
-- AI-generated Investor Day narrative — grounded in the actual targets so it can't invent.
-- Produces the CFO's financial-framework section + forward guidance in board/analyst prose.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_investor_day_narrative AS
WITH t AS (
  SELECT concat_ws('; ',
    collect_list(concat(metric, ': current ', cast(current_value as string), unit,
                        ' → FY2029 target ', cast(base_target as string), unit,
                        ' (', framing, ')'))) AS target_lines
  FROM fact_investor_day_target
)
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the CFO of Meridian Capital, a $180B AUM buy-side asset manager, drafting the ',
    'financial-framework section of an Investor Day presentation to sell-side analysts and ',
    'institutional shareholders. Write in confident, precise CFO prose (4 short paragraphs): ',
    '(1) the equity story and where we are today, (2) our multi-year financial framework to FY2029, ',
    '(3) how we defend margin and fee rate amid passive fee compression, (4) capital return and why ',
    'the plan is credible through the cycle. Use ONLY these governed targets, cite the numbers exactly, ',
    'and frame organic growth as the turnaround from current outflows to +5% through the cycle. Targets: ',
    (SELECT target_lines FROM t)
  )
) AS narrative;
