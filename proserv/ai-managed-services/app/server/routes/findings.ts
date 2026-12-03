import express, { type Application } from 'express';
import {
  computeBenchmark,
  findingsSummary,
  getFinding,
  commitRemediation,
  listAllTasks,
  updateTask,
  listFindings,
  listInvestigations,
  listActionDrafts,
  listScorecard,
  type FindingStatus,
} from '../db/queries/index.js';
import type { AppDb } from '../db/index.js';
import { getCurrentUserEmail } from '../lib/user.js';

/**
 * OLTP business routes for the Service Delivery Intelligence cockpit —
 * the findings queue, the client scorecard panel, and finding detail.
 * Drives the Operations/Findings page.
 */

const VALID_STATUS = ['open', 'in_remediation', 'concluded'] as const;

function strParam(v: unknown): string | undefined {
  return typeof v === 'string' && v.length > 0 ? v : undefined;
}

function parseStatus(v: unknown): FindingStatus | undefined {
  const s = strParam(v);
  return s && (VALID_STATUS as readonly string[]).includes(s)
    ? (s as FindingStatus)
    : undefined;
}

type Deps = { db: AppDb };

export function registerFindingsRoutes(app: Application, deps: Deps): void {
  const { db } = deps;

  // --- GET /api/findings (list, ranked) ----------------------------------
  app.get('/api/findings', async (req, res) => {
    const rows = await listFindings(db, {
      status: parseStatus(req.query.status),
      client: strParam(req.query.client),
    });
    res.json(rows);
  });

  // --- GET /api/investigations (findings someone has picked up) ----------
  app.get('/api/investigations', async (req, res) => {
    res.json(await listInvestigations(db, getCurrentUserEmail(req)));
  });

  // --- GET /api/findings/summary (KPI tiles) -----------------------------
  app.get('/api/findings/summary', async (_req, res) => {
    res.json(await findingsSummary(db));
  });

  // --- GET /api/scorecard (client scorecard panel) -----------------------
  app.get('/api/scorecard', async (_req, res) => {
    res.json(await listScorecard(db));
  });

  // --- GET /api/benchmark?focus=&clients=a,b&verticals=x,y ---------------
  // Median KPIs over the union of selected clients + clients in selected
  // verticals (focus excluded). No selection → whole portfolio.
  app.get('/api/benchmark', async (req, res) => {
    const list = (v: unknown) =>
      (strParam(v) ?? '')
        .split('|')
        .map((s) => s.trim())
        .filter(Boolean)
        .slice(0, 200);
    res.json(
      await computeBenchmark(db, {
        focus: strParam(req.query.focus) ?? null,
        clients: list(req.query.clients),
        verticals: list(req.query.verticals),
      }),
    );
  });

  // --- GET /api/findings/:id (detail — paths + tasks + escalations) ------
  app.get('/api/findings/:id', async (req, res) => {
    const row = await getFinding(db, req.params.id);
    if (!row) {
      res.status(404).json({ error: 'not found' });
      return;
    }
    // Prepared-but-not-approved escalations / briefings in this user's chats.
    let drafts: Awaited<ReturnType<typeof listActionDrafts>> = [];
    try {
      drafts = await listActionDrafts(db, req.params.id, getCurrentUserEmail(req));
    } catch (e) {
      console.warn('[findings] drafts lookup failed', (e as Error).message);
    }
    res.json({ ...row, drafts });
  });

  // --- POST /api/findings/:id/paths/:pathId/approve ------------------------
  // Per-action Approve on the Remediation tab: a direct, deterministic write
  // (no LLM) — one remediation task for that recommended action, finding →
  // in_remediation, decision-log entry. Idempotent per path.
  app.post('/api/findings/:id/paths/:pathId/approve', async (req, res) => {
    const row = await getFinding(db, req.params.id);
    if (!row) {
      res.status(404).json({ error: 'not found' });
      return;
    }
    const path = row.paths.find((p) => p.pathId === req.params.pathId);
    if (!path) {
      res.status(404).json({ error: 'recommended action not found on this finding' });
      return;
    }
    if (row.tasks.some((t) => t.pathId === path.pathId)) {
      res.json({ findingId: row.findingId, tasksCreated: 0, alreadyApproved: true });
      return;
    }
    try {
      const result = await commitRemediation(db, {
        findingId: row.findingId,
        selectedPaths: [path.pathId],
        escalation: null,
        briefingBody: null,
        briefingClient: null,
        decisionNote: `Approved recommended action "${path.title}" from the Remediation tab.`,
        userEmail: getCurrentUserEmail(req),
      });
      res.json(result);
    } catch (e) {
      console.error('[findings] approve action failed', (e as Error).message);
      res.status(500).json({ error: 'approve failed' });
    }
  });

  // --- GET /api/tasks (all remediation tasks — Investigations → Tasks) ----
  app.get('/api/tasks', async (_req, res) => {
    res.json(await listAllTasks(db));
  });

  // --- PATCH /api/tasks/:id { status?, owner? } -------------------------
  app.patch('/api/tasks/:id', express.json(), async (req, res) => {
    const status = req.body?.status as string | undefined;
    const owner = req.body?.owner as string | undefined;
    if (status && !['created', 'in_progress', 'done'].includes(status)) {
      res.status(400).json({ error: 'bad status' });
      return;
    }
    if (owner != null && (typeof owner !== 'string' || owner.length > 120)) {
      res.status(400).json({ error: 'bad owner' });
      return;
    }
    try {
      const ok = await updateTask(db, {
        id: req.params.id,
        status: status as 'created' | 'in_progress' | 'done' | undefined,
        owner,
        userEmail: getCurrentUserEmail(req),
      });
      if (!ok) {
        res.status(404).json({ error: 'not found' });
        return;
      }
      res.json({ ok: true });
    } catch (e) {
      console.error('[tasks] update failed', (e as Error).message);
      res.status(500).json({ error: 'update failed' });
    }
  });
}
