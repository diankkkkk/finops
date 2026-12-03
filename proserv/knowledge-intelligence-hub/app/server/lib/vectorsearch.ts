/**
 * Vector Search semantic retrieval for Discover.
 *
 * Queries the Delta Sync index (vs_asset_index) via the Vector Search REST
 * API, as the app service principal, and returns the semantically ranked
 * asset ids for a query. Entitlement is still enforced downstream in SQL, so
 * this only reorders/selects candidates — it never widens what a user can see.
 *
 * If the index is unavailable (still provisioning, or VS not configured), it
 * returns null and the caller falls back to keyword matching, so Discover
 * never breaks.
 */
import { spHeaders } from './auth.js';

const INDEX =
  process.env.VS_INDEX_NAME ??
  'proserv.knowledge_intelligence_hub.vs_asset_index';

function host(): string {
  return (process.env.DATABRICKS_HOST ?? '')
    .replace(/\/$/, '')
    .replace(/^(?!https?:\/\/)/, 'https://');
}

export type SemanticHit = { assetId: string; score: number };

/**
 * Return semantically ranked asset ids for a query, best-first, or null on any
 * failure. `numResults` caps how many candidates VS returns.
 */
export async function semanticAssetIds(
  query: string,
  numResults = 40,
): Promise<SemanticHit[] | null> {
  const h = host();
  if (!h || !query.trim()) return null;
  try {
    const headers = await spHeaders();
    headers.set('Content-Type', 'application/json');
    const resp = await fetch(
      `${h}/api/2.0/vector-search/indexes/${INDEX}/query`,
      {
        method: 'POST',
        headers,
        signal: AbortSignal.timeout(15000),
        body: JSON.stringify({
          query_text: query,
          columns: ['asset_id'],
          num_results: numResults,
        }),
      },
    );
    if (!resp.ok) return null;
    const data = (await resp.json()) as {
      result?: { data_array?: Array<Array<unknown>> };
      manifest?: { columns?: Array<{ name: string }> };
    };
    const rows = data.result?.data_array ?? [];
    if (rows.length === 0) return null;
    // Delta Sync query returns [<columns...>, score] per row.
    const hits: SemanticHit[] = rows.map((r) => ({
      assetId: String(r[0]),
      score: typeof r[r.length - 1] === 'number' ? (r[r.length - 1] as number) : 0,
    }));
    return hits;
  } catch {
    return null;
  }
}
