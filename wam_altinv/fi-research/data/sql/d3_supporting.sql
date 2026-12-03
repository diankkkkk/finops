-- ============================================================================
-- D3 · Supporting derived tables (consistent with silver_issuer_spread_daily):
--   bronze_bond_pricing_daily, bronze_cds_daily, bronze_equity_daily,
--   silver_bond_curve_daily, silver_distance_to_default_daily.
-- All keyed on (ticker, date_key). BA's deterioration propagates: wider bond
-- OAS, higher CDS, falling equity, lower distance-to-default / higher PD.
-- ============================================================================

-- 1) Per-bond daily pricing ---------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.bronze_bond_pricing_daily
COMMENT 'Per-bond daily pricing: yield, OAS, z-spread, modified duration, DV01, convexity. Issuer OAS + tenor adjustment off silver_issuer_spread_daily.'
AS
SELECT
  b.bond_id, b.ticker, d.date_key, b.tenor_years, b.coupon_pct,
  ROUND(s.oas_bps + (b.tenor_years - 5) * 0.8, 2)                                   AS bond_oas_bps,
  ROUND(CASE b.tenor_years
          WHEN 2 THEN m.ust_2y_pct
          WHEN 5 THEN m.ust_2y_pct + 0.375*(m.ust_10y_pct - m.ust_2y_pct)
          WHEN 10 THEN m.ust_10y_pct
          ELSE m.ust_10y_pct + 0.30 END
        + (s.oas_bps + (b.tenor_years - 5)*0.8)/100.0, 3)                           AS ytm_pct,
  CASE b.tenor_years WHEN 2 THEN 1.9 WHEN 5 THEN 4.5 WHEN 10 THEN 8.2 ELSE 17.5 END AS modified_duration,
  ROUND(s.oas_bps + (b.tenor_years - 5)*0.8 + 3, 2)                                 AS z_spread_bps,
  ROUND(100 - (CASE b.tenor_years
                 WHEN 2 THEN m.ust_2y_pct
                 WHEN 5 THEN m.ust_2y_pct + 0.375*(m.ust_10y_pct - m.ust_2y_pct)
                 WHEN 10 THEN m.ust_10y_pct
                 ELSE m.ust_10y_pct + 0.30 END
               + (s.oas_bps + (b.tenor_years-5)*0.8)/100.0 - b.coupon_pct)
             * (CASE b.tenor_years WHEN 2 THEN 1.9 WHEN 5 THEN 4.5 WHEN 10 THEN 8.2 ELSE 17.5 END), 3) AS clean_price,
  ROUND((CASE b.tenor_years WHEN 2 THEN 1.9 WHEN 5 THEN 4.5 WHEN 10 THEN 8.2 ELSE 17.5 END)
        * 100 / 10000.0, 4)                                                          AS dv01,
  ROUND(POWER(CASE b.tenor_years WHEN 2 THEN 1.9 WHEN 5 THEN 4.5 WHEN 10 THEN 8.2 ELSE 17.5 END, 2)/100.0, 3) AS convexity
FROM {{ns}}.dim_bond b
JOIN {{ns}}.silver_issuer_spread_daily s ON s.ticker = b.ticker
JOIN {{ns}}.dim_date d ON d.date_key = s.date_key
JOIN {{ns}}.bronze_macro_daily m ON m.date_key = d.date_key;

-- 2) Per-issuer 5y CDS + CDS-bond basis --------------------------------------
CREATE OR REPLACE TABLE {{ns}}.bronze_cds_daily
COMMENT 'Per-issuer daily 5y CDS spread and CDS-bond basis (bps). CDS tracks cash OAS with a small negative basis.'
AS
SELECT
  s.ticker, s.date_key,
  ROUND(s.oas_bps * 0.92 + 4, 2)                       AS cds_5y_bps,
  ROUND(s.oas_bps * 0.92 + 4 - s.oas_bps, 2)           AS cds_bond_basis_bps
FROM {{ns}}.silver_issuer_spread_daily s;

-- 3) Per-issuer daily equity --------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.bronze_equity_daily
COMMENT 'Per-issuer daily equity: price, return, 20d realized vol (annualized), implied vol. BA drifts down across the credit arc.'
AS
WITH px AS (
  SELECT
    i.ticker, d.date_key,
    ROUND((50 + pmod(abs(hash(i.ticker)), 400))
          * (1 + 0.08*sin(datediff(d.date_key, DATE'{{start_date}}')/45.0 + pmod(abs(hash(i.ticker)),628)/100.0))
          * CASE WHEN i.ticker='BA'
                 THEN (1 - 0.00030*greatest(0, datediff(d.date_key, DATE'2024-01-05')))
                 ELSE (1 + 0.00005*datediff(d.date_key, DATE'{{start_date}}')) END, 2) AS price
  FROM {{ns}}.dim_issuer i
  JOIN {{ns}}.dim_date d
),
ret AS (
  SELECT ticker, date_key, price,
    price/NULLIF(LAG(price) OVER (PARTITION BY ticker ORDER BY date_key),0) - 1 AS daily_return
  FROM px
)
SELECT
  ticker, date_key, price,
  ROUND(coalesce(daily_return,0), 5)                                                          AS daily_return,
  ROUND(coalesce(stddev(daily_return) OVER (PARTITION BY ticker ORDER BY date_key ROWS BETWEEN 19 PRECEDING AND CURRENT ROW),0)
        * sqrt(252) * 100, 2)                                                                 AS realized_vol_20d_pct,
  ROUND(coalesce(stddev(daily_return) OVER (PARTITION BY ticker ORDER BY date_key ROWS BETWEEN 19 PRECEDING AND CURRENT ROW),0)
        * sqrt(252) * 100 * 1.1, 2)                                                           AS implied_vol_pct
FROM ret;

-- 4) Per-issuer daily credit curve (from bond pricing) ------------------------
CREATE OR REPLACE TABLE {{ns}}.silver_bond_curve_daily
COMMENT 'Per-issuer daily credit curve: OAS at 2/5/10/30y, 2s10s slope, and curvature (butterfly).'
AS
SELECT
  ticker, date_key,
  ROUND(MAX(CASE WHEN tenor_years=2  THEN bond_oas_bps END),2) AS oas_2y_bps,
  ROUND(MAX(CASE WHEN tenor_years=5  THEN bond_oas_bps END),2) AS oas_5y_bps,
  ROUND(MAX(CASE WHEN tenor_years=10 THEN bond_oas_bps END),2) AS oas_10y_bps,
  ROUND(MAX(CASE WHEN tenor_years=30 THEN bond_oas_bps END),2) AS oas_30y_bps,
  ROUND(MAX(CASE WHEN tenor_years=10 THEN bond_oas_bps END) - MAX(CASE WHEN tenor_years=2 THEN bond_oas_bps END),2) AS slope_2s10s_bps,
  ROUND(2*MAX(CASE WHEN tenor_years=5 THEN bond_oas_bps END) - MAX(CASE WHEN tenor_years=2 THEN bond_oas_bps END) - MAX(CASE WHEN tenor_years=10 THEN bond_oas_bps END),2) AS curvature_bps
FROM {{ns}}.bronze_bond_pricing_daily
GROUP BY ticker, date_key;

-- 5) Per-issuer Merton-lite distance-to-default + 1y PD -----------------------
CREATE OR REPLACE TABLE {{ns}}.silver_distance_to_default_daily
COMMENT 'Merton-lite distance-to-default and 1y default probability per issuer/day. DD falls / PD rises as issuer OAS widens (BA deteriorates into demo day).'
AS
SELECT
  s.ticker, s.date_key, s.oas_bps,
  ROUND(GREATEST(0.30, 7.5 - s.oas_bps/45.0), 3)                       AS distance_to_default,
  ROUND(1.0/(1.0 + exp(1.5 * GREATEST(0.30, 7.5 - s.oas_bps/45.0))), 5) AS pd_1y
FROM {{ns}}.silver_issuer_spread_daily s;
