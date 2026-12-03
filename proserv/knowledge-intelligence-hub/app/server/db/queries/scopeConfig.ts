/**
 * Admin Configure (Phase 2) — the versioned scope config the engine reads.
 *
 * One published row at a time holds config_json (weights/thresholds/caps/…) +
 * edges_json (the three relationship graphs). Admins edit a single draft, then
 * publish (atomic swap) with a note; every change is audited and any prior
 * version can be rolled back to. The engine falls back to the baked DEFAULTS
 * when nothing is published.
 */
import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';
import {
  DEFAULTS, GRAPHS, buildGraphFromEdges, buildScopes, PERSONAS,
  type Dim, type ScopeConfig, type GraphFn, type BuildResult,
} from '../../lib/scope/scopeLogic.js';

type EdgeTriple = [string, string, number];
type EdgeMap = Record<Dim, EdgeTriple[]>;
const DIMS: Dim[] = ['region', 'industry', 'practice'];

export interface PublishedConfig {
  version: number;
  config: Partial<ScopeConfig>;
  graphs: Partial<Record<Dim, GraphFn>>;
}

function edgesToGraphs(edges: Partial<EdgeMap>): Partial<Record<Dim, GraphFn>> {
  const graphs: Partial<Record<Dim, GraphFn>> = {};
  DIMS.forEach((d) => { if (edges[d]?.length) graphs[d] = buildGraphFromEdges(edges[d] as EdgeTriple[]); });
  return graphs;
}
const bakedEdges = (): EdgeMap => ({
  region: GRAPHS.region.edges.map((e) => [e.a, e.b, e.w] as EdgeTriple),
  industry: GRAPHS.industry.edges.map((e) => [e.a, e.b, e.w] as EdgeTriple),
  practice: GRAPHS.practice.edges.map((e) => [e.a, e.b, e.w] as EdgeTriple),
});
const bakedConfig = (): Partial<ScopeConfig> => ({
  weights: DEFAULTS.weights, threshold: DEFAULTS.threshold, caps: DEFAULTS.caps,
  companion: DEFAULTS.companion, statusWeight: DEFAULTS.statusWeight, profileBonus: DEFAULTS.profileBonus,
  narrowSubCap: DEFAULTS.narrowSubCap, maxPins: DEFAULTS.maxPins, relaxSteps: DEFAULTS.relaxSteps,
});

/** The published config the engine reads, or null when nothing is published. */
export async function getPublishedConfig(db: AppDb): Promise<PublishedConfig | null> {
  const res = await db.execute(sql`
    SELECT version, config_json, edges_json FROM app.scope_config_versions
    WHERE status = 'published' ORDER BY version DESC LIMIT 1
  `);
  const r = res.rows[0] as Record<string, unknown> | undefined;
  if (!r) return null;
  return {
    version: Number(r.version),
    config: (r.config_json as Partial<ScopeConfig>) ?? {},
    graphs: edgesToGraphs((r.edges_json as Partial<EdgeMap>) ?? {}),
  };
}

/** Seed v1 (published) from the baked expert priors, once. */
export async function seedScopeConfig(db: AppDb): Promise<void> {
  const res = await db.execute(sql`SELECT COUNT(*)::int AS n FROM app.scope_config_versions`);
  if (Number((res.rows[0] as { n: number })?.n ?? 0) > 0) return;
  await db.execute(sql`
    INSERT INTO app.scope_config_versions (status, config_json, edges_json, created_by, published_at, note)
    VALUES ('published', ${JSON.stringify(bakedConfig())}::jsonb, ${JSON.stringify(bakedEdges())}::jsonb, 'system', now(), 'Seed v1 — expert priors')
  `);
}

// ---- Admin reads ----------------------------------------------------------
export interface VersionRow {
  version: number; status: string; config: Partial<ScopeConfig>; edges: Partial<EdgeMap>;
  createdBy: string | null; createdAt: string; publishedAt: string | null; note: string | null;
}
function rowToVersion(r: Record<string, unknown>): VersionRow {
  return {
    version: Number(r.version), status: r.status as string,
    config: (r.config_json as Partial<ScopeConfig>) ?? {}, edges: (r.edges_json as Partial<EdgeMap>) ?? {},
    createdBy: (r.created_by as string) ?? null, createdAt: String(r.created_at),
    publishedAt: r.published_at ? String(r.published_at) : null, note: (r.note as string) ?? null,
  };
}
export async function getPublishedRow(db: AppDb): Promise<VersionRow | null> {
  const res = await db.execute(sql`SELECT * FROM app.scope_config_versions WHERE status='published' ORDER BY version DESC LIMIT 1`);
  const r = res.rows[0] as Record<string, unknown> | undefined;
  return r ? rowToVersion(r) : null;
}
export async function getDraftRow(db: AppDb): Promise<VersionRow | null> {
  const res = await db.execute(sql`SELECT * FROM app.scope_config_versions WHERE status='draft' ORDER BY version DESC LIMIT 1`);
  const r = res.rows[0] as Record<string, unknown> | undefined;
  return r ? rowToVersion(r) : null;
}
export async function listVersions(db: AppDb): Promise<VersionRow[]> {
  const res = await db.execute(sql`SELECT * FROM app.scope_config_versions ORDER BY version DESC LIMIT 100`);
  return (res.rows as Array<Record<string, unknown>>).map(rowToVersion);
}
export async function getAudit(db: AppDb): Promise<Array<{ id: number; actor: string | null; action: string; version: number | null; createdAt: string; diff: unknown }>> {
  const res = await db.execute(sql`SELECT id, actor, action, version, diff_json, created_at FROM app.scope_audit_log ORDER BY id DESC LIMIT 200`);
  return (res.rows as Array<Record<string, unknown>>).map((r) => ({
    id: Number(r.id), actor: (r.actor as string) ?? null, action: r.action as string,
    version: r.version != null ? Number(r.version) : null, createdAt: String(r.created_at), diff: r.diff_json ?? {},
  }));
}
async function audit(db: AppDb, actor: string, action: string, version: number | null, diff: unknown): Promise<void> {
  await db.execute(sql`INSERT INTO app.scope_audit_log (actor, action, version, diff_json) VALUES (${actor}, ${action}, ${version}, ${JSON.stringify(diff ?? {})}::jsonb)`);
}

// ---- Admin writes ---------------------------------------------------------
/** Create or update the single working draft. */
export async function saveDraft(db: AppDb, actor: string, config: Partial<ScopeConfig>, edges: Partial<EdgeMap>, note: string | null): Promise<VersionRow> {
  const existing = await getDraftRow(db);
  if (existing) {
    await db.execute(sql`
      UPDATE app.scope_config_versions SET config_json=${JSON.stringify(config)}::jsonb, edges_json=${JSON.stringify(edges)}::jsonb, note=${note}, created_by=${actor}, created_at=now()
      WHERE version=${existing.version}
    `);
    await audit(db, actor, 'save_draft', existing.version, { note });
    return (await getDraftRow(db))!;
  }
  const res = await db.execute(sql`
    INSERT INTO app.scope_config_versions (status, config_json, edges_json, created_by, note)
    VALUES ('draft', ${JSON.stringify(config)}::jsonb, ${JSON.stringify(edges)}::jsonb, ${actor}, ${note})
    RETURNING version
  `);
  const version = Number((res.rows[0] as { version: number }).version);
  await audit(db, actor, 'save_draft', version, { note });
  return (await getDraftRow(db))!;
}
export async function discardDraft(db: AppDb, actor: string): Promise<void> {
  const d = await getDraftRow(db);
  if (!d) return;
  await db.execute(sql`DELETE FROM app.scope_config_versions WHERE version=${d.version} AND status='draft'`);
  await audit(db, actor, 'discard_draft', d.version, {});
}
/** Publish the current draft: archive the live row, flip the draft to published. */
export async function publishDraft(db: AppDb, actor: string, note: string): Promise<VersionRow> {
  const draft = await getDraftRow(db);
  if (!draft) throw new Error('No draft to publish.');
  await db.execute(sql`UPDATE app.scope_config_versions SET status='archived' WHERE status='published'`);
  await db.execute(sql`UPDATE app.scope_config_versions SET status='published', published_at=now(), note=${note}, created_by=${actor} WHERE version=${draft.version}`);
  await audit(db, actor, 'publish', draft.version, { note });
  return (await getPublishedRow(db))!;
}
/** Roll back by copying a prior version's content into a fresh published row. */
export async function rollbackTo(db: AppDb, actor: string, version: number): Promise<VersionRow> {
  const res = await db.execute(sql`SELECT config_json, edges_json FROM app.scope_config_versions WHERE version=${version} LIMIT 1`);
  const r = res.rows[0] as Record<string, unknown> | undefined;
  if (!r) throw new Error('Version not found.');
  await db.execute(sql`UPDATE app.scope_config_versions SET status='archived' WHERE status='published'`);
  const ins = await db.execute(sql`
    INSERT INTO app.scope_config_versions (status, config_json, edges_json, created_by, published_at, note)
    VALUES ('published', ${JSON.stringify(r.config_json)}::jsonb, ${JSON.stringify(r.edges_json)}::jsonb, ${actor}, now(), ${'Rollback to v' + version})
    RETURNING version
  `);
  const newV = Number((ins.rows[0] as { version: number }).version);
  await audit(db, actor, 'rollback', newV, { from: version });
  return (await getPublishedRow(db))!;
}

// ---- Preview impact (over the reference personas) -------------------------
const setKey = (b: BuildResult['scopes']['recommended']) => JSON.stringify({
  r: [...b.regions].sort(), i: [...b.industries].sort(), p: [...b.practices].sort(),
});
export function previewImpact(config: Partial<ScopeConfig>, edges: Partial<EdgeMap>, baseConfig: Partial<ScopeConfig>, baseEdges: Partial<EdgeMap>) {
  const draftGraphs = edgesToGraphs(edges), baseGraphs = edgesToGraphs(baseEdges);
  const personas = PERSONAS.map((p) => {
    const before = buildScopes(p, baseConfig, baseGraphs).scopes;
    const after = buildScopes(p, config, draftGraphs).scopes;
    const recChanged = setKey(before.recommended) !== setKey(after.recommended);
    const brChanged = setKey(before.broaden) !== setKey(after.broaden);
    return {
      name: p.name, changed: recChanged || brChanged,
      before: { recommended: pick(before.recommended), broaden: pick(before.broaden) },
      after: { recommended: pick(after.recommended), broaden: pick(after.broaden) },
    };
  });
  return { usersAffected: personas.filter((x) => x.changed).length, sampleSize: personas.length, personas };
}
const pick = (s: BuildResult['scopes']['recommended']) => ({ regions: s.regions, industries: s.industries, practices: s.practices });

// ---- Suggestions inbox ----------------------------------------------------
export async function listSuggestions(db: AppDb) {
  const res = await db.execute(sql`SELECT * FROM app.scope_suggestions WHERE status='open' ORDER BY support_users DESC, id DESC LIMIT 100`);
  return (res.rows as Array<Record<string, unknown>>).map((r) => ({
    id: Number(r.id), dimension: r.dimension as string, nodeA: r.node_a as string, nodeB: r.node_b as string,
    currentWeight: r.current_weight as number, proposedWeight: r.proposed_weight as number, supportUsers: Number(r.support_users),
  }));
}
export async function decideSuggestion(db: AppDb, actor: string, id: number, accept: boolean): Promise<void> {
  await db.execute(sql`UPDATE app.scope_suggestions SET status=${accept ? 'accepted' : 'rejected'}, decided_by=${actor}, decided_at=now() WHERE id=${id}`);
  await audit(db, actor, accept ? 'accept_suggestion' : 'reject_suggestion', null, { id });
}
