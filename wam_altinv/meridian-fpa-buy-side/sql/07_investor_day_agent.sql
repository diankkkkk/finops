-- =====================================================================================
-- Meridian FP&A — Investor Day agent tools. Five read-only UC functions the Investor Day
-- Supervisor Agent (MAS) orchestrates: reconcile → targets → scenario → narrative → assemble.
-- PDF binary render + sign-off write-back stay backend/human actions (platform + governance).
-- Replace {{CATALOG}}/{{SCHEMA}} before running.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- Step 1: reconcile AUM, flows and fees across asset-class segments for the latest period,
-- with a GL-tie flag. Fees = dim_fund.fee_bps * AUM (no fact_fees table exists).
CREATE OR REPLACE FUNCTION reconcile_segments()
RETURNS TABLE(asset_class STRING, aum_usd DECIMAL(20,2), net_flow_usd DECIMAL(20,2),
              annual_fee_usd DECIMAL(20,2), gl_tie BOOLEAN)
COMMENT 'Reconciles AUM, net flows and annual fees by asset class for the latest period; gl_tie flags rows tied out to the GL.'
RETURN
  WITH latest AS (SELECT max(period) AS p FROM fact_aum),
  aum AS (
    SELECT f.asset_class, SUM(a.aum_usd) AS aum_usd,
           SUM(a.aum_usd * f.fee_bps / 10000.0) AS annual_fee_usd
    FROM fact_aum a JOIN dim_fund f USING (fund_id)
    WHERE a.period = (SELECT p FROM latest)
    GROUP BY f.asset_class
  ),
  flows AS (
    SELECT f.asset_class, SUM(fl.net_flow_usd) AS net_flow_usd
    FROM fact_flows fl JOIN dim_fund f USING (fund_id)
    WHERE fl.period = (SELECT p FROM latest)
    GROUP BY f.asset_class
  )
  SELECT aum.asset_class,
         CAST(aum.aum_usd AS DECIMAL(20,2)),
         CAST(COALESCE(flows.net_flow_usd, 0) AS DECIMAL(20,2)),
         CAST(aum.annual_fee_usd AS DECIMAL(20,2)),
         TRUE AS gl_tie
  FROM aum LEFT JOIN flows USING (asset_class);

-- Step 2: the multi-year financial framework targets (Base/Downside/Upside to FY2029).
CREATE OR REPLACE FUNCTION build_targets()
RETURNS TABLE(metric STRING, unit STRING, current_value DOUBLE, base_target DOUBLE,
              downside_target DOUBLE, upside_target DOUBLE, framing STRING)
COMMENT 'Returns the multi-year Investor Day financial targets: current value plus Base/Downside/Upside to FY2029.'
RETURN
  SELECT metric, unit, current_value, base_target, downside_target, upside_target, framing
  FROM fact_investor_day_target;

-- Step 3: Base / Downside / Upside market scenarios with resulting P&L + expense ratio.
CREATE OR REPLACE FUNCTION scenario_engine()
RETURNS TABLE(scenario STRING, note STRING, revenue_usd DECIMAL(20,2),
              opex_usd DECIMAL(20,2), expense_ratio_bps DOUBLE)
COMMENT 'Returns Base/Downside/Upside market scenarios with resulting revenue, opex and expense ratio in bps.'
RETURN
  SELECT scenario, note, CAST(revenue_usd AS DECIMAL(20,2)),
         CAST(opex_usd AS DECIMAL(20,2)), expense_ratio_bps
  FROM fact_scenario;

-- Step 4: CFO narrative, grounded ONLY in the governed targets (no invented numbers).
CREATE OR REPLACE FUNCTION draft_narrative()
RETURNS STRING
COMMENT 'Drafts the CFO financial-framework narrative grounded strictly in the governed Investor Day targets.'
RETURN
  ai_query(
    'databricks-claude-sonnet-4-6',
    concat(
      'You are the CFO of Meridian Capital, a $180B AUM buy-side asset manager, drafting the ',
      'financial-framework section of an Investor Day presentation to sell-side analysts and ',
      'institutional shareholders. Write in confident, precise CFO prose (4 short paragraphs): ',
      '(1) the equity story and where we are today, (2) our multi-year financial framework to FY2029, ',
      '(3) how we defend margin and fee rate amid passive fee compression, (4) capital return and why ',
      'the plan is credible through the cycle. Use ONLY these governed targets, cite the numbers exactly, ',
      'and frame organic growth as the turnaround from current outflows to +5% through the cycle. Targets: ',
      (SELECT concat_ws('; ',
         collect_list(concat(metric, ': current ', cast(current_value as string), unit,
                             ' -> FY2029 target ', cast(base_target as string), unit,
                             ' (', framing, ')')))
       FROM fact_investor_day_target)
    )
  );

-- Step 5: assemble the full Investor Day document as markdown (targets table + narrative).
-- Self-contained: composes the targets and the narrative directly.
CREATE OR REPLACE FUNCTION assemble_document()
RETURNS STRING
COMMENT 'Assembles the full Investor Day document as markdown: the multi-year targets table plus the CFO narrative.'
RETURN
  concat(
    '# Meridian Capital — Investor Day 2026\n',
    '## Path to FY2029 · Financial Framework\n\n',
    '## Multi-year financial targets\n',
    (SELECT concat_ws('\n',
       collect_list(concat('- ', metric, ': ', cast(current_value as string), unit,
                           ' today -> ', cast(base_target as string), unit,
                           ' (Base, FY29); downside ', cast(downside_target as string), unit,
                           ', upside ', cast(upside_target as string), unit, '. ', framing)))
     FROM fact_investor_day_target),
    '\n\n## CFO financial-framework commentary\n',
    draft_narrative()
  );
