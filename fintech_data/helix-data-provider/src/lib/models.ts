/**
 * Helix Models — analytical models Helix sells *as a service*.
 *
 * Unlike data products (raw tables the subscriber queries), models are
 * **computations**. The subscriber experiences two stages:
 *   1. **Try it** — call the model API with a small JSON payload (a handful
 *      of holdings) to validate the inputs/outputs and the model's behavior.
 *      No Clean Room required; Helix runs the invocation server-side.
 *   2. **Production scale** — when the subscriber is ready to run real
 *      portfolios, Helix provisions a private Clean Room. The subscriber
 *      Delta-Shares their portfolio into the room, the model runs against
 *      it, and only the agreed output rows are released back. The model IP
 *      (weights, lookup tables, calibration) never leaves Helix's side; the
 *      subscriber's holdings never leave theirs.
 *
 * The Clean Room is a backend implementation detail — the subscriber never
 * touches the Databricks workspace UI; Helix wraps the whole flow via APIs.
 */

import { daysAgo } from "@/lib/relative-time";

export type ModelSchemaField = {
  name: string;
  type: string;
  description: string;
  example?: string;
};

export type Model = {
  id: string;
  name: string;
  /** One-line tagline shown on listing cards. */
  tagline: string;
  /** Long-form description for the detail page. */
  description: string;
  /** Model category — e.g. "Climate Risk", "Factor Risk", "ESG". */
  category: string;
  /** Tags rendered as chips. */
  tags: string[];
  /** Methodology summary — what the model does, how it was trained/calibrated. */
  methodology: string;
  /** Input table schema the subscriber must provide in the Clean Room. */
  inputs: ModelSchemaField[];
  /** Output table schema the subscriber receives back. */
  outputs: ModelSchemaField[];
  /** Pricing — unit (per-invocation, monthly subscription), amount, optional note. */
  pricing: {
    unit: string;
    amount: string;
    note?: string;
  };
  /** Current model / data version, e.g. "v2.4". */
  version: string;
  /** When the model / reference data was last refreshed (ISO date). Drives the "Updated …" pill on tiles. */
  lastUpdated: string;
  /** Cadence shown on detail pages for context — e.g. "Quarterly calibration · annual NGFS update". */
  refreshCadence: string;
  /** Helix API endpoint subscribers POST to. Helix orchestrates the model run server-side. */
  apiEndpoint?: string;
  /**
   * How customers run this in production:
   *
   * - "api"        — the input is non-sensitive (public identifiers, etc.).
   *                  Production = the same JSON API as Try-It, with auth,
   *                  rate limits, SLA. No Clean Room needed.
   * - "clean-room" — the input is sensitive (a real portfolio, holdings,
   *                  customer data). Production = Helix provisions a
   *                  private compute environment per subscriber; customer
   *                  shares their table in via an open sharing protocol;
   *                  only the agreed output rows cross back.
   *
   * Try-It (JSON) always exists for sanity-checking; the *production*
   * section of the detail page branches on this field.
   */
  productionMode: "api" | "clean-room";
  /** Sample run preview — illustrative inputs + outputs shown on the detail page. */
  sampleRun?: {
    inputs: Record<string, unknown>[];
    outputs: Record<string, unknown>[];
  };
};

export const MODELS: Model[] = [
  {
    id: "portfolio-enrichment",
    name: "Portfolio Enrichment",
    tagline: "Append GICS, ESG, climate, and factor reference columns to your holdings — without exposing them.",
    description:
      "The lookup pattern, done privately. Send a list of holdings; receive the same rows back with Helix's reference columns appended — sector, sub-industry, latest ESG rating, climate score, emissions intensity, and the headline factor loadings (quality, momentum, value, low-vol). Daily refresh on the reference side; your holdings never leave the private execution environment Helix provisions for your account.",
    category: "Enrichment",
    tags: ["Reference", "GICS", "ESG", "Climate", "Factors", "Enrichment"],
    methodology:
      "Helix maintains a master reference table covering ~12,000 global equities. Each ticker carries the current GICS classification, publisher-curated ESG rating (rebuilt monthly), climate score (annual + event-driven updates), emissions intensity per million of revenue (issuer-disclosed where available, modeled otherwise), and the top factor loadings from our Multi-Factor Risk Model. Your enrichment request is a join against that reference data inside the private compute environment — your portfolio composition is never exfiltrated, only the enriched rows for *your* tickers are returned.",
    inputs: [
      { name: "ticker", type: "STRING", description: "Holding ticker (any covered global equity).", example: "AAPL" },
      { name: "weight", type: "DOUBLE", description: "Portfolio weight (fraction). Echoed back unchanged.", example: "0.067" },
    ],
    outputs: [
      { name: "ticker",                   type: "STRING", description: "Echoed input ticker." },
      { name: "weight",                   type: "DOUBLE", description: "Echoed input weight." },
      { name: "name",                     type: "STRING", description: "Issuer name." },
      { name: "sector",                   type: "STRING", description: "GICS sector." },
      { name: "sub_industry",             type: "STRING", description: "GICS sub-industry." },
      { name: "esg_rating",               type: "STRING", description: "publisher-curated ESG letter rating (AAA, AA, …, CCC)." },
      { name: "esg_score",                type: "DOUBLE", description: "0-100 numeric ESG score, monthly refresh." },
      { name: "climate_score",            type: "STRING", description: "Climate score letter grade (A, B, C, D, F)." },
      { name: "emissions_t_per_m_rev",    type: "DOUBLE", description: "Scope 1+2 emissions intensity, tCO2e per $M revenue." },
      { name: "factor_quality",           type: "DOUBLE", description: "Quality factor loading (z-score)." },
      { name: "factor_momentum",          type: "DOUBLE", description: "Momentum factor loading (z-score)." },
    ],
    pricing: {
      unit: "per 1,000 enriched rows",
      amount: "$120",
      note: "First 500 rows / month free for new accounts. Subscription option flat-rates above 100k rows / month.",
    },
    version: "v1.4",
    lastUpdated: daysAgo(2),
    refreshCadence: "Reference data refreshed daily",
    apiEndpoint: "/api/models/portfolio-enrichment/invoke",
    productionMode: "clean-room",
    sampleRun: {
      inputs: [
        { ticker: "AAPL", weight: 0.067 },
        { ticker: "XOM",  weight: 0.041 },
        { ticker: "NEE",  weight: 0.018 },
        { ticker: "JPM",  weight: 0.052 },
        { ticker: "NVDA", weight: 0.061 },
      ],
      outputs: [
        { ticker: "AAPL", weight: 0.067, name: "Apple Inc.",         sector: "Information Technology",     sub_industry: "Technology Hardware",                  esg_rating: "AA",  esg_score: 74.2, climate_score: "B",  emissions_t_per_m_rev: 3.2,  factor_quality:  0.62, factor_momentum:  0.45 },
        { ticker: "XOM",  weight: 0.041, name: "Exxon Mobil Corp.",  sector: "Energy",                     sub_industry: "Integrated Oil & Gas",                 esg_rating: "BB",  esg_score: 32.6, climate_score: "F",  emissions_t_per_m_rev: 28.4, factor_quality:  0.38, factor_momentum: -0.12 },
        { ticker: "NEE",  weight: 0.018, name: "NextEra Energy Inc.",sector: "Utilities",                  sub_industry: "Electric Utilities",                   esg_rating: "AAA", esg_score: 80.9, climate_score: "A-", emissions_t_per_m_rev: 6.7,  factor_quality:  0.55, factor_momentum:  0.28 },
        { ticker: "JPM",  weight: 0.052, name: "JPMorgan Chase & Co.", sector: "Financials",               sub_industry: "Diversified Banks",                    esg_rating: "A",   esg_score: 58.1, climate_score: "C",  emissions_t_per_m_rev: 1.4,  factor_quality:  0.71, factor_momentum:  0.19 },
        { ticker: "NVDA", weight: 0.061, name: "NVIDIA Corp.",       sector: "Information Technology",     sub_industry: "Semiconductors",                       esg_rating: "A",   esg_score: 64.4, climate_score: "B",  emissions_t_per_m_rev: 2.1,  factor_quality:  0.66, factor_momentum:  1.24 },
      ],
    },
  },
  {
    id: "issuer-reference",
    name: "Issuer Reference Lookup",
    tagline: "Ticker / CUSIP / ISIN → canonical reference data (name, FIGI, LEI, classification, market cap).",
    description:
      "Send any common identifier; receive the full canonical reference for that issuer — issuer name, primary listing exchange, country of incorporation, currency, GICS classification, market-cap tier, share-class details, and all the cross-walked identifiers (FIGI, LEI, primary CUSIP, primary ISIN). Foundational for any analytics pipeline that needs to normalize disparate data sources.",
    category: "Enrichment",
    tags: ["Reference", "FIGI", "LEI", "Cross-walk", "Classification"],
    methodology:
      "Maintained from a daily merge of primary-source reference feeds (exchange notices, regulatory filings) and verified cross-walks for ~50,000 active global equities and ~250,000 fixed-income instruments. Each row carries a provenance pointer so subscribers know which source confirmed which field. The lookup runs in a private compute environment — your input identifiers are never bulk-exfiltrated, only matching rows are returned.",
    inputs: [
      { name: "identifier", type: "STRING", description: "Identifier value (ticker, CUSIP, ISIN, FIGI, LEI, SEDOL).", example: "AAPL" },
      { name: "identifier_type", type: "STRING", description: "Identifier kind: 'ticker' | 'cusip' | 'isin' | 'figi' | 'lei' | 'sedol'.", example: "ticker" },
    ],
    outputs: [
      { name: "issuer_name",         type: "STRING", description: "Canonical issuer name." },
      { name: "primary_exchange",    type: "STRING", description: "Primary listing exchange (ISO MIC code)." },
      { name: "country_of_inc",      type: "STRING", description: "Country of incorporation (ISO 3166 alpha-2)." },
      { name: "currency",            type: "STRING", description: "Primary listing currency (ISO 4217)." },
      { name: "gics_sector",         type: "STRING", description: "GICS sector." },
      { name: "gics_sub_industry",   type: "STRING", description: "GICS sub-industry." },
      { name: "market_cap_tier",     type: "STRING", description: "Mega / Large / Mid / Small / Micro." },
      { name: "primary_ticker",      type: "STRING", description: "Primary-listing ticker." },
      { name: "isin",                type: "STRING", description: "Cross-walked ISIN." },
      { name: "cusip",               type: "STRING", description: "Cross-walked CUSIP (where applicable)." },
      { name: "figi",                type: "STRING", description: "Cross-walked Bloomberg FIGI." },
      { name: "lei",                 type: "STRING", description: "Cross-walked Legal Entity Identifier." },
    ],
    pricing: {
      unit: "per 1,000 lookups",
      amount: "$80",
      note: "Free for the first 200 lookups / month. Bulk-rate tiers for ETL pipelines above 1M / month.",
    },
    version: "v3.0",
    lastUpdated: daysAgo(1),
    refreshCadence: "Reference data refreshed daily",
    apiEndpoint: "/api/models/issuer-reference/invoke",
    productionMode: "api",
    sampleRun: {
      inputs: [
        { identifier: "AAPL",  identifier_type: "ticker" },
        { identifier: "US0378331005", identifier_type: "isin" },
        { identifier: "BBG000B9XRY4", identifier_type: "figi" },
      ],
      outputs: [
        { issuer_name: "Apple Inc.",  primary_exchange: "XNAS", country_of_inc: "US", currency: "USD", gics_sector: "Information Technology", gics_sub_industry: "Technology Hardware, Storage & Peripherals", market_cap_tier: "Mega", primary_ticker: "AAPL", isin: "US0378331005", cusip: "037833100", figi: "BBG000B9XRY4", lei: "HWUPKR0MPOU8FGXBT394" },
        { issuer_name: "Apple Inc.",  primary_exchange: "XNAS", country_of_inc: "US", currency: "USD", gics_sector: "Information Technology", gics_sub_industry: "Technology Hardware, Storage & Peripherals", market_cap_tier: "Mega", primary_ticker: "AAPL", isin: "US0378331005", cusip: "037833100", figi: "BBG000B9XRY4", lei: "HWUPKR0MPOU8FGXBT394" },
        { issuer_name: "Apple Inc.",  primary_exchange: "XNAS", country_of_inc: "US", currency: "USD", gics_sector: "Information Technology", gics_sub_industry: "Technology Hardware, Storage & Peripherals", market_cap_tier: "Mega", primary_ticker: "AAPL", isin: "US0378331005", cusip: "037833100", figi: "BBG000B9XRY4", lei: "HWUPKR0MPOU8FGXBT394" },
      ],
    },
  },
  {
    id: "identifier-resolution",
    name: "Identifier Resolution",
    tagline: "Translate any identifier (ticker, CUSIP, ISIN, FIGI, LEI, SEDOL) to all the others.",
    description:
      "The cross-walk every integration team eventually needs. Send an identifier of any common type; receive the matching identifiers of every other type plus an effective-date stamp (so historical re-walks of merger / split events stay consistent). Powers reconciliation, vendor migration, and consolidated portfolio reporting across systems that don't agree on a primary key.",
    category: "Enrichment",
    tags: ["Cross-walk", "FIGI", "LEI", "ISIN", "Reconciliation"],
    methodology:
      "Daily snapshot of cross-walked identifiers built from exchange notices, ANNA (ISIN), CUSIP Global Services, Bloomberg OpenFIGI, GLEIF (LEI), and exchange-published SEDOL feeds. Historical rows preserved so you can re-walk a portfolio as-of any historical date and get the IDs that were valid then — important for backtests around mergers, name changes, and reverse splits.",
    inputs: [
      { name: "identifier",      type: "STRING", description: "Identifier value.", example: "037833100" },
      { name: "identifier_type", type: "STRING", description: "'ticker' | 'cusip' | 'isin' | 'figi' | 'lei' | 'sedol'.", example: "cusip" },
      { name: "as_of_date",      type: "DATE",   description: "Optional. Returns the cross-walk as it was on that date. Defaults to today.", example: "2026-04-01" },
    ],
    outputs: [
      { name: "ticker", type: "STRING", description: "Primary-listing ticker." },
      { name: "cusip",  type: "STRING", description: "CUSIP (US securities)." },
      { name: "isin",   type: "STRING", description: "International Securities Identification Number." },
      { name: "figi",   type: "STRING", description: "Bloomberg Financial Instrument Global Identifier." },
      { name: "lei",    type: "STRING", description: "Legal Entity Identifier (issuer-level)." },
      { name: "sedol",  type: "STRING", description: "Stock Exchange Daily Official List (LSE / international)." },
      { name: "as_of",  type: "DATE",   description: "Effective date of the returned cross-walk." },
    ],
    pricing: {
      unit: "per 1,000 resolutions",
      amount: "$60",
      note: "Cheaper than reference lookup because no extended attributes are returned. Same volume tiering above 1M / month.",
    },
    version: "v2.1",
    lastUpdated: daysAgo(1),
    refreshCadence: "Daily snapshot · historical cross-walks preserved",
    apiEndpoint: "/api/models/identifier-resolution/invoke",
    productionMode: "api",
    sampleRun: {
      inputs: [
        { identifier: "037833100",   identifier_type: "cusip" },
        { identifier: "MSFT",        identifier_type: "ticker" },
        { identifier: "US67066G1040",identifier_type: "isin",  as_of_date: "2025-09-30" },
      ],
      outputs: [
        { ticker: "AAPL", cusip: "037833100",  isin: "US0378331005", figi: "BBG000B9XRY4", lei: "HWUPKR0MPOU8FGXBT394", sedol: "2046251", as_of: "2026-05-22" },
        { ticker: "MSFT", cusip: "594918104",  isin: "US5949181045", figi: "BBG000BPH459", lei: "INR2EJN1ERAN0W5ZP974", sedol: "2588173", as_of: "2026-05-22" },
        { ticker: "NVDA", cusip: "67066G104",  isin: "US67066G1040", figi: "BBG000BBJQV0", lei: "549300JF9OWWFL0EZW43", sedol: "2379504", as_of: "2025-09-30" },
      ],
    },
  },
  {
    id: "index-membership",
    name: "Index Membership Lookup",
    tagline: "Ticker → every index the name belongs to, with weight and effective dates.",
    description:
      "For each input ticker, returns the indexes it currently belongs to — flagship benchmarks (S&P 500, MSCI World, Russell 3000, FTSE All-World, EuroStoxx 600), sector / style / factor sub-indexes, and ESG-screened variants — along with the security's weight in each and the date it was added. Critical for benchmarking, performance attribution, and rebalance forecasting.",
    category: "Enrichment",
    tags: ["Indexes", "Benchmarks", "Weights", "Rebalance"],
    methodology:
      "Index composition tables refreshed nightly from each index provider's published constituents feed (S&P, MSCI, FTSE, Russell, STOXX, Nasdaq). Weights derived from the index provider's most recent rebalance plus intra-rebalance market-cap drift. Historical compositions preserved so backtests can use point-in-time membership without survivorship bias.",
    inputs: [
      { name: "ticker", type: "STRING", description: "Holding ticker.", example: "NVDA" },
      { name: "as_of_date", type: "DATE", description: "Optional. Returns memberships as of that date. Defaults to today.", example: "2026-04-01" },
    ],
    outputs: [
      { name: "ticker",        type: "STRING", description: "Echoed input ticker." },
      { name: "index_code",    type: "STRING", description: "Index identifier (e.g. 'SPX', 'MSCI_WORLD', 'RUSSELL_3000')." },
      { name: "index_name",    type: "STRING", description: "Human-readable index name." },
      { name: "weight_pct",    type: "DOUBLE", description: "Security's weight in the index, as a percentage." },
      { name: "added_date",    type: "DATE",   description: "Date the security was added to the index." },
      { name: "rebalance_date", type: "DATE",  description: "Date of the rebalance that set the current weight." },
    ],
    pricing: {
      unit: "per ticker, per call",
      amount: "$0.40",
      note: "Subscription tier flat-rates the full Russell 3000 + MSCI ACWI + STOXX 600 universe for monthly recurring lookups.",
    },
    version: "v1.7",
    lastUpdated: daysAgo(2),
    refreshCadence: "Nightly composition refresh",
    apiEndpoint: "/api/models/index-membership/invoke",
    productionMode: "api",
    sampleRun: {
      inputs: [
        { ticker: "NVDA" },
        { ticker: "JPM" },
      ],
      outputs: [
        { ticker: "NVDA", index_code: "SPX",         index_name: "S&P 500",              weight_pct: 6.42, added_date: "2001-11-30", rebalance_date: "2026-03-21" },
        { ticker: "NVDA", index_code: "NDX",         index_name: "Nasdaq 100",           weight_pct: 8.91, added_date: "2001-12-17", rebalance_date: "2026-03-21" },
        { ticker: "NVDA", index_code: "MSCI_WORLD",  index_name: "MSCI World",           weight_pct: 4.18, added_date: "2002-05-01", rebalance_date: "2026-05-30" },
        { ticker: "NVDA", index_code: "RUSSELL_3000",index_name: "Russell 3000",         weight_pct: 5.27, added_date: "2001-06-30", rebalance_date: "2026-06-27" },
        { ticker: "NVDA", index_code: "SOX",         index_name: "Philadelphia Semiconductor", weight_pct: 14.92, added_date: "2000-01-04", rebalance_date: "2026-03-21" },
        { ticker: "JPM",  index_code: "SPX",         index_name: "S&P 500",              weight_pct: 1.34, added_date: "1969-03-31", rebalance_date: "2026-03-21" },
        { ticker: "JPM",  index_code: "DJI",         index_name: "Dow Jones Industrial Average", weight_pct: 3.21, added_date: "1991-05-06", rebalance_date: "2026-02-18" },
        { ticker: "JPM",  index_code: "KBE",         index_name: "S&P Banks Select Industry", weight_pct: 9.84, added_date: "2005-11-08", rebalance_date: "2026-03-21" },
      ],
    },
  },
  {
    id: "climate-var",
    name: "Climate VaR Model",
    tagline: "Portfolio-level temperature-rise impact under NGFS-aligned scenarios.",
    description:
      "Quantifies climate-driven losses for an equity or fixed-income portfolio under three forward-looking pathways: Orderly Net-Zero 2050, Disorderly Transition, and Hot House World. Combines physical risk (acute + chronic, asset-location-aware) and transition risk (policy, technology, market) into a single Value-at-Risk number per holding and per portfolio.",
    category: "Climate Risk",
    tags: ["NGFS", "Physical risk", "Transition risk", "VaR", "Forward-looking"],
    methodology:
      "Built on Helix's proprietary climate-aware DCF engine. Issuer-level emissions trajectories, downscaled physical hazards from CMIP6, and policy/carbon-price paths from NGFS Phase IV are joined to issuer-level financials and discounted under each scenario. Calibration is refreshed quarterly against actual issuer disclosures. The model never leaves Helix's side — only your inputs and the resulting Climate VaR per holding cross the boundary back to you.",
    inputs: [
      { name: "ticker", type: "STRING", description: "Holding ticker (US equities) or CUSIP/ISIN (fixed income).", example: "AAPL" },
      { name: "weight", type: "DOUBLE", description: "Portfolio weight as a fraction (0-1).", example: "0.034" },
      { name: "market_value_usd", type: "DOUBLE", description: "Position market value in USD.", example: "12450000.00" },
    ],
    outputs: [
      { name: "ticker", type: "STRING", description: "Echoed input ticker.", example: "AAPL" },
      { name: "scenario", type: "STRING", description: "Climate scenario name.", example: "Disorderly Transition" },
      { name: "climate_var_pct", type: "DOUBLE", description: "Climate VaR as a % of position market value.", example: "-8.4" },
      { name: "physical_component_pct", type: "DOUBLE", description: "Physical-risk portion of the VaR.", example: "-2.1" },
      { name: "transition_component_pct", type: "DOUBLE", description: "Transition-risk portion.", example: "-6.3" },
      { name: "contribution_pct", type: "DOUBLE", description: "Position's contribution to portfolio VaR.", example: "-0.29" },
    ],
    pricing: {
      unit: "per portfolio run",
      amount: "$2,400",
      note: "Includes all three scenarios. Volume pricing for ≥50 runs/mo.",
    },
    version: "v2.4",
    lastUpdated: daysAgo(38),
    refreshCadence: "Quarterly calibration · annual NGFS pathway update",
    apiEndpoint: "/api/models/climate-var/invoke",
    productionMode: "clean-room",
    sampleRun: {
      inputs: [
        { ticker: "AAPL", weight: 0.067, market_value_usd: 24500000 },
        { ticker: "XOM",  weight: 0.041, market_value_usd: 15000000 },
        { ticker: "NEE",  weight: 0.018, market_value_usd: 6600000  },
      ],
      outputs: [
        { ticker: "AAPL", scenario: "Disorderly Transition", climate_var_pct: -3.2, physical_component_pct: -1.4, transition_component_pct: -1.8, contribution_pct: -0.21 },
        { ticker: "XOM",  scenario: "Disorderly Transition", climate_var_pct: -22.6, physical_component_pct: -1.1, transition_component_pct: -21.5, contribution_pct: -0.93 },
        { ticker: "NEE",  scenario: "Disorderly Transition", climate_var_pct: 8.4, physical_component_pct: -2.4, transition_component_pct: 10.8, contribution_pct: 0.15 },
      ],
    },
  },
  {
    id: "factor-risk-model",
    name: "Multi-Factor Risk Model",
    tagline: "Decompose portfolio risk into style, sector, and country factors.",
    description:
      "Helix's institutional-grade equity risk model — 60+ factors covering style (value, momentum, quality, low-vol, growth), industry (GICS sub-industries), country, and currency. Returns predicted volatility, factor exposures, marginal contributions to risk, and an ex-ante tracking error vs any benchmark.",
    category: "Factor Risk",
    tags: ["Equity", "Multi-factor", "Tracking error", "GICS", "Style"],
    methodology:
      "Cross-sectional factor returns estimated weekly via a robust regression on ~12,000 global equities. Factor covariance matrix is exponentially weighted over 24 months with a Newey-West correction. Idiosyncratic risk is modeled as a heteroskedastic AR(1). The model engine and the calibration parameters stay on Helix's side; your holdings flow in and the per-position risk decomposition flows back — nothing else crosses the boundary.",
    inputs: [
      { name: "ticker", type: "STRING", description: "Holding ticker (any covered global equity).", example: "MSFT" },
      { name: "weight", type: "DOUBLE", description: "Portfolio weight (fraction).", example: "0.041" },
      { name: "benchmark_ticker", type: "STRING", description: "Optional benchmark for tracking-error mode (e.g. \"SPY\", \"ACWI\").", example: "SPY" },
    ],
    outputs: [
      { name: "metric", type: "STRING", description: "Output metric type: 'portfolio_vol', 'tracking_error', 'factor_exposure', 'marginal_risk'.", example: "factor_exposure" },
      { name: "key", type: "STRING", description: "Ticker (for position-level) or factor name (for factor-level).", example: "Momentum" },
      { name: "value", type: "DOUBLE", description: "Metric value (% for vol/TE, beta for exposures).", example: "0.74" },
    ],
    pricing: {
      unit: "per portfolio run",
      amount: "$1,800",
      note: "Quarterly refresh of factor returns included. Monthly subscription option available.",
    },
    version: "v3.1",
    lastUpdated: daysAgo(4),
    refreshCadence: "Weekly factor returns · 24-month covariance window",
    apiEndpoint: "/api/models/factor-risk-model/invoke",
    productionMode: "clean-room",
    sampleRun: {
      inputs: [
        { ticker: "MSFT", weight: 0.082, benchmark_ticker: "SPY" },
        { ticker: "NVDA", weight: 0.061, benchmark_ticker: "SPY" },
        { ticker: "JPM",  weight: 0.034, benchmark_ticker: "SPY" },
      ],
      outputs: [
        { metric: "portfolio_vol",   key: "annualized",  value: 17.4 },
        { metric: "tracking_error",  key: "vs SPY",       value: 3.8  },
        { metric: "factor_exposure", key: "Momentum",     value: 0.74 },
        { metric: "factor_exposure", key: "Quality",      value: 0.42 },
        { metric: "factor_exposure", key: "Value",        value: -0.31 },
        { metric: "marginal_risk",   key: "NVDA",         value: 4.2  },
      ],
    },
  },
  {
    id: "esg-forward-score",
    name: "ESG Forward Score",
    tagline: "Forward-looking ESG ratings — momentum, controversy risk, and rating trajectory.",
    description:
      "Goes beyond static ESG snapshots. The Forward Score combines a 24-month rating trajectory (improving / stable / deteriorating), a 90-day controversy-risk signal (NLP on news + regulatory filings), and pillar-level momentum (Environment / Social / Governance) into a 0-100 score with directional confidence.",
    category: "ESG",
    tags: ["ESG", "Ratings", "Controversy", "Forward-looking", "NLP"],
    methodology:
      "Combines Helix's published ESG ratings (point-in-time and historical) with a proprietary NLP layer over 12M+ news articles and regulatory filings per year. Controversy severity weighted by issuer revenue exposure. Pillar momentum estimated by Mann-Kendall trend test on the 24-month rating history. Score is the weighted blend (rating 0.4, controversy 0.3, momentum 0.3) calibrated against subsequent 12-month rating-action outcomes. The blend weights and the NLP model stay on Helix's side.",
    inputs: [
      { name: "ticker_or_isin", type: "STRING", description: "Issuer identifier — ticker (US equities) or ISIN (broader coverage).", example: "AAPL" },
      { name: "weight", type: "DOUBLE", description: "Portfolio weight (fraction). Used for portfolio-level aggregation.", example: "0.067" },
    ],
    outputs: [
      { name: "ticker_or_isin", type: "STRING", description: "Echoed input identifier.", example: "AAPL" },
      { name: "forward_score", type: "DOUBLE", description: "0-100 score; higher = better forward ESG outlook.", example: "74.2" },
      { name: "trajectory", type: "STRING", description: "Rating trajectory: 'improving' | 'stable' | 'deteriorating'.", example: "stable" },
      { name: "controversy_risk", type: "STRING", description: "'low' | 'medium' | 'high' | 'severe' — last 90 days.", example: "low" },
      { name: "e_momentum", type: "DOUBLE", description: "Environment pillar momentum, range [-1, 1].", example: "0.12" },
      { name: "s_momentum", type: "DOUBLE", description: "Social pillar momentum.", example: "-0.04" },
      { name: "g_momentum", type: "DOUBLE", description: "Governance pillar momentum.", example: "0.08" },
    ],
    pricing: {
      unit: "per portfolio run",
      amount: "$1,200",
      note: "Monthly refresh of underlying ratings. Supports portfolios up to 5,000 issuers.",
    },
    version: "v1.2",
    lastUpdated: daysAgo(8),
    refreshCadence: "Monthly rating refresh · daily controversy NLP",
    apiEndpoint: "/api/models/esg-forward-score/invoke",
    productionMode: "clean-room",
    sampleRun: {
      inputs: [
        { ticker_or_isin: "AAPL", weight: 0.067 },
        { ticker_or_isin: "XOM",  weight: 0.041 },
        { ticker_or_isin: "META", weight: 0.034 },
      ],
      outputs: [
        { ticker_or_isin: "AAPL", forward_score: 74.2, trajectory: "stable",        controversy_risk: "low",    e_momentum: 0.12,  s_momentum: -0.04, g_momentum: 0.08 },
        { ticker_or_isin: "XOM",  forward_score: 32.6, trajectory: "deteriorating", controversy_risk: "high",   e_momentum: -0.34, s_momentum: -0.18, g_momentum: -0.02 },
        { ticker_or_isin: "META", forward_score: 51.8, trajectory: "improving",     controversy_risk: "medium", e_momentum: 0.08,  s_momentum: 0.21,  g_momentum: 0.04 },
      ],
    },
  },
];

export function getModel(id: string): Model | undefined {
  return MODELS.find((m) => m.id === id);
}
