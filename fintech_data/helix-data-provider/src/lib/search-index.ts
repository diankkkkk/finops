/**
 * Universal-search index for the Helix topbar.
 *
 * Flattens every searchable entity in the app — companies (40 enriched
 * tickers), data products (~12), analytical models (~7), and research
 * notes (50) — into a single typed list. Loaded lazily on demand and
 * cached in module scope; companies + research notes are fetched from the
 * lakehouse via /api/sql/execute, products + models come from local
 * registries. Tiny enough that an in-memory substring match is fine
 * (~110 items).
 */

import { PRODUCTS } from "./products";
import { MODELS } from "./models";

export type SearchHit = {
  kind: "company" | "product" | "model" | "research";
  /** What the user types to find this entry. */
  primary: string;
  /** Aliases / synonyms — also matched. */
  aliases: string[];
  /** Subtitle shown in the dropdown row. */
  subtitle: string;
  /** Where the click goes. */
  href: string;
};

type CompanyRow = { ticker: string; name: string; sector: string; sub_industry: string };
type ResearchRow = { report_id: string; title: string; category: string; published_at: string };

let cache: SearchHit[] | null = null;
let inflight: Promise<SearchHit[]> | null = null;

export async function loadSearchIndex(): Promise<SearchHit[]> {
  if (cache) return cache;
  if (inflight) return inflight;
  inflight = (async () => {
    const [companies, research] = await Promise.all([
      fetchCompanies().catch(() => [] as CompanyRow[]),
      fetchResearch().catch(() => [] as ResearchRow[]),
    ]);
    const hits: SearchHit[] = [
      ...companies.map<SearchHit>((c) => ({
        kind: "company",
        primary: c.ticker,
        aliases: [c.name, c.sector, c.sub_industry],
        subtitle: `${c.name} · ${c.sector}`,
        href: `/companies/${c.ticker}`,
      })),
      ...PRODUCTS.map<SearchHit>((p) => ({
        kind: "product",
        primary: p.name,
        aliases: [p.id, p.table, ...p.domains, ...p.tags],
        subtitle: `Data product · ${p.domains[0] ?? "Helix"}`,
        href: `/products/${p.id}`,
      })),
      ...MODELS.map<SearchHit>((m) => ({
        kind: "model",
        primary: m.name,
        aliases: [m.id, m.category, ...m.tags],
        subtitle: `Model · ${m.category}`,
        href: `/models/${m.id}`,
      })),
      ...research.map<SearchHit>((r) => ({
        kind: "research",
        primary: r.title,
        aliases: [r.report_id, r.category],
        subtitle: `${r.report_id} · ${r.category} · ${r.published_at}`,
        href: `/research?open=${r.report_id}`,
      })),
    ];
    cache = hits;
    return hits;
  })();
  return inflight;
}

async function fetchCompanies(): Promise<CompanyRow[]> {
  const res = await fetch("/api/sql/execute/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      sql:
        "SELECT ticker, name, sector, sub_industry FROM equity_universe_enriched ORDER BY mkt_cap_usd_b DESC",
    }),
  });
  if (!res.ok) return [];
  const data = await res.json();
  return rowsToObjects<CompanyRow>(data);
}

async function fetchResearch(): Promise<ResearchRow[]> {
  const res = await fetch("/api/sql/execute/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      sql:
        "SELECT report_id, title, category, CAST(published_at AS STRING) AS published_at FROM analyst_reports ORDER BY published_at DESC",
    }),
  });
  if (!res.ok) return [];
  const data = await res.json();
  return rowsToObjects<ResearchRow>(data);
}

function rowsToObjects<T>(data: { schema: { name: string }[]; rows: unknown[][] }): T[] {
  const cols = data.schema.map((c) => c.name);
  return data.rows.map((row) => {
    const obj: Record<string, unknown> = {};
    cols.forEach((c, i) => (obj[c] = row[i]));
    return obj as T;
  });
}

/** Score a single hit against the user's query. Higher = better. 0 = no match. */
function score(hit: SearchHit, q: string): number {
  if (!q) return 0;
  const ql = q.toLowerCase();
  const primaryLower = hit.primary.toLowerCase();
  // Exact ticker / id match wins big.
  if (primaryLower === ql) return 100;
  // Primary starts with query.
  if (primaryLower.startsWith(ql)) return 80;
  // Aliases exact match.
  for (const a of hit.aliases) {
    if (a.toLowerCase() === ql) return 70;
  }
  // Primary contains query.
  if (primaryLower.includes(ql)) return 50;
  // Aliases contain query.
  for (const a of hit.aliases) {
    if (a.toLowerCase().includes(ql)) return 30;
  }
  return 0;
}

/** Match the index against a query string, return top N. */
export function rankSearch(index: SearchHit[], q: string, limit = 8): SearchHit[] {
  if (!q.trim()) return [];
  return index
    .map((h) => ({ h, s: score(h, q) }))
    .filter((x) => x.s > 0)
    .sort((a, b) => b.s - a.s)
    .slice(0, limit)
    .map((x) => x.h);
}
