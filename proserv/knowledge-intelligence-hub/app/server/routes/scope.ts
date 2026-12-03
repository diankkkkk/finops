import type { Application } from 'express';
import express from 'express';
import type { AppDb } from '../db/index.js';
import { getCurrentUserEmail } from '../lib/user.js';
import {
  deriveUserScopes, getStoredOverrides, saveOverrides, deleteOverrides,
  getStoredProfile, saveProfilePrimary, logScopeFeedback, buildEngineProfile,
} from '../db/queries/scope.js';
import {
  buildScopes, REGIONS, INDUSTRIES, PRACTICES, type Dim, type ScopeName,
} from '../lib/scope/scopeLogic.js';

/**
 * Scope logic v2 — user endpoints (own data only; additive, flag scope_logic_v2).
 *   GET    /api/discover/scopes              — the three derived scopes
 *   GET    /api/discover/scopes/overrides    — the user's saved customizations
 *   PUT    /api/discover/scopes/overrides    — save pins/hides/excluded/default
 *   DELETE /api/discover/scopes/overrides    — reset all customizations
 *   PUT    /api/profile/primary              — confirm/lock primary region/practice/industry
 *   POST   /api/discover/scopes/feedback     — log an implicit signal
 *
 * No admin controls here. Non-admin responses carry no numeric edge/score
 * (deriveUserScopes passes isAdmin=false). An admin-role primitive arrives with
 * the Phase-2 Configure mode; for now every caller is a non-admin.
 */
export function registerScopeRoutes(app: Application, deps: { db: AppDb }): void {
  const { db } = deps;
  const json = express.json({ limit: '64kb' });
  const DIM_KEY: Record<'regions' | 'industries' | 'practices', { dim: Dim; valid: string[] }> = {
    regions: { dim: 'region', valid: REGIONS },
    industries: { dim: 'industry', valid: INDUSTRIES },
    practices: { dim: 'practice', valid: PRACTICES },
  };
  const SCOPE_NAMES: ScopeName[] = ['narrow', 'recommended', 'broaden'];

  // Keep only taxonomy-valid values, de-duped, max 3 per dimension.
  const cleanDimMap = (m: unknown): Record<string, string[]> => {
    const out: Record<string, string[]> = {};
    const src = (m && typeof m === 'object') ? (m as Record<string, unknown>) : {};
    for (const key of Object.keys(DIM_KEY) as Array<keyof typeof DIM_KEY>) {
      const valid = DIM_KEY[key].valid;
      const vals = Array.isArray(src[key]) ? (src[key] as unknown[]).map(String) : [];
      out[key] = [...new Set(vals.filter((v) => valid.includes(v)))].slice(0, 3);
    }
    return out;
  };

  app.get('/api/discover/scopes', async (req, res) => {
    try { res.json(await deriveUserScopes(db, getCurrentUserEmail(req), false)); }
    catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  app.get('/api/discover/scopes/overrides', async (req, res) => {
    try {
      const ov = await getStoredOverrides(db, getCurrentUserEmail(req));
      res.json({ pins: ov.pins, hides: ov.hides, excludedEngagements: ov.excludedEngagements, defaultScope: ov.defaultScope });
    } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  app.put('/api/discover/scopes/overrides', json, async (req, res) => {
    try {
      const email = getCurrentUserEmail(req);
      const body = (req.body ?? {}) as Record<string, unknown>;
      const pins = cleanDimMap(body.pins);
      const hides = cleanDimMap(body.hides);

      // Reject hiding the current anchor (clear message, per spec).
      const profile = await buildEngineProfile(db, email);
      const anchor = buildScopes(profile).anchor;
      for (const [key, meta] of Object.entries(DIM_KEY)) {
        const anchorVal = anchor[meta.dim];
        if (hides[key]?.includes(anchorVal)) {
          res.status(400).json({ error: `"${anchorVal}" is your anchor and can't be hidden. Change it in profile settings instead.` });
          return;
        }
      }
      const excludedEngagements = Array.isArray(body.excludedEngagements) ? (body.excludedEngagements as unknown[]).map(String) : [];
      const ds = body.defaultScope;
      const defaultScope = SCOPE_NAMES.includes(ds as ScopeName) ? (ds as ScopeName) : null;

      await saveOverrides(db, email, { pins, hides, excludedEngagements, defaultScope });
      res.json(await deriveUserScopes(db, email, false));
    } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  app.delete('/api/discover/scopes/overrides', async (req, res) => {
    try {
      const email = getCurrentUserEmail(req);
      await deleteOverrides(db, email);
      res.json(await deriveUserScopes(db, email, false));
    } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  app.put('/api/profile/primary', json, async (req, res) => {
    try {
      const email = getCurrentUserEmail(req);
      const b = (req.body ?? {}) as Record<string, unknown>;
      const pick = (v: unknown, valid: string[]) => (typeof v === 'string' && valid.includes(v) ? v : null);
      const locksIn = (b.locks && typeof b.locks === 'object') ? (b.locks as Record<string, unknown>) : {};
      const existing = await getStoredProfile(db, email);
      await saveProfilePrimary(db, email, {
        primaryRegion: pick(b.primaryRegion, REGIONS) ?? existing?.primaryRegion ?? null,
        primaryPractice: pick(b.primaryPractice, PRACTICES) ?? existing?.primaryPractice ?? null,
        primaryIndustry: pick(b.primaryIndustry, INDUSTRIES) ?? existing?.primaryIndustry ?? null,
        locks: { region: !!locksIn.region, industry: !!locksIn.industry, practice: !!locksIn.practice },
      });
      res.json(await deriveUserScopes(db, email, false));
    } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  app.post('/api/discover/scopes/feedback', json, async (req, res) => {
    try {
      const email = getCurrentUserEmail(req);
      const b = (req.body ?? {}) as Record<string, unknown>;
      const dimension = String(b.dimension ?? '');
      const value = String(b.value ?? '');
      const action = String(b.action ?? '');
      if (!['region', 'industry', 'practice'].includes(dimension) || !value
          || !['pin', 'unpin', 'hide', 'unhide', 'not_relevant'].includes(action)) {
        res.status(400).json({ error: 'invalid feedback' });
        return;
      }
      await logScopeFeedback(db, email, { dimension, value, anchorValue: b.anchorValue ? String(b.anchorValue) : null, action });
      res.json({ ok: true });
    } catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });
}
