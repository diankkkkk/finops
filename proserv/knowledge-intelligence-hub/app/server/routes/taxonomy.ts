import type { Application } from 'express';
import express from 'express';
import type { AppDb } from '../db/index.js';
import {
  getFullTaxonomy,
  addPractice,
  renamePractice,
  deletePractice,
  addSub,
  renameSub,
  deleteSub,
  addSubIndustry,
  renameSubIndustry,
  deleteSubIndustry,
  addFlat,
  renameFlat,
  deleteFlat,
  reorderFlat,
  toggleCoverage,
} from '../db/queries/taxonomy.js';
import { classifyAssets, classifyCoverage, classifyStatus } from '../lib/classifyAssets.js';

/**
 * Taxonomy Manager admin API (Intake page). Every mutation persists to Lakebase
 * and returns the full refreshed taxonomy, so the client just replaces its
 * state — no partial/optimistic drift, and a refresh shows the same data.
 */
export function registerTaxonomyRoutes(app: Application, deps: { db: AppDb }): void {
  const { db } = deps;
  const json = express.json({ limit: '256kb' });
  const name = (req: { body?: { name?: unknown } }) =>
    typeof req.body?.name === 'string' ? req.body.name.trim() : '';

  // AI tagging (ai_classify) — status + coverage, and a re-classify trigger.
  app.get('/api/taxonomy-manager/classify', async (_req, res) => {
    try {
      res.json({ ...classifyStatus(), coverage: await classifyCoverage(db) });
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.post('/api/taxonomy-manager/classify', json, async (req, res) => {
    void classifyAssets(db, { force: req.body?.force === true });
    res.json(classifyStatus());
  });

  app.get('/api/taxonomy-manager', async (_req, res) => {
    try {
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });

  // --- Practices ---
  app.post('/api/taxonomy-manager/practices', json, async (req, res) => {
    try {
      const n = name(req);
      if (!n) {
        res.status(400).json({ error: 'name required' });
        return;
      }
      await addPractice(db, n);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.patch('/api/taxonomy-manager/practices/:id', json, async (req, res) => {
    try {
      const n = name(req);
      if (!n) {
        res.status(400).json({ error: 'name required' });
        return;
      }
      await renamePractice(db, req.params.id, n);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.delete('/api/taxonomy-manager/practices/:id', async (req, res) => {
    try {
      await deletePractice(db, req.params.id);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });

  // --- Sub-practices ---
  app.post('/api/taxonomy-manager/practices/:id/subs', json, async (req, res) => {
    try {
      const n = name(req);
      if (!n) {
        res.status(400).json({ error: 'name required' });
        return;
      }
      await addSub(db, req.params.id, n);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.patch('/api/taxonomy-manager/subs/:id', json, async (req, res) => {
    try {
      const n = name(req);
      if (!n) {
        res.status(400).json({ error: 'name required' });
        return;
      }
      await renameSub(db, req.params.id, n);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.delete('/api/taxonomy-manager/subs/:id', async (req, res) => {
    try {
      await deleteSub(db, req.params.id);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });

  // --- Sub-industries (industries are hierarchical, like practices) ---
  app.post('/api/taxonomy-manager/industries/:id/subs', json, async (req, res) => {
    try {
      const n = name(req);
      if (!n) {
        res.status(400).json({ error: 'name required' });
        return;
      }
      await addSubIndustry(db, req.params.id, n);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.patch('/api/taxonomy-manager/subindustries/:id', json, async (req, res) => {
    try {
      const n = name(req);
      if (!n) {
        res.status(400).json({ error: 'name required' });
        return;
      }
      await renameSubIndustry(db, req.params.id, n);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.delete('/api/taxonomy-manager/subindustries/:id', async (req, res) => {
    try {
      await deleteSubIndustry(db, req.params.id);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });

  // --- Flat axes: industries / geographies ---
  app.post('/api/taxonomy-manager/flat/:axis', json, async (req, res) => {
    try {
      const n = name(req);
      if (!n) {
        res.status(400).json({ error: 'name required' });
        return;
      }
      await addFlat(db, req.params.axis, n);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.patch('/api/taxonomy-manager/flat/:axis/:id', json, async (req, res) => {
    try {
      const n = name(req);
      if (!n) {
        res.status(400).json({ error: 'name required' });
        return;
      }
      await renameFlat(db, req.params.axis, req.params.id, n);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.delete('/api/taxonomy-manager/flat/:axis/:id', async (req, res) => {
    try {
      await deleteFlat(db, req.params.axis, req.params.id);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.post('/api/taxonomy-manager/flat/:axis/reorder', json, async (req, res) => {
    try {
      const ids: string[] = Array.isArray(req.body?.ids) ? req.body.ids : [];
      await reorderFlat(db, req.params.axis, ids);
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });

  // --- Coverage matrix ---
  app.post('/api/taxonomy-manager/coverage/toggle', json, async (req, res) => {
    try {
      const { geographyId, practiceId, industryId } = req.body ?? {};
      if (!geographyId || !practiceId || !industryId) {
        res.status(400).json({ error: 'geographyId, practiceId, industryId required' });
        return;
      }
      await toggleCoverage(db, { geographyId, practiceId, industryId });
      res.json(await getFullTaxonomy(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
}
