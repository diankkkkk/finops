-- ACME AI Demo Suite — Phase 0: populate shared foundation (silver)
-- Idempotent: uses INSERT OVERWRITE so re-running fully refreshes.
-- Generated entirely in Spark SQL on the serverless warehouse.

-- ---------------------------------------------------------------------
-- client_master — 150 deterministic synthetic institutional clients
-- Hero clients: CL0001 (cross-sell hero), CL0002 (churn hero)
-- ---------------------------------------------------------------------
INSERT OVERWRITE ${catalog}.${schema}.client_master
SELECT
  concat('CL', lpad(cast(id AS string), 4, '0'))                                   AS client_id,
  concat(
    element_at(array('Meridian','Sterling','Ashford','Brookline','Cedar','Dunmore',
                     'Everest','Fairmont','Granite','Harbor','Ironwood','Juniper',
                     'Kestrel','Lakeview','Monarch','Northgate','Oakmont','Pinnacle',
                     'Quincy','Redstone','Summit','Thornton','Vanguard','Westbrook','York'),
               cast(pmod(id * 7 + 3, 25) AS int) + 1),
    ' ',
    element_at(array('Capital','Asset Management','Global Advisors','Partners',
                     'Investments','Securities','Holdings','Trading','Markets','Fund Management'),
               cast(pmod(id * 3 + 1, 10) AS int) + 1)
  )                                                                                AS client_name,
  element_at(array('Hedge Fund','Asset Manager','Corporate'), cast(pmod(id, 3) AS int) + 1) AS segment,
  element_at(array('A. Chen','M. Rossi','P. Okafor','S. Nguyen','J. Walsh','R. Patel','L. Moreau','D. Kim'),
             cast(pmod(id, 8) AS int) + 1)                                         AS primary_coverage_rep,
  date_sub(current_date(), cast(pmod(id * 53, 2200) + 200 AS int))                 AS relationship_start_date
FROM range(1, 151);

-- ---------------------------------------------------------------------
-- client_flow_executions — realistic FIX-style flow, ~6 months, weekdays
-- Cross join clients x weekdays x products, randomly sparsified.
-- Equities / Fixed Income rows carry an industrial ticker so the
-- covered-name flow signal (HON/EMR/PH) can aggregate from here.
-- ---------------------------------------------------------------------
INSERT OVERWRITE ${catalog}.${schema}.client_flow_executions
WITH dates AS (
  SELECT d AS dt
  FROM (SELECT explode(sequence(date_sub(current_date(), 180), current_date(), interval 1 day)) AS d)
  WHERE dayofweek(d) NOT IN (1, 7)          -- exclude Sat/Sun
),
products AS (
  SELECT explode(array('FX','Fixed Income','Commodities','Equities','Prime')) AS product
),
clients AS (
  SELECT client_id FROM ${catalog}.${schema}.client_master
)
SELECT
  uuid()                                                                          AS exec_id,
  c.client_id,
  CASE WHEN p.product IN ('Equities','Fixed Income')
       THEN element_at(array('HON','EMR','PH','GE','MMM','ITW','ETN','DOV','ROK','PNR'),
                       cast(rand() * 10 AS int) + 1)
       ELSE NULL END                                                              AS ticker,
  p.product,
  CASE WHEN rand() < 0.5 THEN 'Buy' ELSE 'Sell' END                              AS side,
  cast(rand() * 9500 + 500 AS bigint)                                            AS qty,
  round(rand() * 40 + 0.5, 2)                                                     AS notional_mm,
  cast(d.dt AS timestamp) + make_interval(0, 0, 0, 0, cast(rand() * 8 + 8 AS int), cast(rand() * 59 AS int), 0) AS exec_ts,
  element_at(array('ACME','EBS','Refinitiv','Bloomberg','MarketAxess','Tradeweb'),
             cast(rand() * 6 AS int) + 1)                                         AS venue,
  CASE WHEN rand() < 0.4 THEN uuid() ELSE NULL END                               AS rfq_id
FROM clients c
CROSS JOIN dates d
CROSS JOIN products p
WHERE rand() < 0.18;                          -- sparsify to ~realistic volume
