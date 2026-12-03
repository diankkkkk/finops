import { z } from 'zod';
import { Application } from 'express';

interface AppKitWithLakebase {
  lakebase: {
    query(text: string, params?: unknown[]): Promise<{ rows: Record<string, unknown>[] }>;
  };
  server: { extend(fn: (app: Application) => void): void };
}

const SETUP_SQL = [
  `CREATE SCHEMA IF NOT EXISTS app`,
  `CREATE TABLE IF NOT EXISTS app.escalation_approvals (
     id SERIAL PRIMARY KEY,
     memo_id TEXT NOT NULL,
     role TEXT NOT NULL,
     approver TEXT NOT NULL,
     created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
   )`,
  `CREATE TABLE IF NOT EXISTS app.saved_experiments (
     id SERIAL PRIMARY KEY,
     run_id TEXT NOT NULL,
     universe TEXT,
     lookback_days INT,
     objective TEXT,
     nlp_signals BOOLEAN,
     sharpe DOUBLE PRECISION,
     turnover_pct DOUBLE PRECISION,
     note TEXT,
     saved_by TEXT,
     created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
   )`,
  `CREATE TABLE IF NOT EXISTS app.audit_log (
     id SERIAL PRIMARY KEY,
     context TEXT NOT NULL,
     actor TEXT NOT NULL,
     action TEXT NOT NULL,
     detail TEXT,
     source_ref TEXT,
     created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
   )`,
];

const ApproveBody = z.object({ role: z.enum(['maker', 'checker']), approver: z.string().min(1) });
const SaveExpBody = z.object({
  run_id: z.string().min(1),
  universe: z.string().optional(),
  lookback_days: z.number().optional(),
  objective: z.string().optional(),
  nlp_signals: z.boolean().optional(),
  sharpe: z.number().optional(),
  turnover_pct: z.number().optional(),
  note: z.string().optional(),
  saved_by: z.string().optional(),
});

function statusFrom(rows: Record<string, unknown>[]) {
  const roles = new Set(rows.map((r) => String(r.role)));
  if (roles.has('maker') && roles.has('checker')) return 'APPROVED';
  if (roles.has('maker')) return 'PENDING_CHECKER';
  return 'DRAFT';
}

export async function setupEscalationRoutes(appkit: AppKitWithLakebase) {
  try {
    for (const sql of SETUP_SQL) await appkit.lakebase.query(sql);
    console.log('[lakebase] app tables ready (escalation_approvals, saved_experiments, audit_log)');
  } catch (err) {
    console.warn('[lakebase] app-state setup failed:', (err as Error).message);
  }

  const logAudit = (context: string, actor: string, action: string, detail: string, sourceRef: string) =>
    appkit.lakebase
      .query(
        'INSERT INTO app.audit_log (context, actor, action, detail, source_ref) VALUES ($1,$2,$3,$4,$5)',
        [context, actor, action, detail, sourceRef],
      )
      .catch((e) => console.warn('[audit_log] insert failed:', (e as Error).message));

  appkit.server.extend((app) => {
    // ── Escalation maker-checker ──────────────────────────────────────────────
    app.get('/api/escalations/:memoId', async (req, res) => {
      try {
        const { rows } = await appkit.lakebase.query(
          'SELECT role, approver, created_at FROM app.escalation_approvals WHERE memo_id = $1 ORDER BY created_at',
          [req.params.memoId],
        );
        res.json({ memo_id: req.params.memoId, status: statusFrom(rows), approvals: rows });
      } catch (err) {
        res.status(500).json({ error: (err as Error).message });
      }
    });

    app.post('/api/escalations/:memoId/approve', async (req, res) => {
      const parsed = ApproveBody.safeParse(req.body);
      if (!parsed.success) {
        res.status(400).json({ error: 'role (maker|checker) and approver required' });
        return;
      }
      try {
        const { memoId } = req.params;
        const { role, approver } = parsed.data;
        const { rows: inserted } = await appkit.lakebase.query(
          `INSERT INTO app.escalation_approvals (memo_id, role, approver)
           SELECT $1, $2, $3
           WHERE NOT EXISTS (SELECT 1 FROM app.escalation_approvals WHERE memo_id = $1 AND role = $2)
           RETURNING id`,
          [memoId, role, approver],
        );
        if (inserted.length > 0) {
          await logAudit(memoId, approver, `${role}_approval`, `${role} approved escalation`, memoId);
        }
        const { rows } = await appkit.lakebase.query(
          'SELECT role, approver, created_at FROM app.escalation_approvals WHERE memo_id = $1 ORDER BY created_at',
          [memoId],
        );
        res.json({ memo_id: memoId, status: statusFrom(rows), approvals: rows });
      } catch (err) {
        res.status(500).json({ error: (err as Error).message });
      }
    });

    // ── Audit log (read) ──────────────────────────────────────────────────────
    app.get('/api/audit-log', async (req, res) => {
      try {
        const context = String(req.query.context ?? '');
        const { rows } = context
          ? await appkit.lakebase.query(
              'SELECT actor, action, detail, source_ref, created_at FROM app.audit_log WHERE context = $1 ORDER BY created_at',
              [context],
            )
          : await appkit.lakebase.query(
              'SELECT context, actor, action, detail, source_ref, created_at FROM app.audit_log ORDER BY created_at DESC LIMIT 50',
            );
        res.json(rows);
      } catch (err) {
        res.status(500).json({ error: (err as Error).message });
      }
    });

    // ── Saved experiments (S3 "Start from this config") ───────────────────────
    app.get('/api/saved-experiments', async (_req, res) => {
      try {
        const { rows } = await appkit.lakebase.query(
          'SELECT id, run_id, universe, lookback_days, objective, nlp_signals, sharpe, turnover_pct, note, saved_by, created_at FROM app.saved_experiments ORDER BY created_at DESC LIMIT 50',
        );
        res.json(rows);
      } catch (err) {
        res.status(500).json({ error: (err as Error).message });
      }
    });

    app.post('/api/saved-experiments', async (req, res) => {
      const parsed = SaveExpBody.safeParse(req.body);
      if (!parsed.success) {
        res.status(400).json({ error: 'run_id required' });
        return;
      }
      try {
        const e = parsed.data;
        await appkit.lakebase.query(
          `INSERT INTO app.saved_experiments
             (run_id, universe, lookback_days, objective, nlp_signals, sharpe, turnover_pct, note, saved_by)
           VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)`,
          [e.run_id, e.universe ?? null, e.lookback_days ?? null, e.objective ?? null,
           e.nlp_signals ?? null, e.sharpe ?? null, e.turnover_pct ?? null, e.note ?? null, e.saved_by ?? 'Quant Researcher'],
        );
        await logAudit('research_memory', e.saved_by ?? 'Quant Researcher', 'save_config', `Saved config ${e.run_id}`, e.run_id);
        const { rows } = await appkit.lakebase.query(
          'SELECT id, run_id, universe, lookback_days, objective, nlp_signals, sharpe, turnover_pct, note, saved_by, created_at FROM app.saved_experiments ORDER BY created_at DESC LIMIT 50',
        );
        res.json(rows);
      } catch (err) {
        res.status(500).json({ error: (err as Error).message });
      }
    });
  });
}
