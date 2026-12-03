import { NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const HOST = process.env.DATABRICKS_HOST ?? "";
const INDEX_SHORT = "analyst_reports_idx";
const DEFAULT_COLUMNS = [
  "report_id",
  "title",
  "author",
  "published_at",
  "category",
  "region",
  "tags",
  "summary",
];

// Qualify the index to the session catalog/schema so a fresh deployment works
// by setting DATABRICKS_DEFAULT_CATALOG/SCHEMA. (VS requires a fully-qualified
// index name — unlike the warehouse session, it can't resolve a bare name.)
function qualifyIndex(name: string | undefined): string {
  if (name && name.split(".").length === 3) return name;
  const cat = process.env.DATABRICKS_DEFAULT_CATALOG;
  const sch = process.env.DATABRICKS_DEFAULT_SCHEMA;
  const short = (name && name.trim()) || INDEX_SHORT;
  return cat && sch ? `${cat}.${sch}.${short}` : short;
}

// Vector Search requires a token with the `vector-search` scope. On Apps the
// OBO token usually lacks it, so prefer an SP-minted `all-apis` token (which
// carries vector-search), then a PAT override, then OBO. Mirrors databricks-uc.ts.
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

async function resolveToken(userToken: string | null): Promise<string> {
  const sp = await mintSpAllApisToken();
  if (sp) return sp;
  const pat = process.env.DATABRICKS_TOKEN;
  if (pat) return pat;
  if (userToken) return userToken;
  throw new Error(
    "No Databricks credentials with vector-search scope. On Apps, DATABRICKS_CLIENT_ID/SECRET are auto-injected; or set a DATABRICKS_TOKEN PAT.",
  );
}

type RawIndexResponse = {
  manifest: { columns: { name: string }[] };
  result: {
    data_array: unknown[][];
    row_count?: number;
  };
};

export async function POST(req: Request) {
  let body: { query?: unknown; indexName?: unknown; numResults?: unknown };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }

  const query = typeof body.query === "string" ? body.query.trim() : "";
  if (!query) {
    return NextResponse.json({ error: "Missing `query` string" }, { status: 400 });
  }

  const indexName = qualifyIndex(
    typeof body.indexName === "string" ? body.indexName : undefined,
  );
  const numResults =
    typeof body.numResults === "number" && body.numResults > 0
      ? Math.min(body.numResults, 25)
      : 8;

  const userToken = req.headers.get("x-forwarded-access-token");
  let token: string | null = null;
  try {
    token = await resolveToken(userToken);
  } catch {
    token = null;
  }

  if (!token) {
    return NextResponse.json(
      { error: "No Databricks credentials available" },
      { status: 500 },
    );
  }

  try {
    const t0 = Date.now();
    const url = `${HOST}/api/2.0/vector-search/indexes/${indexName}/query`;
    const res = await fetch(url, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        query_text: query,
        columns: DEFAULT_COLUMNS,
        num_results: numResults,
        // Hybrid = ANN + full-text in parallel, merged via Reciprocal Rank
        // Fusion — so exact keyword matches (tickers, titles) rank alongside
        // semantic intent. The managed reranker is an optional second pass
        // (~+10% quality); columns_to_rerank order matters and only the first
        // ~2000 chars per column are considered, so lead with the richest text.
        query_type: "hybrid",
        reranker: {
          model: "databricks_reranker",
          parameters: { columns_to_rerank: ["summary", "title"] },
        },
      }),
      cache: "no-store",
    });
    if (!res.ok) {
      const text = await res.text();
      return NextResponse.json(
        { error: `Vector Search query failed (${res.status}): ${text}` },
        { status: 400 },
      );
    }
    const data = (await res.json()) as RawIndexResponse;
    const columns = data.manifest?.columns?.map((c) => c.name) ?? [];
    const rows = data.result?.data_array ?? [];
    // The last column of each row is the similarity score (per Databricks VS).
    const results = rows.map((row) => {
      const obj: Record<string, unknown> = {};
      columns.forEach((c, i) => (obj[c] = row[i]));
      const score = row[row.length - 1];
      obj.score = typeof score === "number" ? score : Number(score);
      return obj;
    });
    return NextResponse.json({
      results,
      indexName,
      elapsedMs: Date.now() - t0,
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: message }, { status: 500 });
  }
}
