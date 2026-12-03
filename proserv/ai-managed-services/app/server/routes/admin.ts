import express, { type Application } from 'express';
import { sql } from 'drizzle-orm';
import { syncFromDelta, wipeMirroredTables } from '../db/sync.js';
import {
  APP_MODE, LIVE_JOB_ID, SCENARIOS, getRun, isTerminal, listRuns, reconcileNow, triggerLiveJob,
} from '../lib/live.js';
import type { AppDb } from '../db/index.js';

/**
 * Demo-only admin routes.
 *   POST /api/admin/reset  wipes the app-owned tables and re-syncs the mirror
 *                          from Delta — click it between demos to start clean.
 *   GET  /api/admin/state  the zero-state check: counts of everything a demo
 *                          writes, and whether they match the clean slate
 *                          (every finding open with an empty decision log, no
 *                          tasks / escalations / chats / reports).
 * Live-only (APP_MODE=live):
 *   GET  /api/mode                 { mode, scanTs, syncedAt, jobConfigured, scenarios }
 *   POST /api/admin/rescan-sync    reconcile gold → Lakebase now (state preserved)
 *   POST /api/admin/advance        { scenario } → run the live job (one day); returns runId
 *   POST /api/admin/reset-live     run the job in seed mode (back to day 0)
 *   GET  /api/admin/runs/:id       run progress; on success the app reconciles
 *                                  (reset-live wipes app state first)
 *   GET  /api/admin/scan-history   recent job runs + per-scan finding events
 * See specifications/13-state-and-modes.md.
 */

type DataConfig = Parameters<typeof syncFromDelta>[1];

export type DemoStateCheck = {
  findings: number;
  findingsOpen: number;
  findingsNotOpen: number;
  findingsBriefingReady: number;
  decisionLogEntries: number;
  remediationPaths: number;
  remediationTasks: number;
  escalations: number;
  conversations: number;
  messages: number;
  reports: number;
  scorecardRows: number;
  /** True when the app is in the predictable post-reset state. */
  isZero: boolean;
  /** Human-readable reasons when isZero is false. */
  issues: string[];
};

async function count(db: AppDb, q: ReturnType<typeof sql>): Promise<number> {
  const r = (await db.execute(q)) as unknown as { rows?: Array<{ n: unknown }> } | Array<{ n: unknown }>;
  const rows = Array.isArray(r) ? r : (r.rows ?? []);
  return Number(rows[0]?.n ?? 0);
}

export async function demoStateCheck(db: AppDb): Promise<DemoStateCheck> {
  const [
    findings, findingsOpen, findingsBriefingReady, decisionLogEntries,
    remediationPaths, remediationTasks, escalations, briefings, conversations, messages, reports, scorecardRows,
  ] = await Promise.all([
    count(db, sql`SELECT COUNT(*) AS n FROM app.findings`),
    count(db, sql`SELECT COUNT(*) AS n FROM app.findings WHERE status = 'open'`),
    count(db, sql`SELECT COUNT(*) AS n FROM app.findings WHERE briefing_ready`),
    count(db, sql`SELECT COALESCE(SUM(jsonb_array_length(COALESCE(decision_log, '[]'::jsonb))), 0) AS n FROM app.findings`),
    count(db, sql`SELECT COUNT(*) AS n FROM app.remediation_paths`),
    count(db, sql`SELECT COUNT(*) AS n FROM app.remediation_tasks`),
    count(db, sql`SELECT COUNT(*) AS n FROM app.escalations`),
    count(db, sql`SELECT COUNT(*) AS n FROM app.customer_briefings`),
    count(db, sql`SELECT COUNT(*) AS n FROM app.conversations`),
    count(db, sql`SELECT COUNT(*) AS n FROM app.messages`),
    count(db, sql`SELECT COUNT(*) AS n FROM app.reports`),
    count(db, sql`SELECT COUNT(*) AS n FROM app.client_scorecard`),
  ]);
  const findingsNotOpen = findings - findingsOpen;
  const issues: string[] = [];
  if (findings === 0) issues.push('No findings mirrored from Delta');
  if (scorecardRows === 0) issues.push('No scorecard rows mirrored from Delta');
  if (findingsNotOpen > 0) issues.push(`${findingsNotOpen} finding(s) not open`);
  if (findingsBriefingReady > 0) issues.push(`${findingsBriefingReady} finding(s) marked briefing-ready`);
  if (decisionLogEntries > 0) issues.push(`${decisionLogEntries} decision-log entr${decisionLogEntries === 1 ? 'y' : 'ies'}`);
  if (remediationTasks > 0) issues.push(`${remediationTasks} remediation task(s)`);
  if (escalations > 0) issues.push(`${escalations} escalation(s)`);
  if (briefings > 0) issues.push(`${briefings} customer briefing(s)`);
  if (conversations > 0) issues.push(`${conversations} chat conversation(s)`);
  if (reports > 0) issues.push(`${reports} saved report(s)`);
  return {
    findings, findingsOpen, findingsNotOpen, findingsBriefingReady, decisionLogEntries,
    remediationPaths, remediationTasks, escalations, conversations, messages, reports, scorecardRows,
    isZero: issues.length === 0,
    issues,
  };
}

export function registerAdminRoutes(
  app: Application,
  deps: { db: AppDb; data: DataConfig | undefined },
): void {
  const { db, data } = deps;
  app.post('/api/admin/reset', async (_req, res) => {
    await wipeMirroredTables(db);
    if (data) {
      await syncFromDelta(db, data, { forceIfAnyEmpty: true });
    }
    res.json({ ok: true, state: await demoStateCheck(db) });
  });
  app.get('/api/mode', async (_req, res) => {
    try {
      const r = await db.execute(sql`SELECT scan_ts, synced_at FROM app.sync_state WHERE id = 1`).catch(() => ({ rows: [] }));
      const row = (r.rows[0] ?? {}) as { scan_ts?: string | Date | null; synced_at?: string | Date | null };
      res.json({
        mode: APP_MODE,
        scanTs: row.scan_ts ? new Date(row.scan_ts).toISOString() : null,
        syncedAt: row.synced_at ? new Date(row.synced_at).toISOString() : null,
        jobConfigured: !!LIVE_JOB_ID,
        // demo mode exposes nothing live-specific
        scenarios: APP_MODE === 'live' ? SCENARIOS : [],
      });
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });

  if (APP_MODE === 'live') {
    // runId → post-run action already applied (so polling the run is idempotent).
    const applied = new Map<number, unknown>();
    const liveOnly = (fn: (req: import('express').Request, res: import('express').Response) => Promise<void>) =>
      async (req: import('express').Request, res: import('express').Response) => {
        try { await fn(req, res); } catch (e) { res.status(500).json({ error: (e as Error).message }); }
      };
    app.post('/api/admin/rescan-sync', liveOnly(async (_req, res) => {
      if (!data) { res.status(400).json({ error: 'no data config' }); return; }
      res.json({ ok: true, result: await reconcileNow(db, data) });
    }));
    app.post('/api/admin/advance', express.json(), liveOnly(async (req, res) => {
      const scenario = String((req.body as { scenario?: string } | undefined)?.scenario ?? 'keep');
      if (!SCENARIOS.some((s) => s.id === scenario)) { res.status(400).json({ error: `unknown scenario ${scenario}` }); return; }
      res.json({ runId: await triggerLiveJob('advance', scenario) });
    }));
    app.post('/api/admin/reset-live', liveOnly(async (_req, res) => {
      res.json({ runId: await triggerLiveJob('seed', 'none') });
    }));
    app.get('/api/admin/runs/:id', liveOnly(async (req, res) => {
      const id = Number(req.params.id);
      const run = await getRun(id);
      let sync: unknown = applied.get(id) ?? null;
      if (isTerminal(run) && run.result === 'SUCCESS' && data && !applied.has(id)) {
        applied.set(id, 'pending');
        if (run.mode === 'seed') {
          await wipeMirroredTables(db);
          sync = await reconcileNow(db, data, { forceIfAnyEmpty: true });
        } else {
          sync = await reconcileNow(db, data);
        }
        applied.set(id, sync);
      }
      res.json({ run, sync });
    }));
    app.get('/api/admin/scan-history', liveOnly(async (_req, res) => {
      const ev = await db.execute(sql`
        SELECT scan_ts, event, COUNT(*)::int AS n,
               jsonb_agg(jsonb_build_object('findingId', finding_id, 'reason', reason) ORDER BY finding_id) AS items
        FROM app.finding_events GROUP BY scan_ts, event ORDER BY scan_ts DESC, event LIMIT 200`);
      const scans = new Map<string, { scanTs: string; counts: Record<string, number>; items: Array<{ findingId: string; event: string; reason: string | null }> }>();
      for (const r of ev.rows as Array<{ scan_ts: string | Date; event: string; n: number; items: Array<{ findingId: string; reason: string | null }> }>) {
        const k = new Date(r.scan_ts).toISOString();
        const s = scans.get(k) ?? { scanTs: k, counts: {}, items: [] };
        s.counts[r.event] = r.n;
        s.items.push(...r.items.map((i) => ({ ...i, event: r.event })));
        scans.set(k, s);
      }
      const runs = await listRuns(10).catch(() => []);
      res.json({ scans: [...scans.values()], runs });
    }));
  }

  // Diagnostic: which OAuth scopes does the caller's forwarded (OBO) token
  // actually carry? Returns ONLY non-sensitive JWT claims (scope list, audience,
  // expiry) — never the token. Used to debug "required scopes: model-serving".
  app.get('/api/admin/token-scopes', (req, res) => {
    const tok = req.headers['x-forwarded-access-token'];
    if (typeof tok !== 'string' || !tok) {
      res.json({ forwardedToken: false });
      return;
    }
    const parts = tok.split('.');
    if (parts.length !== 3) {
      res.json({ forwardedToken: true, jwt: false });
      return;
    }
    try {
      const claims = JSON.parse(Buffer.from(parts[1], 'base64url').toString('utf8')) as Record<string, unknown>;
      const raw = claims.scope ?? claims.scp ?? null;
      const scopes = Array.isArray(raw) ? raw : typeof raw === 'string' ? raw.split(/\s+/) : [];
      res.json({
        forwardedToken: true,
        jwt: true,
        scopes,
        hasModelServing: scopes.some((s) => s === 'model-serving' || s === 'serving.serving-endpoints' || s === 'all-apis'),
        aud: claims.aud ?? null,
        issuedAt: typeof claims.iat === 'number' ? new Date(claims.iat * 1000).toISOString() : null,
        expiresAt: typeof claims.exp === 'number' ? new Date(claims.exp * 1000).toISOString() : null,
      });
    } catch {
      res.json({ forwardedToken: true, jwt: true, decodeError: true });
    }
  });

  app.get('/api/admin/state', async (_req, res) => {
    try {
      res.json(await demoStateCheck(db));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
}
