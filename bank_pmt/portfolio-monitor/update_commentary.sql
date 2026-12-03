-- Update mgmt_commentary_themes with ai_gen-powered summaries
-- Uses structured KPI data to generate contextual PE analyst commentary

UPDATE ironshore_capital_catalog.gold.mgmt_commentary_themes AS c
SET source_text_excerpt = ai_gen(
  CONCAT(
    'Write a single concise sentence (max 30 words) as a PE credit analyst commentary for ',
    c.company_name, ' regarding "', c.theme, '". Sentiment: ', c.sentiment,
    '. Use specific financial context: EBITDA margin ',
    CAST(k.ebitda_margin * 100 AS STRING), '%, leverage ',
    CAST(k.leverage AS STRING), 'x, interest coverage ',
    CAST(k.interest_coverage AS STRING), 'x. Reference actual numbers. No hedging language.'
  )
)
FROM ironshore_capital_catalog.gold.portfolio_kpis_quarterly AS k
WHERE c.company_id = k.company_id AND c.quarter = k.quarter
