-- ============================================================================
-- D1 · dim_bond — ~4 reference bonds per issuer (2y/5y/10y/30y tenors).
-- 44 issuers x 4 tenors = 176 bonds. bond_id PK, ticker FK -> dim_issuer.
-- Coupon synthesized from a base rate + tenor term premium + rating spread so
-- weaker credits (BA = BBB-) carry visibly higher coupons. Maturity anchored
-- off DEMO_AS_OF ({{demo_as_of}}). Idempotent CTAS.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.dim_bond
COMMENT 'Reference bonds: 4 tenor points (2y/5y/10y/30y) per issuer. PK=bond_id, FK ticker -> dim_issuer. Synthetic coupons reflect tenor + credit quality.'
AS
WITH tenors AS (
  SELECT * FROM VALUES
    (2,  'On-the-run 2Y'),
    (5,  'On-the-run 5Y'),
    (10, 'On-the-run 10Y'),
    (30, 'On-the-run 30Y')
  AS t(tenor_years, tenor_label)
),
rating_spread AS (
  -- approximate credit spread to add to the coupon, in pct, by S&P rating
  SELECT * FROM VALUES
    ('AAA',0.20),('AA+',0.30),('AA',0.40),('AA-',0.50),
    ('A+',0.65),('A',0.80),('A-',1.00),
    ('BBB+',1.30),('BBB',1.65),('BBB-',2.10),
    ('BB+',3.00),('BB',3.60),('BB-',4.30)
  AS r(rating, spread_pct)
)
SELECT
  concat(i.ticker, '_', cast(tn.tenor_years AS string), 'Y')          AS bond_id,
  i.ticker,
  tn.tenor_years,
  tn.tenor_label,
  -- base UST-like rate ~3.6% + term premium (0.04%/yr) + rating spread, rounded to 1/8
  round(3.60 + tn.tenor_years * 0.04 + coalesce(rs.spread_pct, 1.65), 3) AS coupon_pct,
  add_months(DATE'{{demo_as_of}}', tn.tenor_years * 12)                    AS maturity_date,
  1000.00                                                              AS face_value,
  'USD'                                                                AS currency,
  'reference'                                                          AS bond_kind
FROM {{ns}}.dim_issuer i
CROSS JOIN tenors tn
LEFT JOIN rating_spread rs ON rs.rating = i.credit_rating;

ALTER TABLE {{ns}}.dim_bond ALTER COLUMN bond_id COMMENT 'Synthetic bond id: <ticker>_<tenor>Y. PRIMARY KEY.';
ALTER TABLE {{ns}}.dim_bond ALTER COLUMN ticker COMMENT 'Issuer ticker — FK to dim_issuer.';
ALTER TABLE {{ns}}.dim_bond ALTER COLUMN tenor_years COMMENT 'Reference tenor in years (2/5/10/30).';
ALTER TABLE {{ns}}.dim_bond ALTER COLUMN coupon_pct COMMENT 'Annual coupon in percent (synthetic, reflects tenor + credit quality).';
ALTER TABLE {{ns}}.dim_bond ALTER COLUMN maturity_date COMMENT 'Maturity date = DEMO_AS_OF + tenor years.';
ALTER TABLE {{ns}}.dim_bond ALTER COLUMN face_value COMMENT 'Par/face value per bond (USD 1000 convention).';
