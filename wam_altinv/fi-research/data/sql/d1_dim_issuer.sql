-- ============================================================================
-- D1 · dim_issuer — the canonical issuer dimension (join glue for the whole demo)
-- Namespace: {{ns}}  (single greenfield schema)
-- 44 names: 28 corporate issuers (seeded from legacy research_accelerator
-- reference data) + 16 BDCs / private-credit names (KKR/PC realism filler).
-- Ticker is the PK and the join key everywhere. BA = hero, MSFT = control.
-- Idempotent: CREATE SCHEMA IF NOT EXISTS + CREATE OR REPLACE TABLE.
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS {{ns}}
  COMMENT 'FI Research Intelligence demo — single greenfield schema. Boeing is the protagonist credit across all four screens; MSFT is the stable control.';

CREATE OR REPLACE TABLE {{ns}}.dim_issuer (
  ticker        STRING  COMMENT 'Issuer ticker — PRIMARY KEY and the join key used across every table in fi_demo.',
  issuer_name   STRING  COMMENT 'Legal/common issuer name.',
  sector        STRING  COMMENT 'Coverage sector: Financials, Industrials, TMT, Energy, Utilities, or Private Credit (BDCs).',
  credit_rating STRING  COMMENT 'Current long-term issuer credit rating (S&P scale, e.g. AAA..BBB-..BB+).',
  rating_agency STRING  COMMENT 'Rating agency the credit_rating is quoted on.',
  ceo           STRING  COMMENT 'Chief Executive Officer (reference; NULL where not tracked for filler names).',
  cfo           STRING  COMMENT 'Chief Financial Officer (reference; NULL where not tracked for filler names).',
  hq            STRING  COMMENT 'Headquarters location (City, State).',
  is_bdc        BOOLEAN COMMENT 'TRUE for the 16 BDC / private-credit names (KKR/PC realism filler).',
  is_control    BOOLEAN COMMENT 'TRUE for the demo control name (MSFT) which stays flat / zero-alert throughout.'
)
USING DELTA
COMMENT 'Canonical issuer dimension — 44 names. PK=ticker. BA (Boeing) is the hero credit; MSFT is the control. All bonds, pricing, signals, holdings and strategies resolve to a row here.';

INSERT INTO {{ns}}.dim_issuer VALUES
-- Financials (7)
('BAC','Bank of America Corporation','Financials','A-','S&P','Brian Moynihan','Alastair Borthwick','Charlotte, NC',false,false),
('BLK','BlackRock, Inc.','Financials','AA-','S&P','Larry Fink','Martin Small','New York, NY',false,false),
('C','Citigroup Inc.','Financials','BBB+','S&P','Jane Fraser','Mark Mason','New York, NY',false,false),
('GS','Goldman Sachs Group, Inc.','Financials','A+','S&P','David Solomon','Denis Coleman','New York, NY',false,false),
('JPM','JPMorgan Chase & Co.','Financials','A+','S&P','Jamie Dimon','Jeremy Barnum','New York, NY',false,false),
('MET','MetLife, Inc.','Financials','A-','S&P','Michel Khalaf','John McCallion','New York, NY',false,false),
('WFC','Wells Fargo & Company','Financials','A-','S&P','Charlie Scharf','Mike Santomassimo','San Francisco, CA',false,false),
-- Industrials (7) — BA is the hero
('BA','Boeing Company','Industrials','BBB-','S&P','Kelly Ortberg','Brian West','Arlington, VA',false,false),
('CAT','Caterpillar Inc.','Industrials','A','S&P','Jim Umpleby','Andrew Bonfield','Irving, TX',false,false),
('FDX','FedEx Corporation','Industrials','BBB','S&P','Raj Subramaniam','John Dietrich','Memphis, TN',false,false),
('GE','GE Aerospace','Industrials','BBB+','S&P','Larry Culp','Rahul Ghai','Cincinnati, OH',false,false),
('HON','Honeywell International Inc.','Industrials','A','S&P','Vimal Kapur','Greg Lewis','Charlotte, NC',false,false),
('LMT','Lockheed Martin Corporation','Industrials','A-','S&P','Jim Taiclet','Jay Malave','Bethesda, MD',false,false),
('UPS','United Parcel Service, Inc.','Industrials','A-','S&P','Carol Tomé','Brian Newman','Atlanta, GA',false,false),
-- TMT (7) — MSFT is the control
('AAPL','Apple Inc.','TMT','AA+','S&P','Tim Cook','Kevan Parekh','Cupertino, CA',false,false),
('DELL','Dell Technologies','TMT','BBB+','S&P','Michael Dell','Yvonne McGill','Round Rock, TX',false,false),
('INTC','Intel Corporation','TMT','BBB','S&P','Lip-Bu Tan','David Zinsner','Santa Clara, CA',false,false),
('MSFT','Microsoft Corporation','TMT','AAA','S&P','Satya Nadella','Amy Hood','Redmond, WA',false,true),
('NVDA','NVIDIA Corporation','TMT','A+','S&P','Jensen Huang','Colette Kress','Santa Clara, CA',false,false),
('T','AT&T Inc.','TMT','BBB','S&P','John Stankey','Pascal Desroches','Dallas, TX',false,false),
('VZ','Verizon Communications Inc.','TMT','BBB+','S&P','Hans Vestberg','Tony Skiadas','New York, NY',false,false),
-- Energy (3)
('CVX','Chevron Corporation','Energy','AA-','S&P','Mike Wirth','Eimear Bonner','Houston, TX',false,false),
('XOM','Exxon Mobil Corporation','Energy','AA-','S&P','Darren Woods','Kathryn Mikells','Spring, TX',false,false),
('SLB','SLB (formerly Schlumberger)','Energy','A-','S&P','Olivier Le Peuch','Stephane Biguet','Houston, TX',false,false),
-- Utilities (4)
('D','Dominion Energy, Inc.','Utilities','BBB+','S&P','Robert Blue','Steven Ridge','Richmond, VA',false,false),
('DUK','Duke Energy Corporation','Utilities','A-','S&P','Harry Sideris','Brian Savoy','Charlotte, NC',false,false),
('NEE','NextEra Energy, Inc.','Utilities','A-','S&P','John Ketchum','Charles Sieving','Juno Beach, FL',false,false),
('SO','Southern Company','Utilities','A-','S&P','Chris Womack','Daniel Tucker','Atlanta, GA',false,false),
-- BDCs / Private Credit (16) — realism filler; CEO/CFO left NULL for filler names
('ARCC','Ares Capital Corporation','Private Credit','BBB','S&P','Kort Schnabel','Penni Roll','New York, NY',true,false),
('BXSL','Blackstone Secured Lending Fund','Private Credit','BBB-','S&P','Brad Marshall',NULL,'New York, NY',true,false),
('CGBD','Carlyle Secured Lending, Inc.','Private Credit','BBB-','S&P',NULL,NULL,'New York, NY',true,false),
('CSWC','Capital Southwest Corporation','Private Credit','BBB-','S&P','Bowen Diehl',NULL,'Dallas, TX',true,false),
('FSK','FS KKR Capital Corp','Private Credit','BBB-','S&P','Michael Forman',NULL,'Philadelphia, PA',true,false),
('GBDC','Golub Capital BDC, Inc.','Private Credit','BBB-','S&P','David Golub',NULL,'New York, NY',true,false),
('GSBD','Goldman Sachs BDC, Inc.','Private Credit','BBB-','S&P',NULL,NULL,'New York, NY',true,false),
('HTGC','Hercules Capital, Inc.','Private Credit','BBB-','S&P','Scott Bluestein',NULL,'San Mateo, CA',true,false),
('MAIN','Main Street Capital Corporation','Private Credit','BBB','S&P','Dwayne Hyzak',NULL,'Houston, TX',true,false),
('MFIC','MidCap Financial Investment Corp','Private Credit','BBB-','S&P',NULL,NULL,'New York, NY',true,false),
('NMFC','New Mountain Finance Corporation','Private Credit','BBB-','S&P','John Kline',NULL,'New York, NY',true,false),
('OBDC','Blue Owl Capital Corporation','Private Credit','BBB-','S&P','Craig Packer',NULL,'New York, NY',true,false),
('OCSL','Oaktree Specialty Lending Corporation','Private Credit','BBB-','S&P','Armen Panossian',NULL,'Los Angeles, CA',true,false),
('PSEC','Prospect Capital Corporation','Private Credit','BBB-','S&P','John Barry',NULL,'New York, NY',true,false),
('SLRC','SLR Investment Corp','Private Credit','BBB-','S&P','Michael Gross',NULL,'New York, NY',true,false),
('TCPC','BlackRock TCP Capital Corp','Private Credit','BBB-','S&P','Philip Tseng',NULL,'Santa Monica, CA',true,false);
