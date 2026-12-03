-- ============================================================================
-- D3 · silver_issuer_spread_daily — THE foundation table. Per-issuer daily OAS,
-- decomposed into base(rating) + sector + macro-beta*(BBB OAS deviation) +
-- event arc + smooth idiosyncratic. Boeing arc baked in; MSFT flat (control).
--
-- Boeing timeline (resolved): door-plug +42bps (2024-Q1), escalating pressure
-- +110bps across 2025-Q3 (CreditWatch negative, still BBB-), then the IG->HY
-- DOWNGRADE fires on DEMO_AS_OF ({{demo_as_of}}) = the "fresh escalation" with a
-- final-week spread jump. (Rating crossing modeled in bronze_rating_actions.)
-- Idiosyncratic term is SMOOTH (sinusoid) so window deltas are clean.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.silver_issuer_spread_daily
COMMENT 'Per-issuer daily option-adjusted spread (bps) with decomposed components. Foundation for signals, watchlist, factor model. BA carries the engineered door-plug/fallen-angel/fresh-escalation arc; MSFT is the flat control.'
AS
WITH rating_map AS (
  SELECT * FROM VALUES
    ('AAA',35,0.05),('AA+',45,0.08),('AA',52,0.10),('AA-',58,0.12),
    ('A+',72,0.14),('A',85,0.16),('A-',98,0.18),
    ('BBB+',120,0.24),('BBB',145,0.30),('BBB-',175,0.40),
    ('BB+',300,0.60),('BB',360,0.70),('BB-',430,0.80)
  AS r(rating, base_oas, beta)
),
sector_map AS (
  SELECT * FROM VALUES
    ('Financials',5.0),('Industrials',12.0),('TMT',-8.0),
    ('Energy',0.0),('Utilities',-6.0),('Private Credit',45.0)
  AS s(sector, sector_adj)
),
mb AS (SELECT avg(bbb_oas_bps) AS mean_bbb FROM {{ns}}.bronze_macro_daily),
comp AS (
  SELECT
    i.ticker,
    d.date_key,
    i.sector,
    i.credit_rating,
    CAST(rm.base_oas AS DOUBLE)                                  AS base_component,
    sm.sector_adj                                               AS sector_component,
    ROUND(rm.beta * (mac.bbb_oas_bps - mb.mean_bbb), 2)         AS macro_component,
    -- event arc (BA only); arc magnitudes calibrated so the realized total
    -- move matches talking points net of market beta (door-plug +42, fallen-
    -- angel +110, fresh-escalation final week)
    ROUND(
      CASE
        WHEN i.ticker <> 'BA' THEN 0.0
        WHEN d.date_key <  DATE'2024-01-05' THEN 0.0
        WHEN d.date_key <= DATE'2024-02-29' THEN 55.5 * datediff(d.date_key, DATE'2024-01-05') / datediff(DATE'2024-02-29', DATE'2024-01-05')
        WHEN d.date_key <= DATE'2025-08-31' THEN 55.5
        WHEN d.date_key <= DATE'2025-10-31' THEN 55.5 + 110.0 * datediff(d.date_key, DATE'2025-09-01') / datediff(DATE'2025-10-31', DATE'2025-09-01')
        WHEN d.date_key <= DATE'2026-05-26' THEN 165.5
        ELSE 165.5 + 28.0 * datediff(d.date_key, DATE'2026-05-26') / datediff(DATE'{{demo_as_of}}', DATE'2026-05-26')
      END, 2)                                                    AS event_component,
    -- smooth idiosyncratic term, amplitude ~3% of base, per-issuer phase
    ROUND(greatest(1.0, rm.base_oas * 0.03)
          * sin(datediff(d.date_key, DATE'{{start_date}}')/30.0
                + pmod(abs(hash(i.ticker)), 628)/100.0), 2)       AS idio_component
  FROM {{ns}}.dim_issuer i
  CROSS JOIN {{ns}}.dim_date d
  JOIN {{ns}}.bronze_macro_daily mac ON mac.date_key = d.date_key
  JOIN rating_map rm ON rm.rating = i.credit_rating
  JOIN sector_map sm ON sm.sector = i.sector
  CROSS JOIN mb
)
SELECT
  ticker, date_key, sector, credit_rating,
  base_component, sector_component, macro_component, event_component, idio_component,
  GREATEST(5.0, ROUND(base_component + sector_component + macro_component
                      + event_component + idio_component, 2))    AS oas_bps
FROM comp;

ALTER TABLE {{ns}}.silver_issuer_spread_daily ALTER COLUMN ticker COMMENT 'Issuer ticker — FK to dim_issuer.';
ALTER TABLE {{ns}}.silver_issuer_spread_daily ALTER COLUMN date_key COMMENT 'Trading day — FK to dim_date.';
ALTER TABLE {{ns}}.silver_issuer_spread_daily ALTER COLUMN oas_bps COMMENT 'Issuer option-adjusted spread (bps) = sum of the component columns, floored at 5.';
ALTER TABLE {{ns}}.silver_issuer_spread_daily ALTER COLUMN event_component COMMENT 'Engineered credit-event arc (bps), BA only. Calibrated so the REALIZED total spread move matches talking points net of market beta: door-plug +42, fallen-angel +110, fresh-escalation final week (arc magnitudes 55.5/110/28 offset concurrent market moves).';
ALTER TABLE {{ns}}.silver_issuer_spread_daily ALTER COLUMN macro_component COMMENT 'Cyclical component = credit beta * (BBB OAS - period mean).';
