import type { Application } from 'express';
import express from 'express';
import { sql } from 'drizzle-orm';
import type { AppDb } from '../db/index.js';
import { queueSummary } from '../db/queries/returns.js';
import { spHeaders } from '../lib/auth.js';
import { triageAssets } from '../lib/triage.js';
import { classifyAssets } from '../lib/classifyAssets.js';

/**
 * Intake — "Connected sources" data path.
 *
 * The firm's corpus lives in the `meridian` UC Volume: `_manifest/manifest.csv`
 * is the catalogue of every document (one row per doc) with its `source_system`
 * and `status`. We read that manifest (SP creds + the Files API, same pattern as
 * the preview-image proxy) and project it onto the six connected sources:
 *
 *   - SYNCED    = manifest rows whose status is NOT 'pending_triage'
 *                 (active / stale — the published corpus), PLUS inbox docs the
 *                 admin has synced this session (now rows in app.assets).
 *   - NOT SYNCED= 'pending_triage' inbox docs that have landed in the source but
 *                 are not yet in app.assets. These are what the admin selects and
 *                 syncs; syncing creates an in-sanitization asset so the doc flows
 *                 into the Sanitize queue (Awaiting Sanitization).
 *
 * Nothing is written back to the volume (per the demo spec — "live read, no live
 * drop"); the only writes are the app.assets rows a sync creates.
 */

// Display metadata per source. Keys MUST match the manifest `source_system`
// values exactly. Colours / types / schedules carried over from the previous
// static connector cards; `sync` is an illustrative freshness string.
const SOURCE_META: Record<
  string,
  { type: string; color: string; defaultTier: string; schedule: string; scope: string; sync: string; order: number }
> = {
  'Meridian KNOW': { type: 'proprietary KM portal', color: '#1A2B4C', defaultTier: 'Blue', schedule: 'Hourly', scope: 'Practice documents (PPT + XLS)', sync: '3m ago', order: 0 },
  'SharePoint Online': { type: 'firm-internal DMS', color: '#0891b2', defaultTier: 'Yellow', schedule: 'Hourly', scope: '/Engagements, /IP', sync: '8m ago', order: 1 },
  Box: { type: 'team & client file exchange', color: '#2563eb', defaultTier: 'Yellow', schedule: 'Daily', scope: 'Working models', sync: '20m ago', order: 2 },
  'Google Workspace': { type: 'docs / slides / sheets', color: '#16a34a', defaultTier: 'Green', schedule: 'Daily', scope: 'Shared drives (3)', sync: '34m ago', order: 3 },
  'iManage Work': { type: 'matter DMS · ethical walls', color: '#7c3aed', defaultTier: 'Purple', schedule: 'Hourly', scope: 'Matters', sync: '1h ago', order: 4 },
  NetDocuments: { type: "cloud DMS · OCR + walls", color: '#8b6f47', defaultTier: 'Blue', schedule: 'On check-in', scope: "Matter-centric / OCR'd", sync: '1h ago', order: 5 },
};

// Illustrative base so the headline reads at big-firm scale. The real synced
// manifest docs (155) + this base land the "Documents synced" tile at ~43,200,
// and it ticks up as the admin syncs more. Likewise a plausible base for the
// "synced in last hour" tile, on top of which real session syncs are added.
const SYNCED_BASE = 43_045;
const SYNCED_LAST_HOUR_BASE = 1_284;

// manifest.csv column → sensitivity colour → confidentiality tier mix bucket
// [Public, Internal, Confidential, Restricted].
const COLOUR_TO_MIX_IDX: Record<string, number> = { Green: 0, Blue: 1, Yellow: 2, Purple: 3 };

type ManifestRow = {
  docId: string;
  title: string;
  contentType: string;
  format: string;
  practice: string;
  region: string;
  industry: string;
  sensitivityTier: string; // Green/Blue/Yellow/Purple/Unclassified
  owner: string;
  dateCreated: string;
  reuseCount: string;
  status: string; // active / stale / pending_triage
  sourceSystem: string;
  engagementCode: string;
  hasClientName: boolean;
  hasFinancials: boolean;
  hasPii: boolean;
  hasPhi: boolean;
  topic: string;
  filePath: string;
};

// ---- CSV parsing (RFC-4180-ish: quoted fields, embedded commas / quotes) ----
function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let field = '';
  let row: string[] = [];
  let inQuotes = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c === '"') {
        if (text[i + 1] === '"') { field += '"'; i++; }
        else inQuotes = false;
      } else field += c;
    } else if (c === '"') {
      inQuotes = true;
    } else if (c === ',') {
      row.push(field); field = '';
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      row.push(field); field = '';
      if (row.length > 1 || row[0] !== '') rows.push(row);
      row = [];
    } else field += c;
  }
  if (field !== '' || row.length) { row.push(field); rows.push(row); }
  return rows;
}

function truthy(s: string | undefined): boolean {
  return (s ?? '').trim().toLowerCase() === 'true';
}

function parseManifest(csv: string): ManifestRow[] {
  const rows = parseCsv(csv);
  if (rows.length < 2) return [];
  const header = rows[0].map((h) => h.trim());
  const idx = (name: string) => header.indexOf(name);
  const c = {
    docId: idx('doc_id'), title: idx('title'), contentType: idx('content_type'),
    format: idx('format'), practice: idx('practice'), region: idx('region'),
    industry: idx('industry'), sensitivityTier: idx('sensitivity_tier'),
    owner: idx('owner'), dateCreated: idx('date_created'), reuseCount: idx('reuse_count'),
    status: idx('status'), sourceSystem: idx('source_system'), engagementCode: idx('engagement_code'),
    hasClientName: idx('has_client_name'), hasFinancials: idx('has_financials'),
    hasPii: idx('has_pii'), hasPhi: idx('has_phi'), topic: idx('topic'), filePath: idx('file_path'),
  };
  const out: ManifestRow[] = [];
  for (let i = 1; i < rows.length; i++) {
    const r = rows[i];
    const g = (j: number) => (j >= 0 ? (r[j] ?? '').trim() : '');
    if (!g(c.docId)) continue;
    out.push({
      docId: g(c.docId), title: g(c.title), contentType: g(c.contentType), format: g(c.format),
      practice: g(c.practice), region: g(c.region), industry: g(c.industry),
      sensitivityTier: g(c.sensitivityTier), owner: g(c.owner), dateCreated: g(c.dateCreated),
      reuseCount: g(c.reuseCount), status: g(c.status), sourceSystem: g(c.sourceSystem),
      engagementCode: g(c.engagementCode), hasClientName: truthy(g(c.hasClientName)),
      hasFinancials: truthy(g(c.hasFinancials)), hasPii: truthy(g(c.hasPii)),
      hasPhi: truthy(g(c.hasPhi)), topic: g(c.topic), filePath: g(c.filePath),
    });
  }
  return out;
}

// ---- Manifest fetch + cache -------------------------------------------------
let manifestCache: { rows: ManifestRow[]; at: number } | null = null;
const MANIFEST_TTL_MS = 5 * 60 * 1000;

async function loadManifest(meridianVolumePath: string): Promise<ManifestRow[]> {
  if (manifestCache && Date.now() - manifestCache.at < MANIFEST_TTL_MS) return manifestCache.rows;
  const host = (process.env.DATABRICKS_HOST ?? '')
    .replace(/\/$/, '')
    .replace(/^(?!https?:\/\/)/, 'https://');
  if (!host) throw new Error('DATABRICKS_HOST not set');
  const path = `${meridianVolumePath.replace(/\/$/, '')}/_manifest/manifest.csv`;
  const url = `${host}/api/2.0/fs/files${path.split('/').map(encodeURIComponent).join('/')}`;
  const headers = await spHeaders();
  const resp = await fetch(url, { headers });
  if (!resp.ok) throw new Error(`manifest fetch failed (${resp.status})`);
  const rows = parseManifest(await resp.text());
  manifestCache = { rows, at: Date.now() };
  return rows;
}

const isPending = (r: ManifestRow) => r.status === 'pending_triage';

/** Which pending_triage docIds already exist in app.assets (synced this session). */
async function syncedDocIds(db: AppDb, docIds: string[]): Promise<Set<string>> {
  if (docIds.length === 0) return new Set();
  const res = await db.execute(
    sql`SELECT id FROM app.assets WHERE id IN (${sql.join(docIds.map((d) => sql`${d}`), sql`, `)})`,
  );
  return new Set((res.rows as { id: string }[]).map((r) => r.id));
}

// Derive a confidentiality tier (0–3) + triage route for a landed inbox doc from
// its sensitivity flags (inbox docs are 'Unclassified' until triaged).
function deriveTier(r: ManifestRow): number {
  if (r.hasPhi) return 3;
  if (r.hasFinancials) return 2;
  if (r.hasClientName || r.hasPii) return 1;
  return 0;
}
function deriveRoute(r: ManifestRow, tier: number): 'clear-pass' | 'human-review' | 'dual-review' {
  if (tier === 3 || (r.hasPii && r.hasFinancials)) return 'dual-review';
  if (tier === 0) return 'clear-pass';
  return 'human-review';
}

export function registerIntakeRoutes(
  app: Application,
  deps: { db: AppDb; meridianVolumePath: string; catalogSchema?: string | null },
): void {
  const { db, meridianVolumePath } = deps;

  // Per-source synced / not-synced counts + the five headline tiles.
  app.get('/api/intake/sources', async (_req, res) => {
    try {
      const rows = await loadManifest(meridianVolumePath);
      const pendingIds = rows.filter(isPending).map((r) => r.docId);
      const synced = await syncedDocIds(db, pendingIds);

      const bySource = new Map<
        string,
        { synced: number; unsynced: number; mix: [number, number, number, number] }
      >();
      for (const r of rows) {
        const s = r.sourceSystem;
        if (!SOURCE_META[s]) continue;
        const e = bySource.get(s) ?? { synced: 0, unsynced: 0, mix: [0, 0, 0, 0] as [number, number, number, number] };
        if (isPending(r) && !synced.has(r.docId)) {
          e.unsynced += 1;
        } else {
          e.synced += 1;
          const mi = COLOUR_TO_MIX_IDX[r.sensitivityTier];
          if (mi != null) e.mix[mi] += 1;
        }
        bySource.set(s, e);
      }

      const sources = [...bySource.entries()]
        .map(([name, e]) => ({ name, ...SOURCE_META[name], synced: e.synced, unsynced: e.unsynced, mix: e.mix }))
        .sort((a, b) => a.order - b.order);

      const realSynced = sources.reduce((n, s) => n + s.synced, 0);
      const totalUnsynced = sources.reduce((n, s) => n + s.unsynced, 0);
      const sessionSynced = synced.size; // pending docs already pulled into app.assets
      const summary = await queueSummary(db);

      res.json({
        stats: {
          totalSynced: SYNCED_BASE + realSynced,
          sourcesSynced: sources.length,
          syncedLastHour: SYNCED_LAST_HOUR_BASE + sessionSynced,
          newThisWeek: totalUnsynced,
          awaitingSanitization: summary.in_sanitization,
        },
        sources,
      });
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });

  // The files for one source — unsynced (selectable) first, then synced.
  app.get('/api/intake/sources/:source/files', async (req, res) => {
    try {
      const source = decodeURIComponent(req.params.source);
      const rows = await loadManifest(meridianVolumePath);
      const mine = rows.filter((r) => r.sourceSystem === source);
      const pendingIds = mine.filter(isPending).map((r) => r.docId);
      const synced = await syncedDocIds(db, pendingIds);
      const files = mine
        .map((r) => ({
          docId: r.docId,
          title: r.title,
          docType: r.contentType,
          industry: r.industry,
          tier: r.sensitivityTier,
          synced: !isPending(r) || synced.has(r.docId),
          filePath: r.filePath,
        }))
        .sort((a, b) => Number(a.synced) - Number(b.synced) || a.title.localeCompare(b.title));
      res.json({ source, files });
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });

  // Sync selected (pending) docs → create in-sanitization assets so they land in
  // the Sanitize queue. Only pending_triage rows are eligible.
  app.post('/api/intake/sync', express.json({ limit: '256kb' }), async (req, res) => {
    try {
      const docIds: string[] = Array.isArray(req.body?.docIds) ? req.body.docIds : [];
      if (docIds.length === 0) {
        res.status(400).json({ error: 'no docIds' });
        return;
      }
      const rows = await loadManifest(meridianVolumePath);
      const want = new Set(docIds);
      const toSync = rows.filter((r) => want.has(r.docId) && isPending(r));
      let n = 0;
      const newIds: string[] = [];
      for (const r of toSync) {
        const tier = deriveTier(r);
        const route = deriveRoute(r, tier);
        const inserted = await db.execute(sql`
          INSERT INTO app.assets
            (id, title, content_type, format, practice, industry, geography,
             confidentiality_tier, source_system, native_file_type, author_name,
             engagement_name, topic_area, created_date, reuse_count,
             lifecycle_state, sanitized, detected_entities, entity_decisions)
          VALUES
            (${r.docId}, ${r.title}, ${r.contentType || null}, ${r.format || null},
             ${r.practice || null}, ${r.industry || null}, ${r.region || null},
             ${tier}, ${r.sourceSystem}, 'pdf', ${r.owner || null},
             ${r.engagementCode || null}, ${r.topic || null},
             ${/^\d{4}-\d{2}-\d{2}/.test(r.dateCreated) ? r.dateCreated.slice(0, 10) : null},
             ${Number(r.reuseCount) || 0},
             'in_sanitization', false, '[]'::jsonb, '{}'::jsonb)
          ON CONFLICT (id) DO NOTHING
          RETURNING id
        `);
        if (inserted.rows.length === 0) continue;
        n += 1;
        newIds.push(r.docId);
        await db.execute(sql`
          INSERT INTO app.sanitization_triage (asset_id, predicted_route, route_confidence, tier, scored_by, entity_count)
          VALUES (${r.docId}, ${route}, NULL, ${tier}, 'rule',
                  ${Number(r.hasClientName) + Number(r.hasFinancials) + Number(r.hasPii) + Number(r.hasPhi)})
          ON CONFLICT (asset_id) DO NOTHING
        `);
      }
      // The rule route above is provisional; the AI step + triage model replace
      // it in real time (route, confidence, auto-clear eligibility).
      void triageAssets(db, newIds, deps.catalogSchema ?? null);
      void classifyAssets(db, { ids: newIds });
      res.json({ synced: n });
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
}
