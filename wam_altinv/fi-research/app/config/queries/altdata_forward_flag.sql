-- S3 live forward signal: champion + alt-data scoring of the current window at as_of.
SELECT ticker, as_of, supplier_credit_stress, air_travel_demand, safety_sentiment,
       blended_bearish_z, status, forward_note
FROM state_street_demo_catalog.fi_demo.gold_altdata_forward_flag
