-- Dimensions: venues, instruments (10 asset classes aligned to ACME's franchise),
-- accounts (160, hero A0001 Meridian). Multi-asset breadth for realism.

INSERT OVERWRITE ${catalog}.${schema}.DimExchange VALUES
  ('CME','CME Group','XCME','NAM','Exchange'),
  ('CBOT','Chicago Board of Trade','XCBT','NAM','Exchange'),
  ('COMEX','COMEX','XCEC','NAM','Exchange'),
  ('NYMEX','NYMEX','XNYM','NAM','Exchange'),
  ('NASDAQ','Nasdaq','XNAS','NAM','Exchange'),
  ('NYSE','New York Stock Exchange','XNYS','NAM','Exchange'),
  ('ICE','Intercontinental Exchange','IFUS','NAM','Exchange'),
  ('EUREX','Eurex','XEUR','EMEA','Exchange'),
  ('LME','London Metal Exchange','XLME','EMEA','Exchange'),
  ('ASX','Australian Securities Exchange','XASX','APAC','Exchange'),
  ('B3','B3 - Brasil Bolsa Balcao','BVMF','LATAM','Exchange'),
  ('BYMA','Bolsas y Mercados Argentinos','XBUE','LATAM','Exchange'),
  ('MUREX','ACME OTC (Murex)','OTCX','NAM','OTC'),
  ('TALOS','ACME Digital (Talos)','CRYP','NAM','Crypto');

INSERT OVERWRITE ${catalog}.${schema}.DimInstrument VALUES
  -- Listed Derivatives (GMI futures & options clearing)
  ('LD_ES','ES','E-mini S&P 500','Listed Derivatives','Equity Index','','USD'),
  ('LD_NQ','NQ','E-mini Nasdaq 100','Listed Derivatives','Equity Index','','USD'),
  ('LD_YM','YM','E-mini Dow','Listed Derivatives','Equity Index','','USD'),
  ('LD_RTY','RTY','E-mini Russell 2000','Listed Derivatives','Equity Index','','USD'),
  ('LD_FESX','FESX','Euro Stoxx 50','Listed Derivatives','Equity Index','','EUR'),
  ('LD_WIN','WIN','Bovespa Mini','Listed Derivatives','Equity Index','','BRL'),
  ('LD_VX','VX','VIX Futures','Listed Derivatives','Volatility','','USD'),
  -- FX (G10)
  ('FX_EURUSD','EURUSD','Euro / US Dollar','FX','G10 Spot','','USD'),
  ('FX_USDJPY','USDJPY','US Dollar / Yen','FX','G10 Spot','','JPY'),
  ('FX_GBPUSD','GBPUSD','Sterling / US Dollar','FX','G10 Spot','','USD'),
  ('FX_AUDUSD','AUDUSD','Aussie / US Dollar','FX','G10 Spot','','USD'),
  ('FX_USDCAD','USDCAD','US Dollar / Loonie','FX','G10 Spot','','CAD'),
  ('FX_USDCHF','USDCHF','US Dollar / Swiss','FX','G10 Spot','','CHF'),
  -- EM FX (LATAM/EM strength)
  ('EM_USDBRL','USDBRL','US Dollar / Real','EM FX','EM Spot','','BRL'),
  ('EM_USDMXN','USDMXN','US Dollar / Peso','EM FX','EM Spot','','MXN'),
  ('EM_USDZAR','USDZAR','US Dollar / Rand','EM FX','EM Spot','','ZAR'),
  ('EM_USDTRY','USDTRY','US Dollar / Lira','EM FX','EM Spot','','TRY'),
  ('EM_USDINR','USDINR','US Dollar / Rupee','EM FX','EM Spot','','INR'),
  -- Rates
  ('RT_UST2','UST2Y','US Treasury 2Y','Rates','Govt Bond','','USD'),
  ('RT_UST10','UST10Y','US Treasury 10Y','Rates','Govt Bond','','USD'),
  ('RT_UST30','UST30Y','US Treasury 30Y','Rates','Govt Bond','','USD'),
  ('RT_BUND','BUND','German Bund 10Y','Rates','Govt Bond','','EUR'),
  ('RT_GILT','GILT','UK Gilt 10Y','Rates','Govt Bond','','GBP'),
  ('RT_SOFR','SOFR','SOFR Swap','Rates','Swap','','USD'),
  -- Fixed Income / Credit
  ('FI_IG','IGCDX','IG Credit Index','Fixed Income','Credit','','USD'),
  ('FI_HY','HYCDX','HY Credit Index','Fixed Income','Credit','','USD'),
  ('FI_EMD','EMSOV','EM Sovereign Debt','Fixed Income','Sovereign','','USD'),
  ('FI_CORP','USCORP','US Corporate Bonds','Fixed Income','Credit','','USD'),
  -- Equities (cash; HON/EMR/PH link to the filings layer)
  ('EQ_HON','HON','Honeywell International','Equities','Cash Equity','Industrials','USD'),
  ('EQ_EMR','EMR','Emerson Electric','Equities','Cash Equity','Industrials','USD'),
  ('EQ_PH','PH','Parker Hannifin','Equities','Cash Equity','Industrials','USD'),
  ('EQ_AAPL','AAPL','Apple','Equities','Cash Equity','Technology','USD'),
  ('EQ_MSFT','MSFT','Microsoft','Equities','Cash Equity','Technology','USD'),
  ('EQ_JPM','JPM','JPMorgan Chase','Equities','Cash Equity','Financials','USD'),
  ('EQ_XOM','XOM','Exxon Mobil','Equities','Cash Equity','Energy','USD'),
  -- Metals (precious + LME base)
  ('ME_XAU','XAU','Gold','Metals','Precious','','USD'),
  ('ME_XAG','XAG','Silver','Metals','Precious','','USD'),
  ('ME_XPT','XPT','Platinum','Metals','Precious','','USD'),
  ('ME_HG','HG','Copper','Metals','Base','','USD'),
  ('ME_ALU','ALU','Aluminium','Metals','Base','','USD'),
  ('ME_ZNC','ZNC','Zinc','Metals','Base','','USD'),
  ('ME_NIK','NIK','Nickel','Metals','Base','','USD'),
  -- Energy
  ('EN_WTI','WTI','WTI Crude','Energy','Oil','','USD'),
  ('EN_BRN','BRENT','Brent Crude','Energy','Oil','','USD'),
  ('EN_NG','NG','Natural Gas','Energy','Gas','','USD'),
  ('EN_HO','HO','Heating Oil','Energy','Refined','','USD'),
  ('EN_RB','RB','RBOB Gasoline','Energy','Refined','','USD'),
  ('EN_PWR','PWR','Power (PJM)','Energy','Power','','USD'),
  -- Agriculture (grains + softs — ACME strength)
  ('AG_ZC','ZC','Corn','Agriculture','Grains','','USD'),
  ('AG_ZW','ZW','Wheat','Agriculture','Grains','','USD'),
  ('AG_ZS','ZS','Soybeans','Agriculture','Grains','','USD'),
  ('AG_SB','SB','Sugar','Agriculture','Softs','','USD'),
  ('AG_KC','KC','Coffee','Agriculture','Softs','','USD'),
  ('AG_CT','CT','Cotton','Agriculture','Softs','','USD'),
  ('AG_CC','CC','Cocoa','Agriculture','Softs','','USD'),
  -- Digital Assets (Talos / Fireblocks)
  ('DA_BTC','BTC','Bitcoin','Digital Assets','Spot','','USD'),
  ('DA_ETH','ETH','Ethereum','Digital Assets','Spot','','USD'),
  ('DA_SOL','SOL','Solana','Digital Assets','Spot','','USD'),
  ('DA_XRP','XRP','XRP','Digital Assets','Spot','','USD');

INSERT OVERWRITE ${catalog}.${schema}.DimAccount
SELECT 'A0001' AS account_id, 'Meridian Capital' AS client_name, 'Hedge Fund' AS segment,
       'A. Chen' AS coverage_rep, 'NAM' AS region, 'Platinum' AS tier, date_sub(current_date(), 1400) AS onboarded_date
UNION ALL
SELECT concat('A', lpad(cast(id AS string),4,'0')) AS account_id,
  concat(
    element_at(array('Sterling','Ashford','Brookline','Cedar','Dunmore','Everest','Fairmont','Granite',
      'Harbor','Ironwood','Juniper','Kestrel','Lakeview','Monarch','Northgate','Oakmont','Pinnacle',
      'Quincy','Redstone','Summit','Thornton','Vanguard','Westbrook','York','Aldridge'),
      cast(pmod(id*7+3,25) AS int)+1), ' ',
    element_at(array('Capital','Asset Mgmt','Global Advisors','Partners','Investments','Securities',
      'Holdings','Trading','Markets','Fund Mgmt'), cast(pmod(id*3+1,10) AS int)+1)) AS client_name,
  element_at(array('Hedge Fund','Asset Manager','Bank','Corporate','Prop'), cast(pmod(id,5) AS int)+1) AS segment,
  element_at(array('A. Chen','M. Rossi','P. Okafor','S. Nguyen','J. Walsh','R. Patel','L. Moreau','D. Kim'),
    cast(pmod(id,8) AS int)+1) AS coverage_rep,
  element_at(array('NAM','EMEA','LATAM','APAC'), cast(pmod(id,4) AS int)+1) AS region,
  element_at(array('Platinum','Gold','Silver'), cast(pmod(id,3) AS int)+1) AS tier,
  date_sub(current_date(), cast(pmod(id*53,2000)+200 AS int)) AS onboarded_date
FROM range(2,161);
