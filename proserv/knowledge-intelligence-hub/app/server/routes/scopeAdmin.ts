import type { Application, Request } from 'express';
import express from 'express';
import type { AppDb } from '../db/index.js';
import { getCurrentUserEmail } from '../lib/user.js';
import { requireAdmin } from '../lib/admin.js';
import {
  getPublishedRow, getDraftRow, listVersions, getAudit, saveDraft, discardDraft,
  publishDraft, rollbackTo, previewImpact, listSuggestions, decideSuggestion,
} from '../db/queries/scopeConfig.js';
import type { ScopeConfig, Dim } from '../lib/scope/scopeLogic.js';

/**
 * Admin Configure (Phase 2) — platform-admin only; every route is behind
 * requireAdmin (hiding the UI is not access control). Edits a single draft,
 * previews impact over the reference personas, publishes atomically with a
 * note, rolls back, and reads the audit log + suggestions inbox.
 */
export function registerScopeAdminRoutes(app: Application, deps: { db: AppDb; isAdmin: (req: Request) => boolean }): void {
  const { db, isAdmin } = deps;
  const json = express.json({ limit: '256kb' });
  const guard = requireAdmin(isAdmin);
  const actor = (req: Request) => getCurrentUserEmail(req);

  // Validate a draft payload: weights sum to 1, everything in [0,1], caps are
  // non-negative integers. Returns an error string or null.
  const validate = (config: Partial<ScopeConfig>, edges: Record<string, Array<[string, string, number]>>): string | null => {
    const w = config.weights;
    if (w && Math.abs((w.graph ?? 0) + (w.signal ?? 0) - 1) > 1e-6) return 'graph + signal weights must sum to 1.';
    for (const d of ['region', 'industry', 'practice'] as Dim[]) {
      const t = config.threshold?.[d];
      if (t != null && (t < 0 || t > 1)) return `threshold.${d} must be between 0 and 1.`;
    }
    for (const dim of Object.keys(edges)) {
      for (const e of edges[dim] ?? []) {
        if (!Array.isArray(e) || e.length !== 3 || typeof e[2] !== 'number' || e[2] < 0 || e[2] > 1) return `edge weights in ${dim} must be between 0 and 1.`;
      }
    }
    const caps = [config.caps?.recommended, config.caps?.broaden].filter(Boolean) as Array<Record<string, number>>;
    for (const c of caps) for (const k of Object.keys(c)) {
      if (!Number.isInteger(c[k]) || c[k] < 0) return 'caps must be non-negative integers.';
    }
    return null;
  };

  app.get('/api/admin/scope-config', guard, async (_req, res) => {
    try { res.json({ published: await getPublishedRow(db), draft: await getDraftRow(db) }); }
    catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  app.put('/api/admin/scope-config/draft', guard, json, async (req, res) => {
    try {
      const b = (req.body ?? {}) as { config?: Partial<ScopeConfig>; edges?: Record<string, Array<[string, string, number]>>; note?: string };
      const config = b.config ?? {}, edges = b.edges ?? {};
      const err = validate(config, edges);
      if (err) { res.status(400).json({ error: err }); return; }
      res.json(await saveDraft(db, actor(req), config, edges as never, b.note ?? null));
    } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  app.delete('/api/admin/scope-config/draft', guard, async (req, res) => {
    try { await discardDraft(db, actor(req)); res.json({ ok: true }); }
    catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  app.post('/api/admin/scope-config/preview', guard, json, async (req, res) => {
    try {
      const b = (req.body ?? {}) as { config?: Partial<ScopeConfig>; edges?: Record<string, Array<[string, string, number]>> };
      const draft = await getDraftRow(db);
      const published = await getPublishedRow(db);
      const config = b.config ?? draft?.config ?? {};
      const edges = (b.edges ?? draft?.edges ?? {}) as never;
      res.json(previewImpact(config, edges, published?.config ?? {}, (published?.edges ?? {}) as never));
    } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  app.post('/api/admin/scope-config/publish', guard, json, async (req, res) => {
    try {
      const note = String(((req.body ?? {}) as { note?: string }).note ?? '').trim();
      if (!note) { res.status(400).json({ error: 'A publish note is required.' }); return; }
      res.json(await publishDraft(db, actor(req), note));
    } catch (e) { res.status(400).json({ error: (e as Error).message }); }
  });

  app.post('/api/admin/scope-config/rollback', guard, json, async (req, res) => {
    try {
      const version = Number(((req.body ?? {}) as { version?: number }).version);
      if (!Number.isFinite(version)) { res.status(400).json({ error: 'version required.' }); return; }
      res.json(await rollbackTo(db, actor(req), version));
    } catch (e) { res.status(400).json({ error: (e as Error).message }); }
  });

  app.get('/api/admin/scope-config/versions', guard, async (_req, res) => {
    try { res.json(await listVersions(db)); } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });
  app.get('/api/admin/scope-config/audit', guard, async (_req, res) => {
    try { res.json(await getAudit(db)); } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });
  app.get('/api/admin/scope-config/suggestions', guard, async (_req, res) => {
    try { res.json(await listSuggestions(db)); } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });
  app.post('/api/admin/scope-config/suggestions/:id/:decision', guard, async (req, res) => {
    try {
      const id = Number(req.params.id);
      const accept = req.params.decision === 'accept';
      await decideSuggestion(db, actor(req), id, accept);
      res.json({ ok: true });
    } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });
}
