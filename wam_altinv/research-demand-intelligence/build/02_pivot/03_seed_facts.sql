-- Facts: per-account asset-class trading profile (whitespace emerges), trades,
-- revenue, positions, balances, FX. Hero A0001 trades Futures/Equities/Commodities only.

-- which asset classes each account trades (drives whitespace)
CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.acct_class (
  account_id STRING, asset_class STRING
) USING DELTA;

INSERT OVERWRITE ${catalog}.${schema}.acct_class
SELECT a.account_id, c.asset_class
FROM (SELECT account_id, cast(substr(account_id,2) AS int) AS n FROM ${catalog}.${schema}.DimAccount) a
CROSS JOIN (VALUES
  ('Listed Derivatives',0),('FX',1),('EM FX',2),('Rates',3),('Fixed Income',4),
  ('Equities',5),('Metals',6),('Energy',7),('Agriculture',8),('Digital Assets',9)
) c(asset_class, ci)
-- hash() mixes account and class so trading profile is uncorrelated with the
-- segment assignment (which keys off id mod 5) — otherwise whole segments end up
-- never trading a class, zeroing out peer penetration.
WHERE (a.account_id = 'A0001' AND c.asset_class IN ('Listed Derivatives','Equities','Metals','Energy'))
   OR (a.account_id <> 'A0001' AND pmod(hash(a.n, c.ci), 10) < 4);

-- trades
INSERT OVERWRITE ${catalog}.${schema}.FactTrades
SELECT trade_id, account_id, instrument_id, exchange_id, asset_class, trade_date, side, quantity, price,
       notional_usd, round(notional_usd * (rand()*0.0003 + 0.00005), 2) AS revenue_usd
FROM (
  SELECT uuid() AS trade_id, ac.account_id, i.instrument_id, i.asset_class, d.dt AS trade_date,
    CASE i.asset_class
      WHEN 'Listed Derivatives' THEN element_at(array('CME','EUREX','B3'), cast(rand()*3 AS int)+1)
      WHEN 'FX'                 THEN 'MUREX'
      WHEN 'EM FX'              THEN element_at(array('MUREX','BYMA'), cast(rand()*2 AS int)+1)
      WHEN 'Rates'              THEN element_at(array('CME','EUREX'), cast(rand()*2 AS int)+1)
      WHEN 'Fixed Income'       THEN 'MUREX'
      WHEN 'Equities'           THEN element_at(array('NASDAQ','NYSE','ASX'), cast(rand()*3 AS int)+1)
      WHEN 'Metals'             THEN element_at(array('LME','COMEX'), cast(rand()*2 AS int)+1)
      WHEN 'Energy'             THEN element_at(array('ICE','NYMEX'), cast(rand()*2 AS int)+1)
      WHEN 'Agriculture'        THEN element_at(array('CBOT','B3'), cast(rand()*2 AS int)+1)
      WHEN 'Digital Assets'     THEN 'TALOS'
    END AS exchange_id,
    CASE WHEN rand()<0.5 THEN 'Buy' ELSE 'Sell' END AS side,
    cast(rand()*1000+10 AS bigint) AS quantity,
    round(rand()*500+10,2) AS price,
    round(rand()*4900000+100000,0) AS notional_usd
  FROM ${catalog}.${schema}.acct_class ac
  JOIN ${catalog}.${schema}.DimInstrument i ON i.asset_class = ac.asset_class
  CROSS JOIN (
    SELECT d AS dt FROM (SELECT explode(sequence(date_sub(current_date(),200), current_date(), interval 1 day)) AS d)
    WHERE dayofweek(d) NOT IN (1,7)
  ) d
  WHERE rand() < 0.10
);

-- revenue by client/product/month
INSERT OVERWRITE ${catalog}.${schema}.FactRevenue
SELECT account_id, asset_class AS product, trunc(trade_date,'MM') AS revenue_month, round(sum(revenue_usd),2) AS revenue_usd
FROM ${catalog}.${schema}.FactTrades
GROUP BY account_id, asset_class, trunc(trade_date,'MM');

-- positions snapshot
INSERT OVERWRITE ${catalog}.${schema}.FactPositions
SELECT ac.account_id, i.instrument_id, current_date() AS as_of_date,
       round(rand()*10000+100,0) AS quantity, round(rand()*9000000+100000,0) AS market_value_usd
FROM ${catalog}.${schema}.acct_class ac
JOIN ${catalog}.${schema}.DimInstrument i ON i.asset_class = ac.asset_class
WHERE rand() < 0.25;

-- balances snapshot
INSERT OVERWRITE ${catalog}.${schema}.FactBalances
SELECT account_id, current_date() AS as_of_date, 'USD' AS currency, round(rand()*50000000+1000000,0) AS balance_usd
FROM ${catalog}.${schema}.DimAccount;

-- fx rates (30d)
INSERT OVERWRITE ${catalog}.${schema}.FactExchangeRates
SELECT pair AS ccy_pair, dt AS rate_date, round(base * (1 + (rand()-0.5)*0.02), 4) AS rate
FROM (SELECT 'EURUSD' AS pair, 1.08 AS base UNION ALL SELECT 'USDJPY',150.0 UNION ALL SELECT 'GBPUSD',1.27 UNION ALL SELECT 'USDBRL',5.40) p
CROSS JOIN (SELECT explode(sequence(date_sub(current_date(),30), current_date(), interval 1 day)) AS dt);
