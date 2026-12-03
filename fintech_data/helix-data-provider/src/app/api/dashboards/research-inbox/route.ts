import { NextResponse } from "next/server";
import { unstable_cache } from "next/cache";
import { executeSql } from "@/lib/databricks-sql";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const RESEARCH_INBOX_CACHE_TAG = "dashboards-research-inbox";

type Row = unknown[];

export type ResearchNote = {
  reportId: string;
  title: string;
  author: string;
  publishedAt: string;
  category: string;
  region: string;
  tags: string[];
  summary: string;
  tickers: string[];
};

export type ResearchInboxPayload = {
  notes: ResearchNote[];
  categories: { name: string; count: number }[];
  regions: { name: string; count: number }[];
  asOf: string;
};

async function fetchReports(): Promise<Row[]> {
  // Most-recent first, with mentioned tickers aggregated as a comma list.
  const sql = `
    SELECT r.report_id,
           r.title,
           r.author,
           r.published_at,
           r.category,
           r.region,
           r.tags,
           r.summary,
           array_join(collect_set(t.ticker), ',') AS tickers
    FROM analyst_reports r
    LEFT JOIN report_ticker_mentions t
      ON r.report_id = t.report_id
    GROUP BY r.report_id, r.title, r.author, r.published_at, r.category, r.region, r.tags, r.summary
    ORDER BY r.published_at DESC
  `;
  const result = await executeSql(sql);
  return result.rows;
}

function parseTags(raw: string | null): string[] {
  if (!raw) return [];
  // Tags column appears to be a comma-separated or JSON-array string.
  const t = raw.trim();
  if (t.startsWith("[")) {
    try {
      const arr = JSON.parse(t) as unknown[];
      return arr.map((x) => String(x)).filter(Boolean);
    } catch {
      /* fall through */
    }
  }
  return t.split(/[,;]/).map((s) => s.trim()).filter(Boolean);
}

function buildPayload(rows: Row[]): ResearchInboxPayload {
  const notes: ResearchNote[] = rows.map((r) => {
    const [reportId, title, author, publishedAt, category, region, tags, summary, tickers] = r as [
      string, string, string, string, string, string, string | null, string | null, string | null,
    ];
    return {
      reportId,
      title,
      author,
      publishedAt,
      category,
      region,
      tags: parseTags(tags),
      summary: summary ?? "",
      tickers: tickers ? tickers.split(",").filter(Boolean) : [],
    };
  });

  const catCounts = new Map<string, number>();
  const regCounts = new Map<string, number>();
  for (const n of notes) {
    catCounts.set(n.category, (catCounts.get(n.category) ?? 0) + 1);
    regCounts.set(n.region, (regCounts.get(n.region) ?? 0) + 1);
  }
  const categories = Array.from(catCounts.entries())
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count);
  const regions = Array.from(regCounts.entries())
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count);

  const asOf = notes[0]?.publishedAt ?? "";

  return { notes, categories, regions, asOf };
}

const getPayload = unstable_cache(
  async (): Promise<ResearchInboxPayload> => {
    const rows = await fetchReports();
    return buildPayload(rows);
  },
  ["dashboards-research-inbox-payload"],
  { tags: [RESEARCH_INBOX_CACHE_TAG], revalidate: 3600 },
);

export async function GET() {
  try {
    const payload = await getPayload();
    return NextResponse.json(payload);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
