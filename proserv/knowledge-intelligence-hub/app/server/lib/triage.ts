/**
 * Real-time sanitization triage.
 *
 * When a document arrives (Intake sync or upload):
 *   1. AI step (SQL warehouse): ai_classify suggests the sensitivity tier and
 *      document type; ai_extract finds client names, people, financial figures
 *      and project codenames (their counts become model features).
 *   2. Model step (Model Serving): the XGBoost triage classifier (@prod) returns
 *      the route + its confidence (probability).
 *   3. Auto-clear eligibility: route clear-pass with confidence ≥ threshold.
 *      A reviewer still approves; the decision becomes a training label.
 *
 * Every reviewer decision is recorded as a label (Lakebase + the Delta table
 * the weekly retrain job reads) so the model keeps learning from approvals,
 * corrections and reversed auto-clears.
 *
 * If the endpoint is unavailable the existing rule-based route stays in place
 * (scored_by = 'rule') — nothing auto-clears without a model score.
 */
import { sql } from 'drizzle-orm';
import type { AppDb } from '../db/index.js';
import { execSql } from '../db/sync.js';
import { appSpHeaders } from './auth.js';

export const TRIAGE_ENDPOINT = process.env.TRIAGE_ENDPOINT_NAME || 'kih-triage-classifier';
export const AUTO_CLEAR_THRESHOLD = Number(process.env.AUTO_CLEAR_THRESHOLD || 0.95);
const MAX_TEXT = 6000;

export type Route = 'clear-pass' | 'human-review' | 'dual-review';
const TIERS = ['Public', 'Internal', 'Confidential', 'Restricted'] as const;
const TIER_LABELS = {
  Public: 'Cleared for external use; no client, personal or financial data',
  Internal: 'Firm-internal; no client identity or personal data',
  Confidential: 'Names a client, or contains client financials or engagement specifics',
  Restricted: 'Contains personal health data, sensitive personal data, deal or legally privileged material',
};
const DOC_TYPES = {
  Deliverables: 'Client-ready decks, reports and models',
  Marketing: 'Credentials, case studies, thought leadership, proposals',
  'Strategy & Operations': 'Frameworks, methodologies and operating models',
  Enablement: 'Training, playbooks and onboarding material',
  Internal: 'Internal notes, intake records, templates and working files',
};
const ENTITY_SCHEMA = {
  client_names: { type: 'array', items: { type: 'string' } },
  people: { type: 'array', items: { type: 'string' } },
  financial_figures: { type: 'array', items: { type: 'string' } },
  project_codenames: { type: 'array', items: { type: 'string' } },
};

const lit = (s: string) => `'${s.replace(/\\/g, '\\\\').replace(/'/g, "\\'")}'`;

type AiRow = {
  id: string;
  ai_tier: string | null;
  doc_type: string | null;
  n_client: string | number | null;
  n_people: string | number | null;
  n_fin: string | number | null;
  n_code: string | number | null;
};

/** Step 1 — AI Functions over each document's text (one SQL statement). */
async function aiInputs(db: AppDb, ids: string[], catalogSchema: string | null): Promise<AiRow[]> {
  const warehouseId = process.env.DATABRICKS_WAREHOUSE_ID;
  if (!warehouseId || ids.length === 0) return [];
  const res = await db.execute(sql`
    SELECT id, concat_ws(E'\n', title, coalesce(doc_text, body_md)) AS t
    FROM app.assets WHERE id = ANY(${sql`ARRAY[${sql.join(ids.map((i) => sql`${i}`), sql`, `)}]::text[]`})
  `);
  const rows = res.rows as Array<{ id: string; t: string | null }>;
  if (!rows.length) return [];
  const values = rows.map((r) => `(${lit(r.id)}, ${lit((r.t ?? '').slice(0, MAX_TEXT))})`).join(',\n');
  // Intake-synced Meridian PDFs carry no text in Lakebase — read it from the
  // governed document table (parsed with ai_parse_document) instead.
  const docJoin = catalogSchema
    ? `LEFT JOIN ${catalogSchema}.meridian_documents m ON m.doc_id = v.id`
    : '';
  const text = catalogSchema
    ? `CASE WHEN length(v.t) > 200 THEN v.t ELSE concat_ws('\\n', v.t, substr(m.body_text, 1, ${MAX_TEXT})) END`
    : 'v.t';
  const opts = "map('version', '2.0')";
  const stmt = `
WITH d AS (SELECT v.id, ${text} AS t FROM VALUES ${values} AS v(id, t) ${docJoin}),
e AS (
  SELECT id,
    ai_classify(t, ${lit(JSON.stringify(TIER_LABELS))}, ${opts}):response[0]::string AS ai_tier,
    ai_classify(t, ${lit(JSON.stringify(DOC_TYPES))}, ${opts}):response[0]::string AS doc_type,
    ai_extract(t, ${lit(JSON.stringify(ENTITY_SCHEMA))}, ${opts}):response AS ents
  FROM d)
SELECT id, ai_tier, doc_type,
  coalesce(array_size(cast(ents:client_names AS ARRAY<STRING>)), 0) AS n_client,
  coalesce(array_size(cast(ents:people AS ARRAY<STRING>)), 0) AS n_people,
  coalesce(array_size(cast(ents:financial_figures AS ARRAY<STRING>)), 0) AS n_fin,
  coalesce(array_size(cast(ents:project_codenames AS ARRAY<STRING>)), 0) AS n_code
FROM e`;
  return execSql<AiRow>(warehouseId, stmt);
}

type Features = {
  confidentiality_tier: number;
  ai_tier: number;
  entity_count: number;
  count_client_name: number;
  count_person_pii: number;
  count_financials: number;
  count_project_codename: number;
};

/** Step 2 — the served triage model: route + confidence per row. */
async function scoreModel(rows: Features[]): Promise<Array<{ route: Route; confidence: number }> | null> {
  const host = (process.env.DATABRICKS_HOST ?? '').replace(/\/$/, '').replace(/^(?!https?:\/\/)/, 'https://');
  if (!host || rows.length === 0) return null;
  const headers = await appSpHeaders();
  headers.set('Content-Type', 'application/json');
  const resp = await fetch(`${host}/serving-endpoints/${TRIAGE_ENDPOINT}/invocations`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ dataframe_records: rows }),
  });
  if (!resp.ok) {
    console.warn(`[triage] endpoint ${TRIAGE_ENDPOINT} → ${resp.status}: ${(await resp.text()).slice(0, 300)}`);
    return null;
  }
  const body = (await resp.json()) as { predictions?: Array<{ route: Route; confidence: number }> };
  return body.predictions ?? null;
}

const n = (v: unknown) => (v == null || v === '' ? 0 : Number(v) || 0);

/**
 * Triage the given assets now: AI step → model → write the route, confidence
 * and auto-clear eligibility. Safe to call fire-and-forget.
 */
export async function triageAssets(db: AppDb, ids: string[], catalogSchema: string | null): Promise<void> {
  if (!ids.length) return;
  try {
    const ai = await aiInputs(db, ids, catalogSchema);
    const cur = await db.execute(sql`
      SELECT id, confidentiality_tier FROM app.assets
      WHERE id = ANY(${sql`ARRAY[${sql.join(ids.map((i) => sql`${i}`), sql`, `)}]::text[]`})
    `);
    const tierOf = new Map((cur.rows as Array<{ id: string; confidentiality_tier: number | null }>).map((r) => [r.id, r.confidentiality_tier]));
    const feats = ai.map((r) => {
      const aiTier = Math.max(0, TIERS.indexOf((r.ai_tier ?? '') as (typeof TIERS)[number]));
      const f: Features = {
        confidentiality_tier: tierOf.get(r.id) ?? aiTier,
        ai_tier: aiTier,
        count_client_name: n(r.n_client),
        count_person_pii: n(r.n_people),
        count_financials: n(r.n_fin),
        count_project_codename: n(r.n_code),
        entity_count: n(r.n_client) + n(r.n_people) + n(r.n_fin) + n(r.n_code),
      };
      return { id: r.id, docType: r.doc_type, f };
    });
    const preds = await scoreModel(feats.map((x) => x.f));
    for (let i = 0; i < feats.length; i++) {
      const { id, docType, f } = feats[i];
      const p = preds?.[i];
      const autoClear = !!p && p.route === 'clear-pass' && p.confidence >= AUTO_CLEAR_THRESHOLD;
      await db.execute(sql`
        INSERT INTO app.sanitization_triage
          (asset_id, predicted_route, route_confidence, tier, entity_count, predicted_at,
           ai_tier, doc_type, count_client_name, count_person_pii, count_financials, count_project_codename,
           scored_by, auto_clear, model_route)
        VALUES (${id}, ${p?.route ?? 'human-review'}, ${p?.confidence ?? null}, ${f.confidentiality_tier}, ${f.entity_count}, now(),
                ${f.ai_tier}, ${docType}, ${f.count_client_name}, ${f.count_person_pii}, ${f.count_financials}, ${f.count_project_codename},
                ${p ? 'model' : 'rule'}, ${autoClear}, ${p?.route ?? null})
        ON CONFLICT (asset_id) DO UPDATE SET
          predicted_route = CASE WHEN ${!!p} THEN EXCLUDED.predicted_route ELSE app.sanitization_triage.predicted_route END,
          route_confidence = CASE WHEN ${!!p} THEN EXCLUDED.route_confidence ELSE app.sanitization_triage.route_confidence END,
          entity_count = EXCLUDED.entity_count, predicted_at = now(),
          ai_tier = EXCLUDED.ai_tier, doc_type = EXCLUDED.doc_type,
          count_client_name = EXCLUDED.count_client_name, count_person_pii = EXCLUDED.count_person_pii,
          count_financials = EXCLUDED.count_financials, count_project_codename = EXCLUDED.count_project_codename,
          scored_by = EXCLUDED.scored_by, auto_clear = EXCLUDED.auto_clear,
          model_route = EXCLUDED.model_route
      `);
    }
    console.log(`[triage] ${feats.length} assets scored (${preds ? 'model' : 'rule fallback'})`);
  } catch (e) {
    console.error('[triage] failed:', (e as Error).message);
  }
}

/**
 * Record a reviewer decision as a training label (Lakebase + Delta). Outcomes:
 *   route_confirmed / route_changed — the reviewer kept or changed the route
 *   approved / auto_clear_approved   — the document was published
 *   auto_clear_reversed              — an auto-clear-eligible doc was sent to review
 */
export async function recordTriageLabel(
  db: AppDb,
  args: { assetId: string; finalRoute: Route; kind: 'route' | 'publish'; decidedBy: string | null },
  catalogSchema: string | null,
): Promise<void> {
  try {
    const r = await db.execute(sql`
      SELECT asset_id, predicted_route, model_route, route_confidence, tier, ai_tier, entity_count,
             count_client_name, count_person_pii, count_financials, count_project_codename, auto_clear, scored_by
      FROM app.sanitization_triage WHERE asset_id = ${args.assetId}
    `);
    const t = r.rows[0] as Record<string, unknown> | undefined;
    if (!t || t.scored_by !== 'model') return; // only model-scored docs are comparable training rows
    // The model's own prediction (predicted_route may since have been changed by a reviewer).
    const predicted = (t.model_route ?? t.predicted_route) as Route;
    const finalRoute = args.kind === 'publish' ? (t.predicted_route as Route) : args.finalRoute;
    const outcome =
      args.kind === 'publish'
        ? t.auto_clear ? 'auto_clear_approved' : 'approved'
        : t.auto_clear && finalRoute !== 'clear-pass'
          ? 'auto_clear_reversed'
          : finalRoute === predicted ? 'route_confirmed' : 'route_changed';
    const row = {
      tier: n(t.tier), ai: n(t.ai_tier), ec: n(t.entity_count), c: n(t.count_client_name), p: n(t.count_person_pii),
      f: n(t.count_financials), k: n(t.count_project_codename), conf: t.route_confidence == null ? null : Number(t.route_confidence),
    };
    await db.execute(sql`
      INSERT INTO app.triage_labels (asset_id, confidentiality_tier, ai_tier, entity_count, count_client_name,
        count_person_pii, count_financials, count_project_codename, predicted_route, route_confidence,
        final_route, outcome, decided_by)
      VALUES (${args.assetId}, ${row.tier}, ${row.ai}, ${row.ec}, ${row.c}, ${row.p}, ${row.f}, ${row.k},
        ${predicted}, ${row.conf}, ${finalRoute}, ${outcome}, ${args.decidedBy})
    `);
    const warehouseId = process.env.DATABRICKS_WAREHOUSE_ID;
    if (warehouseId && catalogSchema) {
      await execSql(warehouseId, `INSERT INTO ${catalogSchema}.triage_labels VALUES (
        ${lit(args.assetId)}, ${row.tier}, ${row.ai}, ${row.ec}, ${row.c}, ${row.p}, ${row.f}, ${row.k},
        ${lit(predicted)}, ${row.conf ?? 'NULL'}, ${lit(finalRoute)}, ${lit(outcome)},
        ${args.decidedBy ? lit(args.decidedBy) : 'NULL'}, NULL, current_timestamp())`);
    }
  } catch (e) {
    console.error('[triage] label failed:', (e as Error).message);
  }
}

/** Labels collected so far (for the Measure / Activity view). */
export async function triageLabelSummary(db: AppDb) {
  const r = await db.execute(sql`
    SELECT outcome, COUNT(*)::int AS n FROM app.triage_labels GROUP BY outcome ORDER BY n DESC
  `);
  return r.rows as Array<{ outcome: string; n: number }>;
}
