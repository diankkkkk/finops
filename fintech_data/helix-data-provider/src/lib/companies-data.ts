/**
 * Client-side helpers for /companies app pages.
 *
 * Queries `equity_universe_enriched` (+
 * news_events, earnings_calendar, report_ticker_mentions) via the existing
 * /api/sql/execute proxy. Parses the column-array result into typed rows
 * the React pages can render.
 */

export type CompanyRow = {
  ticker: string;
  name: string;
  sector: string;
  sub_industry: string;
  hq_city: string;
  hq_country: string;
  mkt_cap_usd_b: number;
  employees_k: number;
  founded: number;
  factor_quality: number;
  factor_momentum: number;
  factor_value: number;
  factor_low_vol: number;
  esg_letter: string;
  esg_score: number;
  climate_letter: string;
  carbon_intensity_t_per_m_rev: number;
  top_holder_1: string;
  top_holder_1_pct: number;
  top_holder_2: string;
  top_holder_2_pct: number;
  top_holder_3: string;
  top_holder_3_pct: number;
  last_close: number;
  pct_chg_1d: number;
  pct_chg_1w: number;
  pct_chg_1m: number;
  pct_chg_ytd: number;
};

export type NewsEvent = {
  event_date: string;
  ticker: string;
  category: string;
  sentiment: string;
  headline: string;
  body: string;
};

export type EarningsRow = {
  ticker: string;
  quarter: string;
  reporting_date: string;
  is_future: boolean;
  eps_estimate: number | null;
  eps_actual: number | null;
  surprise_pct: number | null;
};

export type ResearchMention = {
  report_id: string;
  title: string;
  category: string;
  published_at: string;
  summary: string;
};

type SqlResult = {
  schema: { name: string; type: string }[];
  rows: unknown[][];
  rowCount: number;
  elapsedMs: number;
};

/**
 * Databricks SQL warehouses return numeric cells as strings ("3450.0") and
 * booleans as the literal string "true". Parse cells based on the column's
 * SQL type so callers can rely on JS-native types.
 */
function parseCell(value: unknown, type: string): unknown {
  if (value == null) return null;
  const upper = type.toUpperCase();
  if (
    upper === "INT" ||
    upper === "INTEGER" ||
    upper === "BIGINT" ||
    upper === "LONG" ||
    upper === "DOUBLE" ||
    upper === "FLOAT" ||
    upper === "DECIMAL" ||
    upper.startsWith("DECIMAL")
  ) {
    if (typeof value === "number") return value;
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  if (upper === "BOOLEAN") {
    return value === true || value === "true";
  }
  return value;
}

async function querySql<T>(sql: string): Promise<T[]> {
  const res = await fetch("/api/sql/execute/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sql }),
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => `HTTP ${res.status}`);
    throw new Error(`SQL failed: ${detail.slice(0, 200)}`);
  }
  const data = (await res.json()) as SqlResult;
  return data.rows.map((row) => {
    const obj: Record<string, unknown> = {};
    data.schema.forEach((col, i) => {
      obj[col.name] = parseCell(row[i], col.type);
    });
    return obj as T;
  });
}

export async function fetchAllCompanies(): Promise<CompanyRow[]> {
  return querySql<CompanyRow>(
    `SELECT *
     FROM equity_universe_enriched
     ORDER BY mkt_cap_usd_b DESC`,
  );
}

export async function fetchCompany(ticker: string): Promise<CompanyRow | null> {
  const safe = ticker.replace(/[^A-Z0-9.-]/gi, "");
  const rows = await querySql<CompanyRow>(
    `SELECT *
     FROM equity_universe_enriched
     WHERE ticker = '${safe}'
     LIMIT 1`,
  );
  return rows[0] ?? null;
}

export async function fetchNewsForTicker(ticker: string, limit = 6): Promise<NewsEvent[]> {
  const safe = ticker.replace(/[^A-Z0-9.-]/gi, "");
  return querySql<NewsEvent>(
    `SELECT *
     FROM news_events
     WHERE ticker = '${safe}'
     ORDER BY event_date DESC
     LIMIT ${limit}`,
  );
}

export async function fetchEarningsForTicker(ticker: string): Promise<EarningsRow[]> {
  const safe = ticker.replace(/[^A-Z0-9.-]/gi, "");
  return querySql<EarningsRow>(
    `SELECT *
     FROM earnings_calendar
     WHERE ticker = '${safe}'
     ORDER BY reporting_date DESC`,
  );
}

export async function fetchResearchForTicker(ticker: string): Promise<ResearchMention[]> {
  const safe = ticker.replace(/[^A-Z0-9.-]/gi, "");
  return querySql<ResearchMention>(
    `SELECT r.report_id, r.title, r.category, CAST(r.published_at AS STRING) AS published_at, r.summary
     FROM analyst_reports r
     JOIN report_ticker_mentions m
       ON r.report_id = m.report_id
     WHERE m.ticker = '${safe}'
     ORDER BY r.published_at DESC`,
  );
}

/* ── research corpus (full notes) ────────────────────────────────── */

export type AnalystReport = {
  report_id: string;
  title: string;
  author: string;
  published_at: string;
  category: string;
  region: string;
  tags: string;
  summary: string;
  body: string;
  mention_count: number;
};

/* ── portfolio (per-persona holdings joined with enrichment) ─────── */

export type PortfolioHolding = {
  ticker: string;
  name: string;
  sector: string;
  sub_industry: string;
  target_weight: number;
  shares_held: number;
  avg_cost_basis: number;
  last_close: number;
  pct_chg_1d: number;
  pct_chg_ytd: number;
  factor_quality: number;
  factor_momentum: number;
  factor_value: number;
  factor_low_vol: number;
  esg_letter: string;
  esg_score: number;
  climate_letter: string;
  carbon_intensity_t_per_m_rev: number;
  added_at: string;
  portfolio_name: string;
};

export async function fetchPortfolioForPersona(personaId: string): Promise<PortfolioHolding[]> {
  const safe = personaId.replace(/[^a-z0-9-]/gi, "");
  return querySql<PortfolioHolding>(
    `SELECT
        p.ticker,
        e.name,
        e.sector,
        e.sub_industry,
        p.target_weight,
        p.shares_held,
        p.avg_cost_basis,
        e.last_close,
        e.pct_chg_1d,
        e.pct_chg_ytd,
        e.factor_quality,
        e.factor_momentum,
        e.factor_value,
        e.factor_low_vol,
        e.esg_letter,
        e.esg_score,
        e.climate_letter,
        e.carbon_intensity_t_per_m_rev,
        CAST(p.added_at AS STRING) AS added_at,
        p.portfolio_name
     FROM persona_portfolios p
     JOIN equity_universe_enriched e
       ON p.ticker = e.ticker
     WHERE p.persona_id = '${safe}'
     ORDER BY p.target_weight DESC`,
  );
}

export async function fetchAllAnalystReports(): Promise<AnalystReport[]> {
  return querySql<AnalystReport>(
    `SELECT
        r.report_id,
        r.title,
        r.author,
        CAST(r.published_at AS STRING) AS published_at,
        r.category,
        r.region,
        r.tags,
        r.summary,
        r.body,
        COALESCE(COUNT(m.ticker), 0) AS mention_count
     FROM analyst_reports r
     LEFT JOIN report_ticker_mentions m
       ON r.report_id = m.report_id
     GROUP BY r.report_id, r.title, r.author, r.published_at, r.category, r.region, r.tags, r.summary, r.body
     ORDER BY r.published_at DESC`,
  );
}

/* ── derived helpers ─────────────────────────────────────────────── */

export function formatChange(pct: number | null | undefined): { label: string; tone: "up" | "down" | "neutral" } {
  if (pct == null) return { label: "—", tone: "neutral" };
  const tone = pct > 0 ? "up" : pct < 0 ? "down" : "neutral";
  const sign = pct > 0 ? "+" : "";
  return { label: `${sign}${pct.toFixed(2)}%`, tone };
}

export function formatMktCap(b: number | null | undefined): string {
  if (b == null) return "—";
  if (b >= 1000) return `$${(b / 1000).toFixed(2)}T`;
  return `$${b.toFixed(0)}B`;
}
