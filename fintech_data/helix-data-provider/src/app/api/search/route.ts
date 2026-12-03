import { NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/**
 * AI search for the topbar. Queries the unified `search_corpus_idx` Vector
 * Search index in HYBRID mode (ANN + full-text, merged via RRF) with the
 * managed reranker, and returns SearchHit-shaped rows the topbar renders
 * alongside its instant in-memory matches.
 */

const HOST = process.env.DATABRICKS_HOST ?? "";
const INDEX_SHORT = "search_corpus_idx";
// Request `text` too so the reranker can use the rich blob; we strip it from
// the response. The index columns are: id, kind, label, subtitle, href, text.
const COLUMNS = ["id", "kind", "label", "subtitle", "href", "text"];

function qualifyIndex(): string {
  const cat = process.env.DATABRICKS_DEFAULT_CATALOG;
  const sch = process.env.DATABRICKS_DEFAULT_SCHEMA;
  return cat && sch ? `${cat}.${sch}.${INDEX_SHORT}` : INDEX_SHORT;
}

// Prefer an SP-minted `all-apis` token (carries the vector-search scope), then
// a PAT, then the viewer OBO. Mirrors the research VS route + databricks-uc.ts.
let cachedSpToken: { token: string; expiresAt: number } | null = null;
async function mintSpAllApisToken(): Promise<string | null> {
  const cid = process.env.DATABRICKS_M2M_CLIENT_ID ?? process.env.DATABRICKS_CLIENT_ID;
  const secret = process.env.DATABRICKS_M2M_CLIENT_SECRET ?? process.env.DATABRICKS_CLIENT_SECRET;
  if (!cid || !secret || !HOST) return null;
  const now = Date.now();
  if (cachedSpToken && cachedSpToken.expiresAt > now + 60_000) return cachedSpToken.token;
  const auth = Buffer.from(`${cid}:${secret}`).toString("base64");
  const res = await fetch(`${HOST}/oidc/v1/token`, {
    method: "POST",
    headers: { Authorization: `Basic ${auth}`, "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ grant_type: "client_credentials", scope: "all-apis" }),
  });
  if (!res.ok) return null;
  const data = (await res.json()) as { access_token?: string; expires_in?: number };
  if (!data.access_token) return null;
  cachedSpToken = { token: data.access_token, expiresAt: now + (data.expires_in ?? 3600) * 1000 };
  return data.access_token;
}

async function resolveToken(userToken: string | null): Promise<string | null> {
  const sp = await mintSpAllApisToken();
  if (sp) return sp;
  const pat = process.env.DATABRICKS_TOKEN;
  if (pat) return pat;
  return userToken;
}

type RawIndexResponse = {
  manifest: { columns: { name: string }[] };
  result: { data_array: unknown[][] };
};

export async function POST(req: Request) {
  let body: { query?: unknown; numResults?: unknown };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }
  const query = typeof body.query === "string" ? body.query.trim() : "";
  if (!query) return NextResponse.json({ error: "Missing `query` string" }, { status: 400 });
  const numResults =
    typeof body.numResults === "number" && body.numResults > 0 ? Math.min(body.numResults, 25) : 8;

  const token = await resolveToken(req.headers.get("x-forwarded-access-token"));
  if (!token) {
    return NextResponse.json({ error: "No Databricks credentials available" }, { status: 500 });
  }

  try {
    const url = `${HOST}/api/2.0/vector-search/indexes/${qualifyIndex()}/query`;
    const res = await fetch(url, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        query_text: query,
        columns: COLUMNS,
        num_results: numResults,
        query_type: "hybrid",
        reranker: {
          model: "databricks_reranker",
          parameters: { columns_to_rerank: ["text", "label"] },
        },
      }),
      cache: "no-store",
    });
    if (!res.ok) {
      const text = await res.text();
      return NextResponse.json({ error: `AI search failed (${res.status}): ${text}` }, { status: 400 });
    }
    const data = (await res.json()) as RawIndexResponse;
    const cols = data.manifest?.columns?.map((c) => c.name) ?? [];
    const rows = data.result?.data_array ?? [];
    const results = rows.map((row) => {
      const o: Record<string, unknown> = {};
      cols.forEach((c, i) => (o[c] = row[i]));
      const score = row[row.length - 1];
      return {
        kind: String(o.kind ?? ""),
        primary: String(o.label ?? ""),
        subtitle: String(o.subtitle ?? ""),
        href: String(o.href ?? ""),
        score: typeof score === "number" ? score : Number(score),
      };
    });
    return NextResponse.json({ results });
  } catch (e) {
    return NextResponse.json(
      { error: e instanceof Error ? e.message : "AI search error" },
      { status: 500 },
    );
  }
}
