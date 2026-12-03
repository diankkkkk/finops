/**
 * Helix data products — each maps to a Unity Catalog table on FEVM.
 *
 * Used by /products and /products/[id] to show publisher-style product
 * detail pages (description, distribution, tags, columns, sample SQL,
 * lineage, related products).
 */
export type ProductColumn = {
  name: string;
  type: string;
  description: string;
  pii?: boolean;
};

export type ProductSampleQuery = {
  title: string;
  sql: string;
};

export type ProductLineageRef = { id: string; relation: "upstream" | "downstream" };

export type StandardRef = {
  /** Standards body / framework — FIBO, GICS, ISO, SEC, LEI, etc. */
  standard: string;
  /** The identifier inside that standard — a class URI, classification code, etc. */
  id: string;
  /** Optional URL to the public spec. */
  url?: string;
};

export type ProductConcept = {
  /** The term as it appears in the data or domain (e.g., "GICS Sector"). */
  term: string;
  /** One-line definition geared for a data subscriber. */
  definition: string;
  /** Canonical source / authority for the term (e.g., "Publisher reference", "SEC"). */
  source?: string;
  /** Synonyms — terms a subscriber might use for the same concept. */
  aka?: string[];
  /** Parent term within this domain's taxonomy (taxonomic narrower-than). */
  parent?: string;
  /** External standards mappings — used by machine consumers to align with their own data models. */
  standardRefs?: StandardRef[];
};

export type JoinDecl = {
  /** The other product id this join targets. */
  productId: string;
  /** Columns joined ON (must exist in both products with matching semantics). */
  on: string[];
  /** Human-readable hint shown in UI (e.g., "1:N — one universe row to many price rows"). */
  cardinality?: string;
};

export type ModelSchemaField = {
  name: string;
  type: string;
  description: string;
};

export type ModelMeta = {
  /** Methodology summary — what the model does and how. */
  methodology: string;
  /** Inputs the subscriber must supply (typically a portfolio table). */
  inputs: ModelSchemaField[];
  /** Outputs the subscriber receives. */
  outputs: ModelSchemaField[];
  /** Pricing tier. */
  pricing: {
    /** e.g. "per invocation", "monthly subscription". */
    unit: string;
    /** e.g. "$0.50". */
    amount: string;
    /** Free trial / volume notes shown beneath the price. */
    note?: string;
  };
  /** Clean Room URL — link to the Databricks Clean Room admin page for this model. */
  cleanRoomUrl?: string;
  /** Sample run preview — mock input + output to show what a subscriber sees. */
  sampleRun?: {
    /** A few illustrative input rows. */
    inputs: Record<string, unknown>[];
    /** Corresponding output rows. */
    outputs: Record<string, unknown>[];
  };
};

export type Product = {
  id: string;
  name: string;
  /** Long-form description shown on the detail page. */
  description: string;
  /** UC table identifier. */
  table: string;
  source: string;
  frequency: string;
  rowCount: string;
  domains: string[];
  tags: string[];
  /** "Distribution channels" — how this dataset is exposed. */
  distribution: {
    primary: { label: string; sublabel?: string }[];
    thirdParty?: string;
  };
  columns: ProductColumn[];
  sampleQueries: ProductSampleQuery[];
  /** Related products by id (rendered as a row of cards). */
  related: ProductLineageRef[];
  /**
   * Validated JOINs to other products in the same bundle family. Used by the
   * Data Bundle Builder to construct correct multi-table previews and provisioning
   * SQL — and to gate which products are safe to combine.
   */
  joins?: JoinDecl[];
  /** Backing Genie use case id (if any). */
  genieUseCaseId?: string;
  /** Databricks AI/BI Dashboard ID for the embedded preview (if any). */
  dashboardId?: string;
  /** Key domain concepts referenced in this dataset, with definitions. */
  concepts?: ProductConcept[];
};

export const PRODUCTS: Product[] = [
  {
    id: "equity-universe",
    name: "Equity Universe",
    description:
      "S&P 500 constituent reference data — ticker, company name, GICS sector & sub-industry, headquarters location, date added to the index, and SEC CIK. Updated when index changes occur.",
    table: "equity_universe",
    source: "Reference master",
    frequency: "Daily",
    rowCount: "503",
    domains: ["Equities", "Reference Data"],
    tags: ["S&P 500", "GICS", "Constituents", "Reference"],
    distribution: {
      primary: [
        { label: "SQL Warehouse", sublabel: "Genie + Workbench" },
        { label: "Delta Sharing", sublabel: "via Marketplace" },
        { label: "REST API", sublabel: "v1" },
      ],
      thirdParty: "Available via Databricks Marketplace",
    },
    columns: [
      { name: "ticker",         type: "STRING", description: "Stock ticker symbol (yfinance-format, dots → hyphens, e.g., BRK-B)" },
      { name: "name",           type: "STRING", description: "Company legal name" },
      { name: "sector",         type: "STRING", description: "GICS sector classification" },
      { name: "sub_industry",   type: "STRING", description: "GICS sub-industry classification" },
      { name: "headquarters",   type: "STRING", description: "Headquarters city, state/country" },
      { name: "date_added",     type: "DATE",   description: "Date added to the S&P 500 index" },
      { name: "cik",            type: "STRING", description: "SEC Central Index Key (issuer ID)" },
    ],
    sampleQueries: [
      {
        title: "Count companies per GICS sector",
        sql: `SELECT sector, COUNT(*) AS companies
FROM equity_universe
GROUP BY sector
ORDER BY companies DESC;`,
      },
      {
        title: "Companies added in the last 5 years",
        sql: `SELECT ticker, name, sector, date_added
FROM equity_universe
WHERE date_added >= current_date() - INTERVAL 5 YEAR
ORDER BY date_added DESC;`,
      },
    ],
    related: [
      { id: "equity-prices-daily", relation: "downstream" },
      { id: "corporate-actions",   relation: "downstream" },
    ],
    joins: [
      { productId: "equity-prices-daily", on: ["ticker"], cardinality: "1:N — one universe row per ticker, many price rows" },
      { productId: "corporate-actions",   on: ["ticker"], cardinality: "1:N — one universe row per ticker, many actions" },
    ],
    genieUseCaseId: "equity-markets",
    concepts: [
      {
        term: "S&P 500",
        definition: "The Standard & Poor's 500 — market-cap-weighted index of 500 large-cap US equities.",
        source: "Publisher index methodology",
        aka: ["SPX", "S&P 500 Index"],
        parent: "Equity Index",
        standardRefs: [
          { standard: "FIBO", id: "fibo-ind-ei-ei:EquityIndex", url: "https://spec.edmcouncil.org/fibo/ontology/IND/EquityIndices/EquityIndices" },
          { standard: "S&P", id: "INDEX:SPX" },
        ],
      },
      {
        term: "GICS Sector",
        definition: "Top tier of the Global Industry Classification Standard — 11 sectors covering all listed equities.",
        source: "Publisher reference",
        aka: ["Sector", "Industry Sector"],
        parent: "GICS Classification",
        standardRefs: [
          { standard: "GICS", id: "GICS:level=Sector", url: "https://www.msci.com/our-solutions/indexes/gics" },
          { standard: "FIBO", id: "fibo-bp-iac-iac:IndustrialActivityClassifier" },
        ],
      },
      {
        term: "GICS Sub-Industry",
        definition: "Fourth and finest tier of GICS — 158 sub-industries grouping companies by primary business.",
        source: "Publisher reference",
        aka: ["Sub-Industry"],
        parent: "GICS Industry",
        standardRefs: [
          { standard: "GICS", id: "GICS:level=SubIndustry", url: "https://www.msci.com/our-solutions/indexes/gics" },
        ],
      },
      {
        term: "SEC CIK",
        definition: "Central Index Key — unique 10-digit issuer identifier assigned by the US Securities and Exchange Commission.",
        source: "SEC EDGAR",
        aka: ["CIK", "Central Index Key"],
        parent: "Issuer Identifier",
        standardRefs: [
          { standard: "SEC", id: "EDGAR:CIK", url: "https://www.sec.gov/cgi-bin/browse-edgar" },
          { standard: "FIBO", id: "fibo-be-le-lei:LegalEntityIdentifier" },
        ],
      },
      {
        term: "Ticker",
        definition: "Exchange-listed trading symbol. yfinance dot-form convention (e.g., BRK-B not BRK.B).",
        source: "NYSE / NASDAQ",
        aka: ["Symbol", "Stock Symbol", "Trading Symbol"],
        parent: "Security Identifier",
        standardRefs: [
          { standard: "ISO 10962", id: "CFI:Equity", url: "https://www.iso.org/standard/73564.html" },
          { standard: "FIBO", id: "fibo-fbc-fi-fi:ExchangeTicker" },
        ],
      },
    ],
  },
  {
    id: "equity-prices-daily",
    name: "Equity Prices (Daily)",
    description:
      "Daily OHLCV (open / high / low / close / adjusted close / volume) for every S&P 500 constituent, last 2 years. Use the adjusted close for total-return calculations (handles dividends + splits).",
    table: "equity_prices_daily",
    source: "Pricing feed",
    frequency: "Daily (EOD)",
    rowCount: "251,458",
    domains: ["Equities", "Market Data"],
    tags: ["OHLCV", "S&P 500", "End-of-day", "Time series"],
    distribution: {
      primary: [
        { label: "SQL Warehouse" },
        { label: "Streaming Table", sublabel: "Lakeflow" },
        { label: "Delta Sharing" },
      ],
    },
    columns: [
      { name: "date",      type: "DATE",   description: "Trading date" },
      { name: "ticker",    type: "STRING", description: "Stock ticker (joins to equity_universe.ticker)" },
      { name: "open",      type: "DOUBLE", description: "Opening price (unadjusted)" },
      { name: "high",      type: "DOUBLE", description: "Intraday high" },
      { name: "low",       type: "DOUBLE", description: "Intraday low" },
      { name: "close",     type: "DOUBLE", description: "Closing price (unadjusted)" },
      { name: "adj_close", type: "DOUBLE", description: "Closing price adjusted for dividends + splits" },
      { name: "volume",    type: "BIGINT", description: "Shares traded" },
    ],
    sampleQueries: [
      {
        title: "Top 10 YTD performers",
        sql: `WITH ytd_returns AS (
  SELECT
    ticker,
    LAST(adj_close) OVER (PARTITION BY ticker ORDER BY date) AS last_close,
    FIRST(adj_close) OVER (PARTITION BY ticker ORDER BY date) AS ytd_open
  FROM equity_prices_daily
  WHERE date >= date_trunc('YEAR', current_date())
)
SELECT ticker, (last_close / ytd_open - 1) * 100 AS ytd_return_pct
FROM ytd_returns
QUALIFY ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY ytd_return_pct DESC) = 1
ORDER BY ytd_return_pct DESC
LIMIT 10;`,
      },
      {
        title: "Daily volume for a single ticker",
        sql: `SELECT date, close, volume
FROM equity_prices_daily
WHERE ticker = 'AAPL' AND date >= current_date() - INTERVAL 90 DAY
ORDER BY date DESC;`,
      },
    ],
    related: [
      { id: "equity-universe",   relation: "upstream" },
      { id: "corporate-actions", relation: "downstream" },
    ],
    joins: [
      { productId: "equity-universe",   on: ["ticker"],          cardinality: "N:1 — many price rows to one universe row" },
      { productId: "corporate-actions", on: ["ticker", "date"], cardinality: "1:0..1 — most days no action, ex-dates match" },
    ],
    genieUseCaseId: "equity-markets",
    concepts: [
      {
        term: "OHLCV",
        definition: "Open, High, Low, Close, Volume — five core fields capturing intraday price range and traded share volume.",
        aka: ["Bar Data", "Price Bar"],
        parent: "Market Data",
        standardRefs: [
          { standard: "FIBO", id: "fibo-md-md-mp:MarketPrice" },
        ],
      },
      {
        term: "Adjusted Close",
        definition: "Closing price retroactively adjusted for dividends and splits; preferred for total-return calculations.",
        aka: ["Adj Close", "Total-Return Adjusted Price"],
        parent: "Closing Price",
        standardRefs: [
          { standard: "FIBO", id: "fibo-md-md-pp:AdjustedClosingPrice" },
        ],
      },
      {
        term: "Total Return",
        definition: "Performance including price appreciation plus reinvested dividends. Computed from adj_close.",
        aka: ["TR", "Total Return Index"],
        parent: "Return Metric",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-pas-pas:TotalReturn" },
        ],
      },
      {
        term: "End-of-Day",
        definition: "Snapshot captured after the regular trading session closes (16:00 ET for US equities).",
        aka: ["EOD", "Close-of-Day"],
        parent: "Trading Session",
      },
    ],
  },
  {
    id: "corporate-actions",
    name: "Corporate Actions",
    description:
      "Dividend payments and stock splits for S&P 500 constituents. Use this to reconstruct adjusted prices, reconcile total returns, or analyze dividend coverage across sectors.",
    table: "corporate_actions",
    source: "Corporate events",
    frequency: "Daily",
    rowCount: "50,723",
    domains: ["Equities", "Corporate Actions"],
    tags: ["Dividends", "Splits", "S&P 500"],
    distribution: {
      primary: [{ label: "SQL Warehouse" }, { label: "Delta Sharing" }],
    },
    columns: [
      { name: "date",          type: "DATE",   description: "Ex-date for dividend/split" },
      { name: "ticker",        type: "STRING", description: "Stock ticker (joins to equity_universe.ticker)" },
      { name: "dividends",     type: "DOUBLE", description: "Cash dividend per share, or 0 if none" },
      { name: "stock_splits",  type: "DOUBLE", description: "Split ratio (e.g., 2.0 = 2-for-1 split), or 0 if none" },
    ],
    sampleQueries: [
      {
        title: "Total dividends paid YTD by sector",
        sql: `SELECT u.sector, ROUND(SUM(c.dividends), 2) AS dividends_per_share_ytd
FROM corporate_actions c
JOIN equity_universe u USING (ticker)
WHERE c.dividends > 0 AND c.date >= date_trunc('YEAR', current_date())
GROUP BY u.sector
ORDER BY dividends_per_share_ytd DESC;`,
      },
      {
        title: "All splits in the last 12 months",
        sql: `SELECT date, ticker, stock_splits
FROM corporate_actions
WHERE stock_splits > 0
  AND date >= current_date() - INTERVAL 12 MONTH
ORDER BY date DESC;`,
      },
    ],
    related: [
      { id: "equity-universe",      relation: "upstream" },
      { id: "equity-prices-daily",  relation: "upstream" },
    ],
    joins: [
      { productId: "equity-universe",     on: ["ticker"],          cardinality: "N:1 — many actions to one ticker" },
      { productId: "equity-prices-daily", on: ["ticker", "date"], cardinality: "1:0..1 — action ex-dates match price dates" },
    ],
    genieUseCaseId: "equity-markets",
    concepts: [
      {
        term: "Ex-Date",
        definition: "Ex-dividend date — the cutoff after which buyers no longer receive the upcoming dividend. Drives price-adjustment math.",
        aka: ["Ex-Dividend Date"],
        parent: "Corporate Action Date",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-pas-pas:ExDate" },
          { standard: "ISO 15022", id: "ISO15022:XDTE" },
        ],
      },
      {
        term: "Dividend",
        definition: "Cash distribution per share paid by the issuer to holders of record.",
        aka: ["Cash Dividend", "Distribution"],
        parent: "Corporate Action",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-pas-pas:CashDividendPayment" },
          { standard: "ISO 15022", id: "ISO15022:DVCA" },
        ],
      },
      {
        term: "Stock Split",
        definition: "Multiplicative adjustment to share count (e.g., 2.0 = 2-for-1 split); price is divided by the same factor.",
        aka: ["Split", "Share Split"],
        parent: "Corporate Action",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-pas-pas:StockSplit" },
          { standard: "ISO 15022", id: "ISO15022:SPLF" },
        ],
      },
    ],
  },
  {
    id: "bond-etf-universe",
    name: "Bond ETF Universe",
    description:
      "Curated set of US bond ETFs covering aggregate, IG, HY, Treasury, MBS, muni, EM, TIPS, floaters, leveraged loans, convertibles, preferreds, and agency debt. Asset class hand-classified.",
    table: "bond_etf_universe",
    source: "Reference master",
    frequency: "Monthly",
    rowCount: "20",
    domains: ["Fixed Income", "Reference Data"],
    tags: ["Bond ETFs", "Asset class", "US"],
    distribution: { primary: [{ label: "SQL Warehouse" }, { label: "Delta Sharing" }] },
    columns: [
      { name: "ticker",      type: "STRING", description: "ETF ticker" },
      { name: "name",        type: "STRING", description: "Full ETF name" },
      { name: "asset_class", type: "STRING", description: "Asset class: Aggregate / IG Corporate / High Yield / Treasury / MBS / Muni / Emerging Markets / TIPS / Floating Rate / Leveraged Loans / Convertibles / Preferred / Agency" },
    ],
    sampleQueries: [
      {
        title: "ETFs grouped by asset class",
        sql: `SELECT asset_class, COUNT(*) AS etf_count,
       array_agg(ticker) AS tickers
FROM bond_etf_universe
GROUP BY asset_class
ORDER BY etf_count DESC;`,
      },
    ],
    related: [{ id: "bond-etf-prices-daily", relation: "downstream" }],
    joins: [
      { productId: "bond-etf-prices-daily", on: ["ticker"], cardinality: "1:N — one ETF to many price rows" },
    ],
    genieUseCaseId: "bond-risk",
    concepts: [
      {
        term: "Investment Grade (IG)",
        definition: "Bond credit ratings BBB- / Baa3 or higher — historically lower default risk.",
        source: "Publisher ratings",
        aka: ["IG", "Investment-Grade"],
        parent: "Credit Quality Tier",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-dae-cr:InvestmentGradeCreditRating" },
          { standard: "SEC", id: "NRSRO Ratings", url: "https://www.sec.gov/ocr" },
        ],
      },
      {
        term: "High Yield (HY)",
        definition: "Sub-investment-grade bonds (BB+ / Ba1 or lower). Higher yield, higher default risk.",
        source: "Publisher ratings",
        aka: ["HY", "Junk Bonds", "Speculative Grade"],
        parent: "Credit Quality Tier",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-dae-cr:NonInvestmentGradeCreditRating" },
        ],
      },
      {
        term: "MBS",
        definition: "Mortgage-Backed Securities — bonds backed by pools of residential or commercial mortgages.",
        aka: ["Mortgage-Backed Securities", "Mortgage Bonds"],
        parent: "Fixed Income Security",
        standardRefs: [
          { standard: "FIBO", id: "fibo-sec-sec-mbs:MortgageBackedSecurity" },
          { standard: "ISO 10962", id: "CFI:DM" },
        ],
      },
      {
        term: "TIPS",
        definition: "Treasury Inflation-Protected Securities — principal indexed to CPI.",
        source: "US Treasury",
        aka: ["Treasury Inflation-Protected Securities", "Inflation-Linked Bonds"],
        parent: "Treasury Security",
        standardRefs: [
          { standard: "FIBO", id: "fibo-sec-sec-bnd:InflationLinkedBond" },
          { standard: "US Treasury", id: "Treasury TIPS Program", url: "https://www.treasurydirect.gov/marketable-securities/tips/" },
        ],
      },
      {
        term: "ETF",
        definition: "Exchange-Traded Fund — a basket of underlying securities traded as a single ticker on an exchange.",
        aka: ["Exchange-Traded Fund"],
        parent: "Pooled Investment Vehicle",
        standardRefs: [
          { standard: "FIBO", id: "fibo-sec-sec-pf:ExchangeTradedFund" },
          { standard: "ISO 10962", id: "CFI:CIF" },
        ],
      },
    ],
  },
  {
    id: "bond-etf-prices-daily",
    name: "Bond ETF Prices (Daily)",
    description:
      "Daily OHLCV for the bond ETF universe — total return and price discovery for fixed income exposure across IG, HY, Treasury duration buckets, MBS, muni, EM, TIPS, and more.",
    table: "bond_etf_prices_daily",
    source: "Pricing feed",
    frequency: "Daily (EOD)",
    rowCount: "10,020",
    domains: ["Fixed Income", "Market Data"],
    tags: ["OHLCV", "Bond ETFs", "End-of-day"],
    distribution: { primary: [{ label: "SQL Warehouse" }, { label: "Delta Sharing" }] },
    columns: [
      { name: "date",      type: "DATE",   description: "Trading date" },
      { name: "ticker",    type: "STRING", description: "ETF ticker (joins to bond_etf_universe.ticker)" },
      { name: "open",      type: "DOUBLE", description: "Opening price" },
      { name: "high",      type: "DOUBLE", description: "Intraday high" },
      { name: "low",       type: "DOUBLE", description: "Intraday low" },
      { name: "close",     type: "DOUBLE", description: "Closing price" },
      { name: "adj_close", type: "DOUBLE", description: "Adjusted close (distributions reinvested)" },
      { name: "volume",    type: "BIGINT", description: "Shares traded" },
    ],
    sampleQueries: [
      {
        title: "IG (LQD) vs HY (HYG) total return over 6 months",
        sql: `WITH ret AS (
  SELECT ticker, date, adj_close,
         FIRST_VALUE(adj_close) OVER (PARTITION BY ticker ORDER BY date) AS base
  FROM bond_etf_prices_daily
  WHERE ticker IN ('LQD','HYG')
    AND date >= current_date() - INTERVAL 6 MONTH
)
SELECT date, ticker, (adj_close / base - 1) * 100 AS total_return_pct
FROM ret
ORDER BY date, ticker;`,
      },
    ],
    related: [
      { id: "bond-etf-universe", relation: "upstream" },
      { id: "fred-series",       relation: "downstream" },
    ],
    joins: [
      { productId: "bond-etf-universe", on: ["ticker"], cardinality: "N:1 — many price rows to one ETF" },
      { productId: "fred-series",       on: ["date"],   cardinality: "N:M — daily price rows align with daily FRED observations" },
    ],
    genieUseCaseId: "bond-risk",
    concepts: [
      {
        term: "OHLCV",
        definition: "Open, High, Low, Close, Volume — daily ETF trading snapshot.",
        aka: ["Bar Data"],
        parent: "Market Data",
        standardRefs: [{ standard: "FIBO", id: "fibo-md-md-mp:MarketPrice" }],
      },
      {
        term: "Adjusted Close",
        definition: "Close adjusted for distributions (income + capital gains); use for total-return analysis.",
        aka: ["Adj Close"],
        parent: "Closing Price",
        standardRefs: [{ standard: "FIBO", id: "fibo-md-md-pp:AdjustedClosingPrice" }],
      },
    ],
  },
  {
    id: "fred-series",
    name: "FRED Series",
    description:
      "Federal Reserve Economic Data — Treasury constant-maturity yields (1M-30Y), Publisher spread indices corporate spread indices (IG/HY by rating), Federal funds rate, CPI, unemployment, GDP, yield-curve spreads, Fed balance sheet, and senior loan officer survey.",
    table: "fred_series",
    source: "Macro panel",
    frequency: "Daily / Monthly / Quarterly (varies)",
    rowCount: "166,690",
    domains: ["Fixed Income", "Macro", "Credit"],
    tags: ["FRED", "Treasury", "Spreads", "Macro", "Yield curve"],
    distribution: { primary: [{ label: "SQL Warehouse" }, { label: "Delta Sharing" }] },
    columns: [
      { name: "date",         type: "DATE",   description: "Observation date" },
      { name: "series_id",    type: "STRING", description: "FRED series identifier (e.g., DGS10, UNRATE)" },
      { name: "series_name",  type: "STRING", description: "Human-readable name" },
      { name: "category",     type: "STRING", description: "Treasury Yield / Corporate Spread / Macro / Credit" },
      { name: "sub_category", type: "STRING", description: "Treasury / Corporate / Rates / Labor / etc." },
      { name: "value",        type: "DOUBLE", description: "Observed value" },
    ],
    sampleQueries: [
      {
        title: "10Y - 2Y Treasury spread (inversion indicator)",
        sql: `SELECT date, value AS spread_bp
FROM fred_series
WHERE series_id = 'T10Y2Y'
  AND date >= current_date() - INTERVAL 5 YEAR
ORDER BY date;`,
      },
      {
        title: "All corporate spread indices, latest",
        sql: `SELECT series_name, value AS latest_oas_bp, date
FROM fred_series
WHERE category = 'Corporate Spread'
QUALIFY ROW_NUMBER() OVER (PARTITION BY series_id ORDER BY date DESC) = 1
ORDER BY latest_oas_bp;`,
      },
    ],
    related: [{ id: "bond-etf-prices-daily", relation: "upstream" }],
    joins: [
      { productId: "bond-etf-prices-daily", on: ["date"], cardinality: "M:N — overlapping date ranges" },
    ],
    genieUseCaseId: "bond-risk",
    concepts: [
      {
        term: "FRED Series ID",
        definition: "Stable identifier for a single economic time series in the FRED database (e.g., DGS10 = 10-Year Treasury Constant Maturity).",
        source: "Federal Reserve",
        aka: ["FRED Code", "Series Code"],
        parent: "Economic Series Identifier",
        standardRefs: [{ standard: "FRED", id: "FRED:series_id", url: "https://fred.stlouisfed.org/docs/api/fred/" }],
      },
      {
        term: "Treasury Constant Maturity",
        definition: "Interpolated yield at a fixed tenor (1M-30Y), derived from on-the-run Treasury issues.",
        aka: ["CMT", "Constant Maturity Yield"],
        parent: "Treasury Yield",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-pas-pas:Yield" },
          { standard: "FRED", id: "FRED:DGS10/DGS2/etc" },
        ],
      },
      {
        term: "OAS",
        definition: "Option-Adjusted Spread — credit spread over Treasuries after removing the value of embedded options. Standard for IG/HY measurement.",
        source: "Publisher spread indices",
        aka: ["Option-Adjusted Spread"],
        parent: "Credit Spread",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-dae-cr:CreditSpread" },
          { standard: "ICE", id: "Publisher spread indices OAS Index Family" },
        ],
      },
      {
        term: "Publisher spread indices Indices",
        definition: "Family of fixed-income indices covering IG/HY corporate, by rating tier and maturity bucket.",
        source: "Publisher spread indices",
        aka: ["BofA Indices", "ICE Bond Indices"],
        parent: "Bond Index Family",
        standardRefs: [
          { standard: "ICE", id: "Publisher spread indices Bond Index Family", url: "https://www.theice.com/data-services/ice-bofa-bond-indices" },
        ],
      },
      {
        term: "Federal Funds Rate",
        definition: "The overnight rate at which depository institutions lend reserves; the Fed's primary monetary policy lever.",
        aka: ["Fed Funds", "FFR", "Overnight Rate"],
        parent: "Policy Interest Rate",
        standardRefs: [
          { standard: "FRED", id: "FRED:FEDFUNDS / DFF" },
          { standard: "FIBO", id: "fibo-fbc-pas-pas:InterestRate" },
        ],
      },
    ],
  },
  {
    id: "bank-universe",
    name: "Bank Universe",
    description:
      "Top 25 US banks (CCAR/DFAST universe). Hand-curated categories: GSIB, Large, Custodian, Broker, Regional, Specialty.",
    table: "bank_universe",
    source: "Reference master",
    frequency: "Quarterly review",
    rowCount: "25",
    domains: ["Financial Institutions", "Reference Data"],
    tags: ["Banks", "CCAR", "DFAST", "Reference"],
    distribution: { primary: [{ label: "SQL Warehouse" }, { label: "Delta Sharing" }] },
    columns: [
      { name: "ticker",   type: "STRING", description: "Bank stock ticker" },
      { name: "name",     type: "STRING", description: "Bank holding company name" },
      { name: "category", type: "STRING", description: "GSIB / Large / Custodian / Broker / Regional / Specialty" },
    ],
    sampleQueries: [
      {
        title: "Banks by category",
        sql: `SELECT category, COUNT(*) AS banks, array_agg(name ORDER BY name) AS names
FROM bank_universe
GROUP BY category
ORDER BY banks DESC;`,
      },
    ],
    related: [{ id: "bank-financials-quarterly", relation: "downstream" }],
    joins: [
      { productId: "bank-financials-quarterly", on: ["ticker"], cardinality: "1:N — one bank to many quarterly line items" },
    ],
    genieUseCaseId: "stress-testing",
    concepts: [
      {
        term: "GSIB",
        definition: "Global Systemically Important Bank — institutions whose distress would threaten the global financial system; subject to enhanced capital and supervision.",
        source: "FSB / Basel III",
        aka: ["Global Systemically Important Bank"],
        parent: "Bank Designation",
        standardRefs: [
          { standard: "FSB", id: "GSIB Methodology", url: "https://www.fsb.org/work-of-the-fsb/policy-development/addressing-sifis/global-systemically-important-financial-institutions-g-sifis/" },
          { standard: "Basel", id: "BCBS GSIB Surcharge Framework" },
          { standard: "FIBO", id: "fibo-be-fct-fse:SystemicallyImportantBank" },
        ],
      },
      {
        term: "CCAR",
        definition: "Comprehensive Capital Analysis & Review — annual Fed exam of capital adequacy for large bank holding companies.",
        source: "Federal Reserve",
        aka: ["Comprehensive Capital Analysis and Review"],
        parent: "Supervisory Stress Framework",
        standardRefs: [
          { standard: "FRB", id: "CCAR Program", url: "https://www.federalreserve.gov/supervisionreg/ccar.htm" },
        ],
      },
      {
        term: "DFAST",
        definition: "Dodd-Frank Act Stress Tests — supervisory stress tests run by the Fed across baseline, adverse, and severely adverse scenarios.",
        source: "Federal Reserve",
        aka: ["Dodd-Frank Act Stress Tests"],
        parent: "Supervisory Stress Framework",
        standardRefs: [
          { standard: "FRB", id: "DFAST Program", url: "https://www.federalreserve.gov/supervisionreg/dfa-stress-tests.htm" },
        ],
      },
      {
        term: "Bank Holding Company",
        definition: "Parent company that controls one or more banks; the reporting entity for federal supervision.",
        source: "Federal Reserve",
        aka: ["BHC", "Holding Company"],
        parent: "Financial Institution",
        standardRefs: [
          { standard: "FIBO", id: "fibo-be-fct-fse:BankHoldingCompany" },
          { standard: "FRB", id: "Reg Y", url: "https://www.federalreserve.gov/supervisionreg/reglisting.htm" },
        ],
      },
    ],
  },
  {
    id: "bank-financials-quarterly",
    name: "Bank Financials (Quarterly)",
    description:
      "Quarterly income statement and balance sheet line items per bank, in long format (one row per ticker × period × line_item). Includes revenues, net income, total assets, equity, and other key items.",
    table: "bank_financials_quarterly",
    source: "Financial statements",
    frequency: "Quarterly",
    rowCount: "9,641",
    domains: ["Financial Institutions"],
    tags: ["Quarterly", "Income statement", "Balance sheet", "Banks"],
    distribution: { primary: [{ label: "SQL Warehouse" }, { label: "Delta Sharing" }] },
    columns: [
      { name: "ticker",     type: "STRING", description: "Bank stock ticker" },
      { name: "period_end", type: "DATE",   description: "Quarter-end date" },
      { name: "statement",  type: "STRING", description: "income | balance_sheet" },
      { name: "line_item",  type: "STRING", description: "Line item name (e.g., 'Net Income', 'Total Assets')" },
      { name: "value",      type: "DOUBLE", description: "Value in reporting currency (USD)" },
    ],
    sampleQueries: [
      {
        title: "Net income trend for JPMorgan",
        sql: `SELECT period_end, value AS net_income
FROM bank_financials_quarterly
WHERE ticker = 'JPM'
  AND line_item = 'Net Income'
  AND statement = 'income'
ORDER BY period_end;`,
      },
    ],
    related: [{ id: "bank-universe", relation: "upstream" }],
    joins: [
      { productId: "bank-universe", on: ["ticker"], cardinality: "N:1 — many line items per bank" },
    ],
    genieUseCaseId: "stress-testing",
    concepts: [
      {
        term: "Income Statement",
        definition: "Period-over-period statement of revenues, expenses, and net income.",
        aka: ["P&L", "Statement of Operations"],
        parent: "Financial Statement",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-fct-rga:IncomeStatement" },
          { standard: "US GAAP", id: "ASC 220", url: "https://asc.fasb.org/" },
        ],
      },
      {
        term: "Balance Sheet",
        definition: "Point-in-time snapshot of assets, liabilities, and equity at period end.",
        aka: ["Statement of Financial Position"],
        parent: "Financial Statement",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-fct-rga:BalanceSheet" },
          { standard: "US GAAP", id: "ASC 210" },
        ],
      },
      {
        term: "Net Income",
        definition: "Bottom-line profit after taxes, interest, and all expenses.",
        aka: ["Net Profit", "Bottom Line"],
        parent: "Income Statement Line Item",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-fct-rga:NetIncome" },
          { standard: "XBRL US GAAP", id: "us-gaap:NetIncomeLoss" },
        ],
      },
      {
        term: "Total Assets",
        definition: "Sum of all balance sheet asset items; widely used as a size proxy for banks.",
        aka: ["TA"],
        parent: "Balance Sheet Line Item",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-fct-rga:TotalAssets" },
          { standard: "XBRL US GAAP", id: "us-gaap:Assets" },
        ],
      },
    ],
  },
  {
    id: "macro-scenarios",
    name: "Macro Scenarios",
    description:
      "DFAST-style supervisory stress scenarios built from real FRED historical paths: Baseline (recent stable period), Adverse (Global Financial Crisis 2007-2009), Severely Adverse (Volcker recession 1980-1982). 9-quarter projection horizon across unemployment, Treasury yields, CPI, industrial production, fed funds.",
    table: "macro_scenarios",
    source: "Stress scenarios",
    frequency: "Annual review",
    rowCount: "178",
    domains: ["Financial Institutions", "Macro"],
    tags: ["DFAST", "Stress test", "Scenarios", "Capital planning"],
    distribution: { primary: [{ label: "SQL Warehouse" }, { label: "Delta Sharing" }] },
    columns: [
      { name: "scenario",             type: "STRING", description: "Baseline | Adverse | Severely Adverse" },
      { name: "scenario_description", type: "STRING", description: "Short text description of the historical period" },
      { name: "window_start",         type: "DATE",   description: "Start of the historical window" },
      { name: "window_end",           type: "DATE",   description: "End of the historical window" },
      { name: "quarter_offset",       type: "INT",    description: "1-based quarter index within the 9-quarter horizon" },
      { name: "quarter_end_date",     type: "DATE",   description: "Actual quarter-end calendar date" },
      { name: "series_id",            type: "STRING", description: "FRED series ID for the macro variable" },
      { name: "variable_name",        type: "STRING", description: "Human-readable variable name" },
      { name: "value",                type: "DOUBLE", description: "Variable value in that quarter" },
    ],
    sampleQueries: [
      {
        title: "10Y Treasury path across all scenarios",
        sql: `SELECT scenario, quarter_offset, value AS treasury_10y_pct
FROM macro_scenarios
WHERE series_id = 'DGS10'
ORDER BY scenario, quarter_offset;`,
      },
    ],
    related: [{ id: "fred-series", relation: "upstream" }],
    genieUseCaseId: "stress-testing",
    concepts: [
      {
        term: "DFAST",
        definition: "Dodd-Frank Act Stress Tests — the supervisory framework these scenarios target.",
        source: "Federal Reserve",
        aka: ["Dodd-Frank Act Stress Tests"],
        parent: "Supervisory Stress Framework",
        standardRefs: [{ standard: "FRB", id: "DFAST Program", url: "https://www.federalreserve.gov/supervisionreg/dfa-stress-tests.htm" }],
      },
      {
        term: "Baseline Scenario",
        definition: "Expected economic path under normal conditions; the central forecast.",
        parent: "DFAST Scenario",
        standardRefs: [{ standard: "FRB", id: "DFAST:Baseline" }],
      },
      {
        term: "Adverse Scenario",
        definition: "A moderate recession with elevated unemployment and falling asset prices.",
        parent: "DFAST Scenario",
        standardRefs: [{ standard: "FRB", id: "DFAST:Adverse" }],
      },
      {
        term: "Severely Adverse",
        definition: "A severe global recession with high unemployment, asset crashes, and deep deflation. The worst-case path firms must demonstrate they can survive.",
        source: "Federal Reserve",
        parent: "DFAST Scenario",
        standardRefs: [{ standard: "FRB", id: "DFAST:SeverelyAdverse" }],
      },
      {
        term: "9-Quarter Horizon",
        definition: "Standard DFAST projection window: the current quarter plus 9 forward quarters.",
        aka: ["Stress Test Horizon"],
        parent: "DFAST Time Frame",
      },
    ],
  },
  {
    id: "analyst-reports",
    name: "Analyst Research Notes",
    description:
      "Helix-authored institutional research notes — equity sector commentary, fixed income views, macro outlook, climate and ESG methodology, DFAST analysis. 50+ notes with full body text, organized by topic, region, and analyst. Semantic search and AI-agent retrieval supported out of the box.",
    table: "analyst_reports",
    source: "Research library",
    frequency: "Daily (new notes)",
    rowCount: "50",
    domains: ["Research", "Unstructured Text"],
    tags: ["Research", "Analyst notes", "Cross-asset", "Unstructured text"],
    distribution: {
      primary: [
        { label: "SQL Warehouse" },
        { label: "Vector Search", sublabel: "analyst_reports_idx" },
        { label: "Delta Sharing" },
        { label: "REST API" },
      ],
    },
    columns: [
      { name: "report_id",     type: "STRING",  description: "Stable report identifier (RPT-NNN)" },
      { name: "title",         type: "STRING",  description: "Report headline" },
      { name: "author",        type: "STRING",  description: "Authoring analyst or team" },
      { name: "published_at",  type: "DATE",    description: "Publication date" },
      { name: "category",      type: "STRING",  description: "Equities / Fixed Income / Macro / Climate / ESG / Methodology / Stress Testing" },
      { name: "region",        type: "STRING",  description: "US / Global / EMEA / APAC" },
      { name: "tags",          type: "STRING",  description: "Comma-separated topic tags" },
      { name: "summary",       type: "STRING",  description: "1-2 sentence abstract" },
      { name: "body",          type: "STRING",  description: "200-500 word body. This field is embedded for semantic search." },
    ],
    genieUseCaseId: "research",
    sampleQueries: [
      {
        title: "Latest equity research by author",
        sql: `SELECT report_id, title, author, published_at
FROM analyst_reports
WHERE category = 'Equities'
ORDER BY published_at DESC
LIMIT 10;`,
      },
      {
        title: "Notes by category and region",
        sql: `SELECT category, region, COUNT(*) AS reports
FROM analyst_reports
GROUP BY category, region
ORDER BY reports DESC;`,
      },
    ],
    related: [],
    concepts: [
      {
        term: "Research Note",
        definition: "A short-to-medium-form written analysis by a sell-side or buy-side analyst on a security, sector, asset class, or macro topic. Carries the author's view, supporting evidence, and contextual framing.",
        source: "Industry",
        aka: ["Analyst Note", "Research Report", "Sell-Side Note"],
        parent: "Investment Research",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fbc-pas-pas:ResearchReport" },
        ],
      },
      {
        term: "Coverage Topic",
        definition: "The primary subject classification of a note — Equities, Fixed Income, Macro, Climate, ESG, Methodology, or Stress Testing. Used to route notes to the right reader.",
        aka: ["Research Category", "Topic Tag"],
        parent: "Editorial Taxonomy",
      },
      {
        term: "Coverage Region",
        definition: "Geographic scope a note applies to — US, Global, EMEA, or APAC.",
        aka: ["Region", "Geo"],
        parent: "Geographic Classification",
        standardRefs: [
          { standard: "ISO 3166", id: "ISO 3166-1 country code regions", url: "https://www.iso.org/iso-3166-country-codes.html" },
        ],
      },
      {
        term: "Publication Date",
        definition: "Date the research note was released to subscribers. Critical for chronological context — a 'yield curve inversion' view from 2022 means something different than the same view in 2026.",
        aka: ["Pub Date", "Release Date"],
        parent: "Editorial Metadata",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fnd-dt-fd:Date" },
          { standard: "ISO 8601", id: "Date format" },
        ],
      },
      {
        term: "Analyst",
        definition: "The author or authoring team of a research note. May be an individual (e.g., 'Anika Sharma') or a team byline (e.g., 'Helix ESG Research').",
        aka: ["Author", "Research Author"],
        parent: "Research Producer",
        standardRefs: [
          { standard: "FIBO", id: "fibo-fnd-pty-pty:Party" },
        ],
      },
      {
        term: "Topic Tags",
        definition: "Free-form keyword tags describing the entities, themes, or instruments referenced in a note. Used for cross-product joins (e.g., 'AI Infrastructure' tagged notes link to equity_universe holdings in that GICS sub-industry).",
        aka: ["Tags", "Keywords"],
        parent: "Editorial Metadata",
      },
    ],
  },
];

export function getProduct(id: string): Product | undefined {
  return PRODUCTS.find((p) => p.id === id);
}
