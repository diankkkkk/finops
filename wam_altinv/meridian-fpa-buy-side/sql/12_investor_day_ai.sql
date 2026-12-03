-- =====================================================================================
-- Meridian FP&A — precomputed Investor Day CFO narrative (buy-side AWM voice), so the
-- "Prep Investor Day" flow reads instantly (no live ai_query / no multi-minute MAS call on
-- the button). Re-run to refresh. Replace {{CATALOG}}/{{SCHEMA}}.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

-- fact_investor_day_narrative — one row, the CFO financial-framework narrative in the voice
-- of a buy-side asset-management Investor Day (BlackRock / T. Rowe style): organic flows,
-- AUM & mix shift to alternatives, fee-rate defense vs passive compression, operating margin
-- & leverage, adjusted EPS, and capital return. Grounded strictly in the governed targets.
CREATE OR REPLACE TABLE fact_investor_day_narrative AS
WITH t AS (
  SELECT concat_ws('; ',
    collect_list(concat(metric, ': current ', cast(current_value as string), unit,
                        ' -> FY2029 base ', cast(base_target as string), unit,
                        ' (downside ', cast(downside_target as string), unit,
                        ', upside ', cast(upside_target as string), unit, '; ', framing, ')'))) AS target_lines
  FROM fact_investor_day_target
)
SELECT ai_query(
  'databricks-claude-sonnet-4-6',
  concat(
    'You are the CFO of Meridian Capital, a $190B AUM buy-side asset manager, presenting the ',
    'financial-framework section at an Investor Day to sell-side analysts and institutional ',
    'shareholders. Write in the measured, credible voice of a real top-tier asset-management ',
    'Investor Day (BlackRock / T. Rowe Price): confident but understated, precise, numbers-led. ',
    'TONE RULES — these are strict: (1) Never denigrate, compare to, or reference competitors ',
    'or "the industry" (no "while others...", "the rest of the industry", "watches theirs ',
    'erode"). (2) No hype, slogans, or self-congratulatory branding (no "the Meridian machine", ',
    '"compounding machine", "this is not a forecast, this is a pipeline"). (3) State targets as ',
    'objectives or ambitions, not certainties — use language a public-company CFO could defend ',
    'to analysts (e.g. "we are targeting", "our framework assumes", "we see a path to"). ',
    '(4) Plain, professional prose — no exclamation, no marketing adjectives. ',
    'Return ONLY a raw JSON object (no preamble, no markdown fence) with keys: ',
    '"equity_story" (2-3 sentences: who we are today at scale and the strategic thesis), ',
    '"growth_engine" (2-3 sentences: organic net flows + the mix shift to alternatives / ',
    'private markets as the AUM growth driver), ',
    '"fee_and_margin" (2-3 sentences: sustaining the effective fee rate through business mix, ',
    'and operating leverage supporting margin), ',
    '"capital_return" (2-3 sentences: the dividend + buyback framework and why it is durable ',
    'through the cycle), and ',
    '"pull_quotes" (array of exactly 3 SINGLE-SENTENCE lines, each at most ~22 words, restrained ',
    'and anchored to one governed number — the kind of concise line a CFO would put on a slide; ',
    'framed as objectives, not boasts, and never mentioning competitors or the industry). ',
    'Cite the governed numbers exactly; frame organic growth as the transition ',
    'from current net outflows toward a +5% through-the-cycle objective. Use ONLY these governed ',
    'targets, no invention: ', (SELECT target_lines FROM t)
  )
) AS narrative;
