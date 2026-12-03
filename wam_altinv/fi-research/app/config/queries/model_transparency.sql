-- FM transparency strip: which foundation model handled each extraction task.
SELECT 'Covenant & tone extraction' AS stage, model_card AS model, COUNT(*) AS n
FROM state_street_demo_catalog.fi_demo.silver_extracted_sentiment
WHERE model_card IS NOT NULL GROUP BY model_card
UNION ALL
SELECT 'Event classification' AS stage, model_card AS model, COUNT(*) AS n
FROM state_street_demo_catalog.fi_demo.silver_categorized_events
WHERE model_card IS NOT NULL GROUP BY model_card
