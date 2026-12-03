import { NextResponse } from "next/server";
import { unstable_cache } from "next/cache";
import { executeSql } from "@/lib/databricks-sql";
import { RESEARCH_INBOX_CACHE_TAG } from "../route";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Row = unknown[];

export type ResearchNoteFull = {
  reportId: string;
  title: string;
  author: string;
  publishedAt: string;
  category: string;
  region: string;
  tags: string[];
  summary: string;
  body: string;
  tickers: string[];
};

function parseTags(raw: string | null): string[] {
  if (!raw) return [];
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

function buildFetch(id: string) {
  // Inline-only ID for cache key — the reportId is the unit of cache.
  return unstable_cache(
    async (): Promise<ResearchNoteFull | null> => {
      const safe = id.replace(/'/g, "''");
      const sql = `
        SELECT r.report_id, r.title, r.author, r.published_at, r.category, r.region,
               r.tags, r.summary, r.body,
               array_join(collect_set(t.ticker), ',') AS tickers
        FROM analyst_reports r
        LEFT JOIN report_ticker_mentions t
          ON r.report_id = t.report_id
        WHERE r.report_id = '${safe}'
        GROUP BY r.report_id, r.title, r.author, r.published_at, r.category, r.region,
                 r.tags, r.summary, r.body
      `;
      const result = await executeSql(sql);
      if (result.rows.length === 0) return null;
      const [reportId, title, author, publishedAt, category, region, tags, summary, body, tickers] = result.rows[0] as [
        string, string, string, string, string, string, string | null, string | null, string | null, string | null,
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
        body: body ?? "",
        tickers: tickers ? tickers.split(",").filter(Boolean) : [],
      };
    },
    ["dashboards-research-inbox-note", id],
    { tags: [RESEARCH_INBOX_CACHE_TAG], revalidate: 3600 },
  );
}

export async function GET(_req: Request, ctx: { params: Promise<{ id: string }> }) {
  try {
    const { id } = await ctx.params;
    const fetcher = buildFetch(id);
    const note = await fetcher();
    if (!note) return NextResponse.json({ error: "Not found" }, { status: 404 });
    return NextResponse.json(note);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
