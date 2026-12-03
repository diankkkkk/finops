-- Single as-of period anchor for the entire app (fix #2).
-- All UI period labels and the backend as_of_date endpoint read from this row.
-- Update this row when the demo period changes; everything else propagates.

CREATE OR REPLACE TABLE fpa_demo_v2.gold.dim_as_of (
  as_of_date DATE,
  current_period_label STRING,
  fiscal_year STRING,
  fiscal_period STRING,
  week_start DATE,
  last_updated TIMESTAMP
) USING DELTA;

INSERT INTO fpa_demo_v2.gold.dim_as_of VALUES
  (DATE'2026-05-15', 'May MTD', 'FY2026', 'May', DATE'2026-05-04', current_timestamp());
