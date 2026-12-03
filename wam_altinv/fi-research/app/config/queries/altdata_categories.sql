-- S3 Boeing alt-data panel: the 6 categories (3 live hero signals + 3 illustrative).
SELECT sort_order, category, signal_name, is_live, status, why_it_matters
FROM state_street_demo_catalog.fi_demo.gold_altdata_categories
ORDER BY is_live DESC, sort_order
