/**
 * Use Cases / Benefits / Features copy for each data product.
 *
 * Surfaced in the "Key Information" panel on the /products/[id] detail page
 * (S&P-Global-style listing pattern). Kept in a separate file so the lean
 * PRODUCTS array in products.ts stays focused on the table-shaped metadata
 * (columns, sample queries, lineage), and so marketing copy can iterate
 * without touching the schema.
 */

export type ProductExtras = {
  useCases: string[];
  benefits: string[];
  features: string[];
};

export const PRODUCT_EXTRAS: Record<string, ProductExtras> = {
  "equity-universe": {
    useCases: [
      "Index reconstruction and benchmark-aware portfolio construction.",
      "Sector and sub-industry attribution analytics.",
      "Issuer reference lookup — join CIK to SEC filings, ticker to prices.",
      "AI agent grounding for company-level questions.",
    ],
    benefits: [
      "Always-current S&P 500 constituent set with daily refresh.",
      "Pre-classified by GICS sector and sub-industry — no extra mapping required.",
      "Joins cleanly to prices, corporate actions, and research without ETL.",
      "Issuer identifiers (CIK) ready for SEC EDGAR alignment.",
    ],
    features: [
      "503 constituent rows with full reference attributes.",
      "GICS sector + sub-industry classification on every row.",
      "yfinance-format ticker convention (BRK-B not BRK.B).",
      "SEC Central Index Key (CIK) for every issuer.",
      "Headquarters location and index-add date for history.",
      "Daily Lakeflow refresh on index changes.",
    ],
  },
  "equity-prices-daily": {
    useCases: [
      "Total-return computation, performance attribution, and benchmark tracking.",
      "Volatility, drawdown, and factor-model inputs.",
      "Backtesting with two-year EOD history.",
      "Real-time dashboards over close prices via Lakeflow streaming.",
    ],
    benefits: [
      "Adjusted close handles dividends + splits so total-return math is correct out of the box.",
      "Joins on (ticker, date) to corporate actions and the universe table.",
      "Available as a streaming table — no batch pipeline maintenance.",
      "Iceberg-compatible storage; consume from Databricks, Snowflake, BigQuery, or any Iceberg reader.",
    ],
    features: [
      "Open / High / Low / Close / Adjusted Close / Volume per ticker per day.",
      "Two-year rolling history (251K+ rows).",
      "Daily EOD refresh after market close.",
      "Available via SQL Warehouse, Streaming Table, and Delta Sharing.",
      "Time-series-optimized partitioning for fast ticker-scoped scans.",
    ],
  },
  "corporate-actions": {
    useCases: [
      "Reconciling adjusted-close calculations to source events.",
      "Dividend coverage and yield analysis across sectors.",
      "Split-aware quantity rollforward for portfolio holdings.",
      "Event-driven trading signals on ex-dates.",
    ],
    benefits: [
      "One row per (ticker, date) event — no fan-out to clean up.",
      "Both dividends and splits in a single normalized table.",
      "Aligned to the same date axis as prices (joinable on (ticker, date)).",
      "Daily updates capture newly declared events.",
    ],
    features: [
      "Cash dividends per share in declared currency.",
      "Split ratios as numeric factors (2.0 = 2-for-1).",
      "Ex-date alignment to trading calendar.",
      "50K+ historical event rows.",
      "Daily refresh; back-history retained for reconciliation.",
    ],
  },
  "bond-etf-universe": {
    useCases: [
      "Liquid proxy for fixed-income exposure across IG, HY, Treasury, MBS, muni, EM, TIPS.",
      "Asset-class allocation analytics by hand-classified category.",
      "Sector and ratings tilts via ETF rebalancing.",
      "Benchmark construction for credit-strategy backtests.",
    ],
    benefits: [
      "Hand-curated asset-class taxonomy you'd otherwise have to maintain in-house.",
      "Single ticker-level reference table for ~20 production-grade ETF tickers.",
      "Joins to daily prices on ticker.",
      "Monthly review keeps the universe current as new ETFs launch.",
    ],
    features: [
      "20 ETF tickers spanning 13 asset classes.",
      "Categories: Aggregate, IG Corporate, HY, Treasury, MBS, Muni, EM, TIPS, Floating Rate, Leveraged Loans, Convertibles, Preferred, Agency.",
      "Full ETF name + ticker.",
      "Monthly editorial review cadence.",
    ],
  },
  "bond-etf-prices-daily": {
    useCases: [
      "Total-return performance for fixed-income exposures without bond-level analytics overhead.",
      "Credit-cycle dashboards comparing IG vs HY total return.",
      "Backtesting carry / duration strategies via ETF proxies.",
      "Bond-market early signal complementing FRED yields.",
    ],
    benefits: [
      "Same OHLCV shape as equity prices — one analytics surface, two asset classes.",
      "Adjusted close reinvests distributions so total-return curves are immediately usable.",
      "Two-year history available out of the box.",
      "Joinable to FRED time series on date for spread + price correlation work.",
    ],
    features: [
      "Daily OHLCV + adjusted close for 20 ETFs.",
      "10K+ price rows covering 2 years.",
      "EOD refresh.",
      "SQL Warehouse + Delta Sharing distribution.",
    ],
  },
  "fred-series": {
    useCases: [
      "Macro-overlay dashboards: yield curve, policy rate, spreads, employment, CPI.",
      "Inversion-watch and recession-signal monitoring.",
      "Credit-spread regimes for fixed-income strategy timing.",
      "Stress-test scenario calibration against real historical paths.",
    ],
    benefits: [
      "Single normalized table for 60+ Federal Reserve series — no per-series ingestion code.",
      "Series ID, name, category, and sub-category attributes already attached.",
      "Joins to bond ETF prices and macro scenarios on date.",
      "Daily-refresh series and monthly-refresh series share the same long-format schema.",
    ],
    features: [
      "60+ FRED series: Treasury yields (1M-30Y), corporate spreads by rating tier, Fed funds, CPI, unemployment, GDP, balance sheet, SLOOS.",
      "166K+ observation rows.",
      "Long format: (date, series_id, value) — easy to pivot.",
      "Category + sub-category attributes for grouping.",
      "Refresh cadence per series (daily / monthly / quarterly).",
    ],
  },
  "bank-universe": {
    useCases: [
      "CCAR/DFAST cohort selection for stress-testing analytics.",
      "Bank-category rollups (GSIB / Large / Custodian / Broker / Regional / Specialty).",
      "Peer-group comparison for capital and earnings analytics.",
      "Reference set for bank-watchlist dashboards.",
    ],
    benefits: [
      "Hand-curated to the 25 banks Fed supervisors and analysts actually care about.",
      "Category classification you don't have to maintain.",
      "Joins to quarterly financials on ticker.",
      "Quarterly review keeps it aligned with regulatory cohort changes.",
    ],
    features: [
      "25 top US bank holding companies.",
      "6 supervisory categories: GSIB, Large, Custodian, Broker, Regional, Specialty.",
      "Bank ticker + holding-company name.",
      "Quarterly review cadence.",
    ],
  },
  "bank-financials-quarterly": {
    useCases: [
      "Net income, ROE, ROA, and earnings-quality trend analysis.",
      "Capital-ratio and total-asset trajectory monitoring.",
      "Peer-group benchmarking by bank category.",
      "DFAST scenario input — earnings under baseline vs adverse paths.",
    ],
    benefits: [
      "Long format (ticker × period × line_item) — pivot to wide as you need it.",
      "Income statement + balance sheet line items in a single table.",
      "Joins to bank universe for category rollups, to macro scenarios for stress analysis.",
      "Quarterly refresh after 10-Q / 10-K filings.",
    ],
    features: [
      "9K+ rows covering quarterly filings.",
      "Both income statement and balance sheet line items.",
      "Standardized line-item names across banks.",
      "Values in USD millions.",
      "Quarterly refresh cadence.",
    ],
  },
  "macro-scenarios": {
    useCases: [
      "DFAST scenario application against bank financial trajectories.",
      "What-if stress impacts on portfolio holdings under historical recession paths.",
      "Climate-adjacent stress overlays using historical macro variables.",
      "Calibrating internal scenarios against the Fed's supervisory benchmarks.",
    ],
    benefits: [
      "Three supervisory-grade scenarios (Baseline / Adverse / Severely Adverse) built from real FRED paths.",
      "9-quarter horizon matches the Fed's DFAST projection window.",
      "Variable-level rows allow joining to any macro-aware model.",
      "Annual review keeps the calibration current.",
    ],
    features: [
      "178 scenario × quarter × variable observations.",
      "Variables: unemployment, Treasury yields, CPI, industrial production, fed funds.",
      "Historical anchor periods documented per scenario (e.g., GFC 2007-2009, Volcker 1980-1982).",
      "9 forward quarters per scenario.",
      "Annual editorial review cadence.",
    ],
  },
  "analyst-reports": {
    useCases: [
      "Semantic retrieval inside AI agents (RAG) — agents quote analyst views grounded in original notes.",
      "Cross-asset thematic research for portfolio managers.",
      "Sector and regional coverage filtering via metadata.",
      "Analyst-attribution workflows — who said what, when.",
    ],
    benefits: [
      "Body text indexed in a managed Databricks Vector Search index — no embedding pipeline to maintain.",
      "Subscribers wire the index into their own MCP-compatible agents in minutes.",
      "Full structured metadata (category, region, author, date) for filtering before retrieval.",
      "REST API surface for headless agent consumption.",
    ],
    features: [
      "50+ institutional-grade research notes, 200-500 words each.",
      "Coverage: Equities, Fixed Income, Macro, Climate, ESG, Methodology, Stress Testing.",
      "Regions: US / Global / EMEA / APAC.",
      "Managed Vector Search index (analyst_reports_idx) over the body field.",
      "Daily new-note refresh.",
      "Distribution via SQL Warehouse, Vector Search, Delta Sharing, REST API.",
    ],
  },
};

export function getProductExtras(id: string): ProductExtras | undefined {
  return PRODUCT_EXTRAS[id];
}
