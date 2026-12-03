import type { Application } from 'express';
import express from 'express';
import type { AppDb } from '../db/index.js';
import { getCurrentUserEmail } from '../lib/user.js';
import { getExperts, getPeople, recordOutreach, PERSONA_RECOMMENDED, type PeopleQuery } from '../db/queries/discoverPeople.js';

/**
 * Discover · People & Experts API (new routes only; additive, feature-flagged).
 * GET /api/discover/experts, /api/discover/people, and the outreach actions.
 */
export function registerDiscoverPeopleRoutes(app: Application, deps: { db: AppDb }): void {
  const { db } = deps;
  const arr = (v: unknown): string[] => (Array.isArray(v) ? v.map(String) : typeof v === 'string' && v ? [v] : []);

  const parse = (req: express.Request): PeopleQuery => ({
    region: arr(req.query.region),
    industry: arr(req.query.industry),
    practice: arr(req.query.practice),
    connection: arr(req.query.connection),
    q: typeof req.query.q === 'string' ? req.query.q : '',
    sort: typeof req.query.sort === 'string' ? req.query.sort : '',
    scope: req.query.scope === 'firm' ? 'firm' : 'network',
    limit: Math.min(200, Number(req.query.limit) || 60),
    userEmail: getCurrentUserEmail(req),
  });

  app.get('/api/discover/recommended', (_req, res) => res.json(PERSONA_RECOMMENDED));

  app.get('/api/discover/experts', async (req, res) => {
    try { res.json(await getExperts(db, parse(req))); }
    catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  app.get('/api/discover/people', async (req, res) => {
    try { res.json(await getPeople(db, parse(req))); }
    catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });

  const json = express.json({ limit: '64kb' });
  app.post('/api/discover/people/:id/message', json, async (req, res) => {
    try { res.json(await recordOutreach(db, { userEmail: getCurrentUserEmail(req), personId: req.params.id, kind: 'message' })); }
    catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });
  app.post('/api/discover/people/:id/intro-request', json, async (req, res) => {
    try { res.json(await recordOutreach(db, { userEmail: getCurrentUserEmail(req), personId: req.params.id, kind: 'intro' })); }
    catch (e) { res.status(500).json({ error: (e as Error).message }); }
  });
}
