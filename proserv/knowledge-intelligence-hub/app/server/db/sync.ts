import { sql } from 'drizzle-orm';
import { getExecutionContext } from '@databricks/appkit';
import type { AppDb } from './index.js';
import {
  assets,
  sanitizationTriage,
  people,
  accessRequests,
  assetLifecycle,
} from './schema.js';

/**
 * One-shot Delta → Lakebase sync — Meridian Advisory Firm Knowledge Copilot.
 *
 * Delta is the source of truth; Lakebase is the OLTP mirror the app writes to.
 * Pulls the firm-knowledge subset via the Databricks SQL Statements API:
 *   - assets        ← gold_sanitization_queue (in-sanitization) ∪
 *                      gold_discoverable_assets (cleared)
 *   - sanitizationTriage ← gold_sanitization_triage_predictions
 *                      (falls back to the queue's own triage_route if the ML
 *                       predictions table doesn't exist yet)
 *   - people        ← bronze_people
 *   - accessRequests← bronze_access_requests (incl. the pending Northstar req)
 *   - assetLifecycle← gold_asset_lifecycle
 *
 * Idempotent in the "only-if-destination-empty" sense — skips if `app.assets`
 * has rows. Reset endpoint truncates then re-syncs.
 */

type DataConfig = {
  catalog: string;
  schema: string;
  tables: {
    /** gold_sanitization_queue — in-sanitization assets w/ triage + boxes. */
    sanitizationQueue: string;
    /** gold_discoverable_assets — Cleared sanitized derivatives. */
    discoverableAssets: string;
    /** bronze_people — personas + author/owner identities + entitlements. */
    people: string;
    /** bronze_access_requests — Tier-3 access requests incl. pending Northstar. */
    accessRequests: string;
    /** gold_asset_lifecycle — freshness / stale / dedup for the Enrich page. */
    assetLifecycle: string;
    /** gold_sanitization_triage_predictions — ML route per asset. Optional:
     *  if the table doesn't exist yet (ML built in parallel), we fall back to
     *  the triage_route on the sanitization queue. */
    sanitizationTriage?: string;
  };
};

type QueueRow = {
  asset_id: string;
  title: string;
  content_type: string | null;
  format: string | null;
  confidentiality_tier: number | null;
  source_system: string | null;
  native_file_type: string | null;
  practice: string | null;
  engagement_name: string | null;
  owner_partner_id: string | null;
  author_name: string | null;
  lifecycle_state: string | null;
  preview_uri: string | null;
  triage_route: string | null;
  confidence_score: number | null;
  entity_count: number | null;
  count_client_name: number | null;
  count_person_pii: number | null;
  count_financials: number | null;
  count_project_codename: number | null;
  detected_entities: string | null; // JSON string
  before_preview_uri: string | null;
  after_preview_uri: string | null;
  redaction_box_coords: string | null; // JSON string
};

type DiscoverableRow = {
  asset_id: string;
  title: string;
  content_type: string | null;
  format: string | null;
  practice: string | null;
  industry: string | null;
  geography: string | null;
  confidentiality_tier: number | null;
  source_system: string | null;
  native_file_type: string | null;
  preview_uri: string | null;
  author_name: string | null;
  owner_partner_id: string | null;
  engagement_name: string | null;
  created_date: string | null;
  reuse_count: number | null;
  freshness_score: number | null;
  asset_category: string | null;
  topic_area: string | null;
  topic_sub: string | null;
};

function parseJsonArray(s: string | null): unknown[] {
  if (!s) return [];
  try {
    const v = JSON.parse(s);
    return Array.isArray(v) ? v : [];
  } catch {
    return [];
  }
}

// detected_entities arrives with stringly-typed page/confidence — normalize.
function normEntities(s: string | null) {
  return (parseJsonArray(s) as Array<Record<string, unknown>>).map((e) => ({
    entity_type: String(e.entity_type ?? 'person_pii'),
    text: String(e.text ?? ''),
    page: Number(e.page ?? 1),
    confidence: Number(e.confidence ?? 0),
  }));
}

function normBoxes(s: string | null) {
  return (parseJsonArray(s) as Array<Record<string, unknown>>).map((b) => ({
    page: Number(b.page ?? 1),
    x: Number(b.x ?? 0),
    y: Number(b.y ?? 0),
    w: Number(b.w ?? 0),
    h: Number(b.h ?? 0),
    entity_type: String(b.entity_type ?? 'person_pii'),
  }));
}

function toLifecycle(
  s: string | null,
): 'in_sanitization' | 'cleared' | 'stale' | 'retired' {
  const v = (s ?? '').toLowerCase();
  if (v.includes('sanit')) return 'in_sanitization';
  if (v.includes('stale')) return 'stale';
  if (v.includes('retire')) return 'retired';
  return 'cleared';
}

export async function syncFromDelta(
  db: AppDb,
  cfg: DataConfig,
  opts: { forceIfAnyEmpty?: boolean } = {},
): Promise<void> {
  // Skip only when the mirror is FULLY populated. We check both the primary
  // entity (assets) and asset_lifecycle — a boot that populated assets but got
  // interrupted before asset_lifecycle (e.g. a reset request killed by the
  // proxy mid-sync) leaves a partial mirror; re-running here heals it. Inserts
  // are onConflictDoNothing, so re-syncing an already-full table is a no-op.
  const assetsN = await db.execute(sql`SELECT COUNT(*)::int AS n FROM app.assets`);
  const lifecycleN = await db.execute(sql`SELECT COUNT(*)::int AS n FROM app.asset_lifecycle`);
  const na = (assetsN.rows[0] as { n: number } | undefined)?.n ?? 0;
  const nl = (lifecycleN.rows[0] as { n: number } | undefined)?.n ?? 0;
  if (na > 0 && nl > 0 && !opts.forceIfAnyEmpty) return;

  const warehouseId = process.env.DATABRICKS_WAREHOUSE_ID;
  if (!warehouseId) {
    console.warn('[sync] DATABRICKS_WAREHOUSE_ID not set — skipping Delta sync');
    return;
  }

  console.log('[sync] Starting Delta → Lakebase sync (firm knowledge)…');
  const t0 = Date.now();
  const fq = (name: keyof DataConfig['tables']) =>
    `${cfg.catalog}.${cfg.schema}.${cfg.tables[name]}`;

  // Detect whether the optional ML predictions table exists yet.
  let triageTableExists = false;
  if (cfg.tables.sanitizationTriage) {
    try {
      await execSql(
        warehouseId,
        `SELECT 1 FROM ${cfg.catalog}.${cfg.schema}.${cfg.tables.sanitizationTriage} LIMIT 1`,
      );
      triageTableExists = true;
    } catch {
      console.warn(
        `[sync] ${cfg.tables.sanitizationTriage} not found — falling back to triage_route on the sanitization queue.`,
      );
    }
  }

  const [queueRows, discoverableRows, peopleRows, accessRows, lifecycleRows] =
    await Promise.all([
      execSql<QueueRow>(
        warehouseId,
        `SELECT asset_id, title, content_type, format, confidentiality_tier,
                source_system, native_file_type, practice, engagement_name,
                owner_partner_id, author_name, lifecycle_state, preview_uri,
                triage_route, confidence_score, entity_count,
                count_client_name, count_person_pii, count_financials,
                count_project_codename,
                to_json(detected_entities) AS detected_entities,
                before_preview_uri, after_preview_uri, redaction_box_coords
         FROM ${fq('sanitizationQueue')}`,
      ),
      execSql<DiscoverableRow>(
        warehouseId,
        `SELECT asset_id, title, content_type, format, practice, industry,
                geography, confidentiality_tier, source_system, native_file_type,
                preview_uri, author_name, owner_partner_id, engagement_name,
                created_date, reuse_count, freshness_score,
                asset_category, topic_area, topic_sub
         FROM ${fq('discoverableAssets')}`,
      ),
      execSql<{
        person_id: string;
        name: string;
        role: string | null;
        practice: string | null;
        geography: string | null;
        entitlement_practices: string | null;
        entitlement_max_tier: number | null;
      }>(
        warehouseId,
        `SELECT person_id, name, role, practice, geography,
                entitlement_practices, entitlement_max_tier
         FROM ${fq('people')}`,
      ),
      execSql<{
        request_id: string;
        asset_id: string | null;
        requester_id: string | null;
        owner_partner_id: string | null;
        status: string | null;
        requested_date: string | null;
        decided_date: string | null;
      }>(
        warehouseId,
        `SELECT request_id, asset_id, requester_id, owner_partner_id, status,
                requested_date, decided_date
         FROM ${fq('accessRequests')}`,
      ),
      execSql<{
        asset_id: string;
        title: string | null;
        practice: string | null;
        content_type: string | null;
        lifecycle_state: string | null;
        freshness_score: number | null;
        is_stale: boolean | null;
        retirement_flag: boolean | null;
        dedup_cluster_id: string | null;
        is_canonical: boolean | null;
        reuse_count: number | null;
        last_reviewed_date: string | null;
        owner_partner_id: string | null;
        owner_partner_name: string | null;
        confidentiality_tier: number | null;
      }>(
        warehouseId,
        `SELECT asset_id, title, practice, content_type, lifecycle_state,
                freshness_score, is_stale, retirement_flag, dedup_cluster_id,
                is_canonical, reuse_count, last_reviewed_date, owner_partner_id,
                owner_partner_name, confidentiality_tier
         FROM ${fq('assetLifecycle')}`,
      ),
    ]);

  console.log(
    `[sync]   queries done (${((Date.now() - t0) / 1000).toFixed(1)}s) — inserting…`,
  );

  // Build assets from BOTH sources. The queue carries the in-sanitization
  // hero rows (with before/after + boxes); the discoverable layer carries the
  // cleared corpus (with industry/geography/reuse/freshness). Queue rows win
  // on conflict because they hold the redaction detail the console needs.
  const byId = new Map<string, Record<string, unknown>>();

  for (const r of discoverableRows) {
    byId.set(r.asset_id, {
      id: r.asset_id,
      title: r.title,
      contentType: r.content_type,
      format: r.format,
      practice: r.practice,
      industry: r.industry,
      geography: r.geography,
      confidentialityTier: r.confidentiality_tier === null ? null : Number(r.confidentiality_tier),
      sourceSystem: r.source_system,
      nativeFileType: r.native_file_type,
      previewUri: r.preview_uri,
      beforePreviewUri: null,
      afterPreviewUri: null,
      ownerPartnerId: r.owner_partner_id,
      engagementName: r.engagement_name,
      authorName: r.author_name,
      createdDate: asDate(r.created_date),
      reuseCount: r.reuse_count === null ? null : Number(r.reuse_count),
      freshnessScore: r.freshness_score === null ? null : Number(r.freshness_score),
      assetCategory: r.asset_category,
      topicArea: r.topic_area,
      topicSub: r.topic_sub,
      lifecycleState: 'cleared' as const,
      sanitized: true,
      detectedEntities: [],
      redactionBoxCoords: [],
      countClientName: null,
      countPersonPii: null,
      countFinancials: null,
      countProjectCodename: null,
    });
  }

  for (const r of queueRows) {
    const existing = byId.get(r.asset_id) ?? {};
    const lifecycle = toLifecycle(r.lifecycle_state);
    byId.set(r.asset_id, {
      ...existing,
      id: r.asset_id,
      title: r.title,
      contentType: r.content_type ?? existing.contentType ?? null,
      format: r.format ?? existing.format ?? null,
      practice: r.practice ?? existing.practice ?? null,
      industry: existing.industry ?? null,
      geography: existing.geography ?? null,
      confidentialityTier:
        r.confidentiality_tier === null
          ? (existing.confidentialityTier ?? null)
          : Number(r.confidentiality_tier),
      sourceSystem: r.source_system ?? existing.sourceSystem ?? null,
      nativeFileType: r.native_file_type ?? existing.nativeFileType ?? null,
      previewUri: r.preview_uri ?? existing.previewUri ?? null,
      beforePreviewUri: r.before_preview_uri,
      afterPreviewUri: r.after_preview_uri,
      ownerPartnerId: r.owner_partner_id ?? existing.ownerPartnerId ?? null,
      engagementName: r.engagement_name ?? existing.engagementName ?? null,
      authorName: r.author_name ?? existing.authorName ?? null,
      createdDate: existing.createdDate ?? null,
      reuseCount: existing.reuseCount ?? null,
      freshnessScore: existing.freshnessScore ?? null,
      assetCategory: existing.assetCategory ?? null,
      topicArea: existing.topicArea ?? null,
      topicSub: existing.topicSub ?? null,
      lifecycleState: lifecycle,
      sanitized: lifecycle === 'cleared',
      detectedEntities: normEntities(r.detected_entities),
      redactionBoxCoords: normBoxes(r.redaction_box_coords),
      countClientName: r.count_client_name === null ? null : Number(r.count_client_name),
      countPersonPii: r.count_person_pii === null ? null : Number(r.count_person_pii),
      countFinancials: r.count_financials === null ? null : Number(r.count_financials),
      countProjectCodename:
        r.count_project_codename === null ? null : Number(r.count_project_codename),
    });
  }

  const assetValues = [...byId.values()];
  if (assetValues.length) {
    await chunkInsert(assetValues, 1_000, (chunk) =>
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      db.insert(assets).values(chunk as any).onConflictDoNothing(),
    );
  }
  console.log(`[sync]   assets: ${assetValues.length} (${((Date.now() - t0) / 1000).toFixed(1)}s)`);

  // sanitization_triage — from the ML predictions table if present, else
  // synthesize from the queue's triage_route so the console route badges work.
  let triageValues: Array<Record<string, unknown>>;
  if (triageTableExists && cfg.tables.sanitizationTriage) {
    const predRows = await execSql<{
      asset_id: string;
      predicted_route: string;
      route_confidence: number | null;
      tier: number | null;
      entity_count: number | null;
      predicted_at: string | null;
    }>(
      warehouseId,
      `SELECT asset_id, predicted_route, route_confidence, tier, entity_count,
              predicted_at
       FROM ${cfg.catalog}.${cfg.schema}.${cfg.tables.sanitizationTriage}`,
    );
    triageValues = predRows.map((r) => ({
      assetId: r.asset_id,
      predictedRoute: normRoute(r.predicted_route),
      routeConfidence: r.route_confidence === null ? null : Number(r.route_confidence),
      tier: r.tier === null ? null : Number(r.tier),
      entityCount: r.entity_count === null ? null : Number(r.entity_count),
      predictedAt: r.predicted_at ? new Date(r.predicted_at) : null,
    }));
  } else {
    triageValues = queueRows.map((r) => ({
      assetId: r.asset_id,
      predictedRoute: normRoute(r.triage_route),
      routeConfidence: r.confidence_score === null ? null : Number(r.confidence_score),
      tier: r.confidentiality_tier === null ? null : Number(r.confidentiality_tier),
      entityCount: r.entity_count === null ? null : Number(r.entity_count),
      predictedAt: null,
    }));
  }
  if (triageValues.length) {
    await chunkInsert(triageValues, 2_000, (chunk) =>
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      db.insert(sanitizationTriage).values(chunk as any).onConflictDoNothing(),
    );
  }
  console.log(`[sync]   triage: ${triageValues.length} (${((Date.now() - t0) / 1000).toFixed(1)}s)`);

  if (peopleRows.length) {
    await chunkInsert(peopleRows, 2_000, (chunk) =>
      db.insert(people).values(
        chunk.map((r) => ({
          id: r.person_id,
          name: r.name,
          role: r.role,
          practice: r.practice,
          geography: r.geography,
          entitlementPractices: parseJsonArray(r.entitlement_practices).map(String),
          entitlementMaxTier:
            r.entitlement_max_tier === null ? null : Number(r.entitlement_max_tier),
        })),
      ).onConflictDoNothing(),
    );
  }
  console.log(`[sync]   people: ${peopleRows.length} (${((Date.now() - t0) / 1000).toFixed(1)}s)`);

  if (accessRows.length) {
    await chunkInsert(accessRows, 2_000, (chunk) =>
      db.insert(accessRequests).values(
        chunk.map((r) => ({
          id: r.request_id,
          assetId: r.asset_id,
          requesterId: r.requester_id,
          ownerPartnerId: r.owner_partner_id,
          status: normStatus(r.status),
          requestedDate: asDate(r.requested_date),
          decidedDate: asDate(r.decided_date),
        })),
      ).onConflictDoNothing(),
    );
  }
  console.log(`[sync]   access_requests: ${accessRows.length} (${((Date.now() - t0) / 1000).toFixed(1)}s)`);

  if (lifecycleRows.length) {
    await chunkInsert(lifecycleRows, 2_000, (chunk) =>
      db.insert(assetLifecycle).values(
        chunk.map((r) => ({
          assetId: r.asset_id,
          title: r.title,
          practice: r.practice,
          contentType: r.content_type,
          lifecycleState: r.lifecycle_state,
          freshnessScore: r.freshness_score === null ? null : Number(r.freshness_score),
          isStale: r.is_stale,
          retirementFlag: r.retirement_flag,
          dedupClusterId: r.dedup_cluster_id || null,
          isCanonical: r.is_canonical,
          reuseCount: r.reuse_count === null ? null : Number(r.reuse_count),
          lastReviewedDate: asDate(r.last_reviewed_date),
          ownerPartnerId: r.owner_partner_id,
          ownerPartnerName: r.owner_partner_name,
          confidentialityTier:
            r.confidentiality_tier === null ? null : Number(r.confidentiality_tier),
        })),
      ).onConflictDoNothing(),
    );
  }
  console.log(`[sync]   asset_lifecycle: ${lifecycleRows.length} (${((Date.now() - t0) / 1000).toFixed(1)}s)`);

  console.log(`[sync] Done in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
}

function normRoute(s: string | null): 'clear-pass' | 'human-review' | 'dual-review' {
  const v = (s ?? '').toLowerCase();
  if (v.includes('dual')) return 'dual-review';
  if (v.includes('clear')) return 'clear-pass';
  return 'human-review';
}

function normStatus(s: string | null): 'pending' | 'approved' | 'denied' {
  const v = (s ?? '').toLowerCase();
  if (v.includes('approv')) return 'approved';
  if (v.includes('den')) return 'denied';
  return 'pending';
}

/**
 * Coerce a synced value to a Postgres `date` string, or null. Guards against
 * source rows that carry non-date sentinels — e.g. the literal string "None"
 * that a pandas→parquet null becomes for not-yet-decided access requests, or an
 * empty string — which would otherwise fail the insert with pg 22007
 * (invalid_datetime_format) and abort the whole boot sync.
 */
function asDate(v: unknown): string | null {
  if (v == null) return null;
  const s = String(v).trim();
  if (!s) return null;
  const m = /^(\d{4}-\d{2}-\d{2})/.exec(s);
  return m ? m[1] : null;
}

export async function wipeMirroredTables(db: AppDb): Promise<void> {
  await db.transaction(async (tx) => {
    await tx.execute(sql`TRUNCATE TABLE app.feedback RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.messages RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.conversations RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.assets RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.sanitization_triage RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.people RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.access_requests RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.asset_lifecycle RESTART IDENTITY CASCADE`);
    // Expertise is app-seeded (not Delta-mirrored). Clear it here so a reset
    // re-derives the expert graph from the freshly-synced people (see the
    // reseed call in routes/admin.ts).
    await tx.execute(sql`TRUNCATE TABLE app.expertise RESTART IDENTITY CASCADE`);
  });
}

export async function execSql<T>(
  warehouseId: string,
  statement: string,
): Promise<T[]> {
  const { client } = getExecutionContext();
  type StmtResp = {
    statement_id: string;
    status: { state: string; error?: { message: string } };
    manifest?: {
      schema: { columns: Array<{ name: string }> };
      chunks?: Array<{ chunk_index: number; row_count: number }>;
    };
    result?: {
      chunk_index: number;
      row_count: number;
      data_array?: Array<Array<unknown>>;
      next_chunk_index?: number;
    };
  };

  const initial = (await client.apiClient.request({
    method: 'POST',
    path: '/api/2.0/sql/statements',
    payload: {
      statement,
      warehouse_id: warehouseId,
      wait_timeout: '50s',
      on_wait_timeout: 'CONTINUE',
      disposition: 'INLINE',
      format: 'JSON_ARRAY',
    },
    headers: new Headers(),
    raw: false,
    query: {},
  })) as StmtResp;

  const POLL_DEADLINE_MS = 10 * 60 * 1000;
  const startedAt = Date.now();

  let cur = initial;
  while (
    cur.status.state !== 'SUCCEEDED' &&
    cur.status.state !== 'FAILED' &&
    cur.status.state !== 'CANCELED'
  ) {
    if (Date.now() - startedAt > POLL_DEADLINE_MS) {
      throw new Error(
        `[sync] SQL still ${cur.status.state} after 10 minutes — aborting (statement_id=${cur.statement_id})`,
      );
    }
    await new Promise((r) => setTimeout(r, 1000));
    cur = (await client.apiClient.request({
      method: 'GET',
      path: `/api/2.0/sql/statements/${cur.statement_id}`,
      headers: new Headers(),
      raw: false,
      query: {},
    })) as StmtResp;
  }
  if (cur.status.state !== 'SUCCEEDED') {
    throw new Error(
      `[sync] SQL failed: ${cur.status.error?.message ?? cur.status.state}`,
    );
  }

  const cols = cur.manifest?.schema.columns.map((c) => c.name) ?? [];
  const rows: T[] = [];
  let chunk = cur.result;
  while (chunk) {
    for (const row of chunk.data_array ?? []) {
      const obj: Record<string, unknown> = {};
      for (let i = 0; i < cols.length; i++) obj[cols[i]] = row[i];
      rows.push(obj as T);
    }
    if (chunk.next_chunk_index === undefined || chunk.next_chunk_index === null) break;
    chunk = (await client.apiClient.request({
      method: 'GET',
      path: `/api/2.0/sql/statements/${cur.statement_id}/result/chunks/${chunk.next_chunk_index}`,
      headers: new Headers(),
      raw: false,
      query: {},
    })) as StmtResp['result'];
  }
  return rows;
}

async function chunkInsert<T>(
  rows: T[],
  size: number,
  fn: (chunk: T[]) => Promise<unknown>,
): Promise<void> {
  for (let i = 0; i < rows.length; i += size) {
    await fn(rows.slice(i, i + size));
  }
}
