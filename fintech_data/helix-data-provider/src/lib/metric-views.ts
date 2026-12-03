/**
 * Certified Helix metrics — Unity Catalog Metric Views that operationalize
 * ontology concepts. Each metric view declares measures + dimensions in YAML
 * and is governed by UC; Genie spaces, AI/BI Dashboards, and SQL clients all
 * resolve to the same canonical computation.
 *
 * `implementsConcept` is the join key to the ontology — it must match a
 * `term` field on a ProductConcept somewhere in PRODUCTS. The ontology page
 * surfaces these as the "Certified metric" implementation for each concept.
 */

import { daysAgo } from "@/lib/relative-time";

export type MetricMeasure = {
  name: string;
  /** SQL expression in metric-view source space. */
  expr: string;
  description: string;
};

export type MetricDimension = {
  name: string;
  expr: string;
  description: string;
};

export type MetricConsumer = {
  kind: "genie" | "dashboard" | "workbench" | "dock" | "mcp" | "sql";
  /** Optional sub-label (e.g. the specific Genie space / dashboard). The
   *  surface name itself comes from the kind, so universal consumers omit it. */
  label?: string;
  /** Navigable target, or omit for non-route surfaces (the dock, raw SQL). */
  href?: string;
};

/**
 * Every governed metric view resolves the SAME definition across all of these
 * surfaces — that's the UC Metric View value prop ("define once, consumed
 * everywhere"). These four apply to every metric, alongside the per-metric
 * Genie space + dashboard. All map to real surfaces in this app:
 *   - SQL Workbench  → power users run MEASURE() directly (/workbench)
 *   - Ask Helix      → the in-app AI dock answers off the same definition
 *   - MCP agents     → /api/mcp/ask-helix + external clients (/connect-ai)
 *   - Subscriber SQL → the Statement Execution API every surface calls
 */
export const UNIVERSAL_METRIC_CONSUMERS: MetricConsumer[] = [
  { kind: "workbench", href: "/workbench" },
  { kind: "dock" },
  { kind: "mcp", href: "/connect-ai" },
  { kind: "sql" },
];

export type MetricView = {
  id: string;
  /** Last segment of the UC path. */
  name: string;
  /** Full UC three-part name. */
  fullName: string;
  /** One-line subtitle. */
  description: string;
  /** Ontology concept term this metric implements. Must match ProductConcept.term. */
  implementsConcept: string;
  /** Data product ids that feed this metric view. */
  sourceProductIds: string[];
  measures: MetricMeasure[];
  dimensions: MetricDimension[];
  /** Optional default filter clause used in the metric-view `source` block. */
  defaultFilter?: string;
  /** Surfaces that consume this metric view. */
  consumers: MetricConsumer[];
  /** Authoring info shown alongside the YAML. */
  version: string;
  lastUpdated: string;
};

export const METRIC_VIEWS: MetricView[] = [
  {
    id: "sector-ytd-total-return",
    name: "sector_ytd_total_return",
    fullName: "sector_ytd_total_return",
    description:
      "Year-to-date total return by GICS sector. MIN_BY / MAX_BY pin to first and latest trading day in the YTD window.",
    implementsConcept: "Total Return",
    sourceProductIds: ["equity-prices-daily", "equity-universe"],
    defaultFilter: "date >= date_trunc('YEAR', current_date())",
    dimensions: [
      { name: "sector",  expr: "u.sector",   description: "GICS sector (joins equity_universe)" },
      { name: "ticker",  expr: "ticker",     description: "S&P 500 constituent ticker" },
      { name: "date",    expr: "date",       description: "Trading date" },
    ],
    measures: [
      {
        name: "ytd_total_return_pct",
        expr: "(MAX_BY(adj_close, date) / MIN_BY(adj_close, date) - 1) * 100",
        description: "Total return % since Jan 1 — aligns with the Total Return ontology concept.",
      },
      {
        name: "latest_close",
        expr: "MAX_BY(adj_close, date)",
        description: "Latest adjusted close in the YTD window.",
      },
    ],
    consumers: [
      { kind: "genie",     label: "Equity Markets",          href: "/genie?space=equity-markets" },
      { kind: "dashboard", label: "Equity Markets Dashboard" },
    ],
    version: "1.3",
    lastUpdated: daysAgo(5),
  },
  {
    id: "ig-hy-oas-spread",
    name: "ig_hy_oas_spread",
    fullName: "ig_hy_oas_spread",
    description:
      "Option-Adjusted Spread differential between High Yield and Investment Grade indices. The canonical risk-on/risk-off proxy.",
    implementsConcept: "OAS",
    sourceProductIds: ["fred-series"],
    defaultFilter: "series_id IN ('BAMLC0A0CM', 'BAMLH0A0HYM2')",
    dimensions: [
      { name: "date",      expr: "date",      description: "Observation date" },
      { name: "series_id", expr: "series_id", description: "FRED series identifier (BAMLC0A0CM = IG Master OAS, BAMLH0A0HYM2 = HY Master OAS)" },
    ],
    measures: [
      {
        name: "ig_oas_bp",
        expr: "MAX(CASE WHEN series_id = 'BAMLC0A0CM' THEN value END)",
        description: "US IG Master OAS, basis points.",
      },
      {
        name: "hy_oas_bp",
        expr: "MAX(CASE WHEN series_id = 'BAMLH0A0HYM2' THEN value END)",
        description: "US HY Master OAS, basis points.",
      },
      {
        name: "hy_minus_ig_bp",
        expr: "MAX(CASE WHEN series_id = 'BAMLH0A0HYM2' THEN value END) - MAX(CASE WHEN series_id = 'BAMLC0A0CM' THEN value END)",
        description: "HY OAS minus IG OAS, basis points.",
      },
    ],
    consumers: [
      { kind: "genie",     label: "Bond Risk Insights",     href: "/genie?space=bond-risk" },
      { kind: "dashboard", label: "Bond Risk Dashboard" },
    ],
    version: "2.1",
    lastUpdated: daysAgo(5),
  },
  {
    id: "treasury-curve-2s10s",
    name: "treasury_curve_2s10s",
    fullName: "treasury_curve_2s10s",
    description:
      "Spread between the 10-Year and 2-Year US Treasury constant-maturity yields. Negative values signal a yield-curve inversion.",
    implementsConcept: "Treasury Constant Maturity",
    sourceProductIds: ["fred-series"],
    defaultFilter: "series_id IN ('DGS2','DGS10')",
    dimensions: [
      { name: "date", expr: "date", description: "Observation date" },
    ],
    measures: [
      {
        name: "dgs10_pct",
        expr: "MAX(CASE WHEN series_id = 'DGS10' THEN value END)",
        description: "10-Year Treasury constant-maturity yield, percent.",
      },
      {
        name: "dgs2_pct",
        expr: "MAX(CASE WHEN series_id = 'DGS2' THEN value END)",
        description: "2-Year Treasury constant-maturity yield, percent.",
      },
      {
        name: "spread_bp",
        expr: "(MAX(CASE WHEN series_id = 'DGS10' THEN value END) - MAX(CASE WHEN series_id = 'DGS2' THEN value END)) * 100",
        description: "10Y minus 2Y in basis points.",
      },
    ],
    consumers: [
      { kind: "genie",     label: "Bond Risk Insights",     href: "/genie?space=bond-risk" },
      { kind: "dashboard", label: "Bond Risk Dashboard" },
    ],
    version: "1.5",
    lastUpdated: daysAgo(5),
  },
  {
    id: "policy-rate-path",
    name: "policy_rate_path",
    fullName: "policy_rate_path",
    description:
      "Effective Federal Funds rate path with month-over-month delta — the canonical view of Fed policy stance.",
    implementsConcept: "Federal Funds Rate",
    sourceProductIds: ["fred-series"],
    defaultFilter: "series_id = 'FEDFUNDS'",
    dimensions: [
      { name: "date", expr: "date", description: "Month-end observation" },
    ],
    measures: [
      {
        name: "effr_pct",
        expr: "AVG(value)",
        description: "Effective Federal Funds Rate, percent.",
      },
    ],
    consumers: [
      { kind: "genie",     label: "Bond Risk Insights", href: "/genie?space=bond-risk" },
      { kind: "genie",     label: "Stress Testing & Capital", href: "/genie?space=stress-testing" },
    ],
    version: "1.2",
    lastUpdated: daysAgo(5),
  },
  {
    id: "bank-net-income-qoq",
    name: "bank_net_income_qoq",
    fullName: "bank_net_income_qoq",
    description:
      "Quarterly net income per bank with QoQ growth, joined to the bank universe for category-level rollups.",
    implementsConcept: "Net Income",
    sourceProductIds: ["bank-financials-quarterly", "bank-universe"],
    defaultFilter: "statement = 'income' AND line_item = 'Net Income'",
    dimensions: [
      { name: "ticker",     expr: "ticker",     description: "Bank ticker" },
      { name: "bank_name",  expr: "u.name",     description: "Bank holding company name" },
      { name: "category",   expr: "u.category", description: "GSIB / Large / Custodian / Broker / Regional / Specialty" },
      { name: "period_end", expr: "period_end", description: "Quarter-end date" },
    ],
    measures: [
      {
        name: "net_income_usd",
        expr: "SUM(value)",
        description: "Quarterly net income in USD (long-format aggregation across statement/line_item).",
      },
    ],
    consumers: [
      { kind: "genie",     label: "Stress Testing & Capital", href: "/genie?space=stress-testing" },
      { kind: "dashboard", label: "Stress Testing Dashboard" },
    ],
    version: "1.1",
    lastUpdated: daysAgo(5),
  },
  {
    id: "sector-dividend-yield-ttm",
    name: "sector_dividend_yield_ttm",
    fullName: "sector_dividend_yield_ttm",
    description:
      "Trailing-twelve-month dividend yield by GICS sector, computed from declared cash dividends and adjusted close.",
    implementsConcept: "Dividend",
    sourceProductIds: ["corporate-actions", "equity-universe-enriched"],
    defaultFilter: "dividends > 0 AND date >= current_date() - INTERVAL 12 MONTH",
    dimensions: [
      { name: "sector", expr: "u.sector", description: "GICS sector" },
      { name: "ticker", expr: "ticker",   description: "S&P 500 constituent ticker" },
      { name: "date",   expr: "date",     description: "Dividend declaration date" },
    ],
    measures: [
      {
        name: "ttm_dividends_per_share",
        expr: "SUM(dividends)",
        description: "Trailing-twelve-month declared dividends per share.",
      },
      {
        name: "ttm_dividend_yield_pct",
        expr: "(SUM(dividends) / NULLIF(AVG(u.last_close), 0)) * 100",
        description: "TTM dividends over the latest enriched close, percent.",
      },
    ],
    consumers: [
      { kind: "genie",     label: "Equity Markets",          href: "/genie?space=equity-markets" },
      { kind: "dashboard", label: "Equity Markets Dashboard" },
    ],
    version: "1.1",
    lastUpdated: daysAgo(5),
  },
];

/** Look up by id (for detail anchors). */
export function getMetricView(id: string): MetricView | undefined {
  return METRIC_VIEWS.find((m) => m.id === id);
}

/** All metrics implementing a given ontology concept term. */
export function metricsForConcept(term: string): MetricView[] {
  return METRIC_VIEWS.filter((m) => m.implementsConcept === term);
}

/** All metrics that source from a given data product (used for product-detail surfaces). */
export function metricsUsingProduct(productId: string): MetricView[] {
  return METRIC_VIEWS.filter((m) => m.sourceProductIds.includes(productId));
}

/**
 * Render a metric view as Databricks Metric View YAML. Approximates the real
 * schema (version, source, dimensions, measures) — close enough for demo.
 */
export function toMetricViewYaml(m: MetricView): string {
  const lines: string[] = [];
  lines.push(`version: 0.1`);
  lines.push(`# UC name: ${m.fullName}`);
  lines.push(`# Implements concept: helix:${slugifyTerm(m.implementsConcept)}`);
  lines.push(``);
  lines.push(`source: |`);
  lines.push(`  SELECT *`);
  lines.push(`  FROM ${m.sourceProductIds.map(productIdToTable).filter(Boolean).join(", ")}`);
  if (m.defaultFilter) {
    lines.push(`  WHERE ${m.defaultFilter}`);
  }
  lines.push(``);
  lines.push(`dimensions:`);
  for (const d of m.dimensions) {
    lines.push(`  - name: ${d.name}`);
    lines.push(`    expr: ${d.expr}`);
  }
  lines.push(``);
  lines.push(`measures:`);
  for (const me of m.measures) {
    lines.push(`  - name: ${me.name}`);
    lines.push(`    expr: ${me.expr.includes("\n") ? `|\n      ${me.expr.replace(/\n/g, "\n      ")}` : me.expr}`);
  }
  return lines.join("\n");
}

function slugifyTerm(term: string): string {
  return term.toLowerCase().replace(/[^a-z0-9\s-]/g, "").replace(/\s+/g, "-");
}

/** Map a product id to its UC table name. Best-effort; falls back to the id. */
function productIdToTable(id: string): string {
  const map: Record<string, string> = {
    "equity-universe":           "equity_universe u",
    "equity-prices-daily":       "equity_prices_daily p",
    "corporate-actions":         "corporate_actions c",
    "bond-etf-universe":         "bond_etf_universe e",
    "bond-etf-prices-daily":     "bond_etf_prices_daily ep",
    "fred-series":               "fred_series fr",
    "bank-universe":             "bank_universe u",
    "bank-financials-quarterly": "bank_financials_quarterly f",
    "macro-scenarios":           "macro_scenarios ms",
  };
  return map[id] ?? id;
}
