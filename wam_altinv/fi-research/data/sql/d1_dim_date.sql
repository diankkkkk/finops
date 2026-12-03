-- ============================================================================
-- D1 · dim_date — trading calendar {{start_date}} -> DEMO_AS_OF ({{demo_as_of}}).
-- Business days only (Mon-Fri). Flags: is_fomc_day (real FOMC meeting end
-- dates), is_demo_today ({{demo_as_of}}). Everything downstream joins on date_key.
-- NOTE: market holidays are not removed (Mon-Fri approximation) — refine later
-- if curve realism needs it; story checks only require a gap-free weekday spine.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.dim_date
COMMENT 'Trading calendar {{start_date}}..{{demo_as_of}} (Mon-Fri). Flags FOMC meeting days and the demo "today". Join key date_key.'
AS
WITH all_days AS (
  SELECT explode(sequence(DATE'{{start_date}}', DATE'{{demo_as_of}}', INTERVAL 1 DAY)) AS d
),
fomc AS (
  SELECT col AS d FROM (
    SELECT explode(array(
      -- 2023
      DATE'2023-02-01',DATE'2023-03-22',DATE'2023-05-03',DATE'2023-06-14',
      DATE'2023-07-26',DATE'2023-09-20',DATE'2023-11-01',DATE'2023-12-13',
      -- 2024
      DATE'2024-01-31',DATE'2024-03-20',DATE'2024-05-01',DATE'2024-06-12',
      DATE'2024-07-31',DATE'2024-09-18',DATE'2024-11-07',DATE'2024-12-18',
      -- 2025
      DATE'2025-01-29',DATE'2025-03-19',DATE'2025-05-07',DATE'2025-06-18',
      DATE'2025-07-30',DATE'2025-09-17',DATE'2025-10-29',DATE'2025-12-10',
      -- 2026 (through DEMO_AS_OF)
      DATE'2026-01-28',DATE'2026-03-18',DATE'2026-04-29'
    )) AS col
  )
)
SELECT
  ad.d                                              AS date_key,
  year(ad.d)                                        AS yr,
  quarter(ad.d)                                     AS qtr,
  month(ad.d)                                       AS mo,
  dayofweek(ad.d)                                   AS dow,           -- 1=Sun..7=Sat
  date_format(ad.d, 'EEEE')                         AS day_name,
  (f.d IS NOT NULL)                                 AS is_fomc_day,
  (ad.d = DATE'{{demo_as_of}}')                         AS is_demo_today
FROM all_days ad
LEFT JOIN fomc f ON f.d = ad.d
WHERE dayofweek(ad.d) NOT IN (1, 7)                 -- drop Sat/Sun
ORDER BY date_key;

ALTER TABLE {{ns}}.dim_date ALTER COLUMN date_key COMMENT 'Trading date (business day). Join key for all daily tables.';
ALTER TABLE {{ns}}.dim_date ALTER COLUMN is_fomc_day COMMENT 'TRUE on FOMC meeting end dates (FOMC docs in D2 link here).';
ALTER TABLE {{ns}}.dim_date ALTER COLUMN is_demo_today COMMENT 'TRUE only on DEMO_AS_OF ({{demo_as_of}}) — the demo "today".';
