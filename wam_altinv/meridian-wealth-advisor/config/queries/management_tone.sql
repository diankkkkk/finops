SELECT
  holding_id, source_type, section, section_order,
  positive_pct, neutral_pct, negative_pct,
  sentiment, section_note, earnings_date, year, quarter,
  quarter_label, prior_quarter_label, source_description
FROM {{SCHEMA_FQN}}.gold_app_management_tone
WHERE section IS NOT NULL
ORDER BY holding_id, source_type, section_order
