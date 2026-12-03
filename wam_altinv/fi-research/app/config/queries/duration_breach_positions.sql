-- S2 the 3 Treasuries that rolled off (position-level driver of the duration breach).
SELECT position_id, instrument, par_musd, modified_duration, duration_contribution_yrs,
       rolled_off_date, replacement_status, sort_order
FROM state_street_demo_catalog.fi_demo.gold_duration_breach_positions
ORDER BY sort_order
