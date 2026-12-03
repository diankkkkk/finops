import { Application } from 'express';
import { getWorkspaceClient } from '@databricks/appkit';

interface AppKitWithServer {
  server: { extend(fn: (app: Application) => void): void };
}

// Whitelist: dataset id → bare table name in state_street_demo_catalog.fi_demo.
// Keep in sync with client/src/data/datasets.ts. Only these ids can be previewed,
// so the table name is never taken from untrusted input (no SQL injection).
const TABLE_BY_ID: Record<string, string> = {
  'bronze-documents': 'bronze_documents',
  'silver-extracted-sentiment': 'silver_extracted_sentiment',
  'silver-categorized-events': 'silver_categorized_events',
  'silver-cross-source-agreement': 'silver_cross_source_agreement',
  'silver-signal-features-daily': 'silver_signal_features_daily',
  'silver-issuer-spread-daily': 'silver_issuer_spread_daily',
  'gold-altdata-signal-daily': 'gold_altdata_signal_daily',
  'gold-experiment-runs': 'gold_experiment_runs',
  'gold-research-memory': 'gold_research_memory',
  'gold-factor-model-metrics': 'gold_factor_model_metrics',
  'gold-factor-model-predictions-daily': 'gold_factor_model_predictions_daily',
  'gold-factor-model-lift-by-sector': 'gold_factor_model_lift_by_sector',
  'gold-altsig-attribution-daily': 'gold_altsig_attribution_daily',
  'gold-backtest-equity-curve': 'gold_backtest_equity_curve',
  'gold-altdata-categories': 'gold_altdata_categories',
  'gold-altdata-ablation': 'gold_altdata_ablation',
  'gold-altdata-forward-flag': 'gold_altdata_forward_flag',
  // Raw external alt-data feeds (p4_altfeeds.sql) — upstream of the Silver signals.
  'altfeed-travel-card-spend': 'altfeed_travel_card_spend',
  'altfeed-booking-curve': 'altfeed_booking_curve',
  'altfeed-web-fares': 'altfeed_web_fares',
  'altfeed-bills-of-lading': 'altfeed_bills_of_lading',
  'altfeed-job-postings': 'altfeed_job_postings',
  'altfeed-facility-activity': 'altfeed_facility_activity',
  'altfeed-social-safety': 'altfeed_social_safety',
  'altfeed-airworthiness-directives': 'altfeed_airworthiness_directives',
  'altfeed-route-plans': 'altfeed_route_plans',
  'altfeed-lessor-commentary': 'altfeed_lessor_commentary',
  'altfeed-news-sentiment': 'altfeed_news_sentiment',
  'altfeed-congressional-mentions': 'altfeed_congressional_mentions',
  'altfeed-jet-fuel-futures': 'altfeed_jet_fuel_futures',
  'altfeed-defense-tracking': 'altfeed_defense_tracking',
};

const CATALOG = 'state_street_demo_catalog';
const SCHEMA = 'fi_demo';
const SAMPLE_LIMIT = 12;

// Optional per-dataset preview ordering so feeds show their most recent/relevant
// rows (the column is from this map, never user input — safe). Time-series feeds
// also take a larger limit so the native sparkline has enough points.
const ORDER_BY: Record<string, string> = {
  'altfeed-travel-card-spend': 'date_key',
  'altfeed-booking-curve': 'date_key',
  'altfeed-facility-activity': 'date_key',
  'altfeed-jet-fuel-futures': 'date_key',
  'altfeed-bills-of-lading': 'ingest_ts',
  'altfeed-job-postings': 'captured_date',
  'altfeed-route-plans': 'captured_date',
  'altfeed-social-safety': 'posted_at',
  'altfeed-news-sentiment': 'published_at',
  'altfeed-airworthiness-directives': 'issued_date',
  'altfeed-lessor-commentary': 'published_date',
  'altfeed-congressional-mentions': 'hearing_date',
  'altfeed-defense-tracking': 'captured_at',
};
const LIMIT_BY: Record<string, number> = {
  'altfeed-travel-card-spend': 90,
  'altfeed-booking-curve': 90,
  'altfeed-facility-activity': 90,
  'altfeed-jet-fuel-futures': 90,
};
const SAFE_COL = /^[a-z_][a-z0-9_]*$/;

interface StatementColumn {
  name: string;
  type_text?: string;
  type_name?: string;
}
interface StatementResponse {
  statement_id?: string;
  status?: { state?: string; error?: { message?: string } };
  manifest?: { schema?: { columns?: StatementColumn[] } };
  result?: { data_array?: unknown[][] };
}

// Per-table preview cache so a repeated click is instant in the demo.
const cache = new Map<string, { schema: { name: string; type: string }[]; rows: unknown[][]; rowCount: number | null; fetchedAt: string }>();

async function authedFetch(path: string, init: RequestInit): Promise<Response> {
  const ws = getWorkspaceClient({});
  await ws.config.ensureResolved();
  const host = ws.config.host;
  if (!host) throw new Error('Databricks host not configured');
  const headers = new Headers(init.headers);
  headers.set('Content-Type', 'application/json');
  await ws.config.authenticate(headers);
  return fetch(`${host}${path}`, { ...init, headers });
}

/** Run a statement and poll until it reaches a terminal state. */
async function execStatement(statement: string, warehouseId: string): Promise<StatementResponse> {
  const r = await authedFetch('/api/2.0/sql/statements', {
    method: 'POST',
    body: JSON.stringify({
      warehouse_id: warehouseId,
      statement,
      wait_timeout: '30s',
      format: 'JSON_ARRAY',
      disposition: 'INLINE',
    }),
  });
  if (!r.ok) throw new Error(`SQL statement ${r.status}: ${await r.text()}`);
  let body = (await r.json()) as StatementResponse;

  // Poll if the warehouse was cold and the 30s wait wasn't enough.
  for (let i = 0; i < 10 && (body.status?.state === 'PENDING' || body.status?.state === 'RUNNING'); i++) {
    await new Promise((res) => setTimeout(res, 1500));
    const pr = await authedFetch(`/api/2.0/sql/statements/${body.statement_id}`, { method: 'GET' });
    if (!pr.ok) throw new Error(`SQL poll ${pr.status}: ${await pr.text()}`);
    body = (await pr.json()) as StatementResponse;
  }

  if (body.status?.state !== 'SUCCEEDED') {
    throw new Error(body.status?.error?.message ?? `statement state ${body.status?.state}`);
  }
  return body;
}

export function setupDatasetsRoute(appkit: AppKitWithServer) {
  appkit.server.extend((app) => {
    // Live schema + sample rows + exact row count for one whitelisted dataset.
    app.get('/api/datasets/:id/preview', async (req, res) => {
      const id = String(req.params.id);
      const table = TABLE_BY_ID[id];
      if (!table) {
        res.status(404).json({ error: `unknown dataset: ${id}` });
        return;
      }
      const fqtn = `${CATALOG}.${SCHEMA}.${table}`;

      if (cache.has(id)) {
        res.setHeader('X-Cache', 'HIT');
        res.json({ table: fqtn, ...cache.get(id) });
        return;
      }

      const warehouseId = process.env.DATABRICKS_WAREHOUSE_ID;
      if (!warehouseId) {
        res.status(500).json({ error: 'DATABRICKS_WAREHOUSE_ID not set' });
        return;
      }

      try {
        const orderCol = ORDER_BY[id];
        const order = orderCol && SAFE_COL.test(orderCol) ? ` ORDER BY ${orderCol} DESC` : '';
        const limit = LIMIT_BY[id] ?? SAMPLE_LIMIT;
        const sample = await execStatement(`SELECT * FROM ${fqtn}${order} LIMIT ${limit}`, warehouseId);
        const schema = (sample.manifest?.schema?.columns ?? []).map((c) => ({
          name: c.name,
          type: (c.type_text ?? c.type_name ?? '').toUpperCase(),
        }));
        const rows = sample.result?.data_array ?? [];

        // Exact row count — best-effort; the sample is the important part.
        let rowCount: number | null = null;
        try {
          const cnt = await execStatement(`SELECT COUNT(*) AS n FROM ${fqtn}`, warehouseId);
          const v = cnt.result?.data_array?.[0]?.[0];
          rowCount = v == null ? null : Number(v);
        } catch (e) {
          console.warn(`[datasets] count failed for ${fqtn}:`, (e as Error).message);
        }

        const payload = { schema, rows, rowCount, fetchedAt: new Date().toISOString() };
        cache.set(id, payload);
        res.setHeader('X-Cache', 'MISS');
        res.json({ table: fqtn, ...payload });
      } catch (err) {
        console.error(`[datasets] preview failed for ${fqtn}:`, err);
        res.status(502).json({ error: (err as Error).message, table: fqtn });
      }
    });
  });
}
