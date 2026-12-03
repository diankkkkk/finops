import type { Application } from 'express';
import {
  listReports,
  saveReport,
  markReportShared,
} from '../db/queries/index.js';
import { getCurrentUserEmail } from '../lib/user.js';
import type { AppDb } from '../db/index.js';
import type { ReportPayload } from '../db/schema.js';

/**
 * Reports routes — the saved comparison-report pack history. The Benchmarking
 * page POSTs a snapshot when "Get comparison report" generates one; the
 * Reports tab lists them and re-shares/re-downloads from the stored payload.
 */

type Deps = { db: AppDb };

export function registerReportsRoutes(app: Application, deps: Deps): void {
  const { db } = deps;

  // GET /api/reports — history, newest first.
  app.get('/api/reports', async (_req, res) => {
    res.json(await listReports(db));
  });

  // POST /api/reports — persist a generated report snapshot.
  app.post('/api/reports', async (req, res) => {
    const b = (req.body ?? {}) as {
      title?: string;
      focusClient?: string;
      benchName?: string;
      payload?: ReportPayload;
    };
    if (!b.title || !b.focusClient || !b.benchName || !b.payload) {
      res.status(400).json({ error: 'title, focusClient, benchName, payload required' });
      return;
    }
    const row = await saveReport(db, {
      title: b.title,
      focusClient: b.focusClient,
      benchName: b.benchName,
      payload: b.payload,
      createdBy: getCurrentUserEmail(req),
    });
    res.json(row);
  });

  // POST /api/reports/:id/share — mark a report (re-)shared. Mocked: records
  // who/when; nothing actually leaves the app.
  app.post('/api/reports/:id/share', async (req, res) => {
    const sharedTo =
      ((req.body ?? {}) as { sharedTo?: string }).sharedTo ||
      getCurrentUserEmail(req);
    const row = await markReportShared(db, req.params.id, sharedTo);
    if (!row) {
      res.status(404).json({ error: 'not found' });
      return;
    }
    res.json(row);
  });
}
