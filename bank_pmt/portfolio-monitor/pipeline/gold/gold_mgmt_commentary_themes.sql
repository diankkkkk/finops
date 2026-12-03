-- Gold: Cross-portfolio NLP theme extraction with sentiment analysis
-- Built FROM silver.extracted_commentary + silver.deals for company metadata
CREATE OR REFRESH MATERIALIZED VIEW ironshore_capital_catalog.gold.mgmt_commentary_themes
COMMENT 'Management commentary themes with cross-portfolio sentiment - built from AI-extracted NLP data'
CLUSTER BY (quarter, company_id)
AS
SELECT
  ec.company_id,
  ec.company_name,
  d.sector,
  d.fund_name,
  ec.quarter,
  ec.quarter_end_date,
  ec.theme,
  ec.sentiment,
  ec.confidence_score,
  ec.source_text_excerpt,
  ec.source_document,
  ec.source_page,
  d.deal_lead AS deal_team_lead,
  ec.theme_category,
  ec.sentiment_score
FROM ironshore_capital_catalog.silver.extracted_commentary ec
LEFT JOIN ironshore_capital_catalog.silver.deals d
  ON ec.company_name = d.account_name
  AND d.stage = 'Signed/Closed';
