/**
 * Fast, deterministic reads of the gold Delta tables for the agent.
 *
 * These are the SAME computed facts the UI renders (gold_vp_findings_facts,
 * gold_vp_finding_evidence, gold_insights, gold_sla_breach_window), read via
 * the SQL warehouse in one statement each — ~1-3s instead of the 30s+ of a
 * MAS → Genie round trip, and they can't disagree with what's on screen.
 */
import { execSql } from '../../db/sync.js';

const SAFE_ID = /^[A-Za-z0-9_-]{1,40}$/;

function fq(table: string): string {
  const cat = process.env.DEMO_CATALOG ?? '';
  const sch = process.env.DEMO_SCHEMA ?? '';
  if (!cat || !sch) throw new Error('DEMO_CATALOG / DEMO_SCHEMA not set');
  return `\`${cat}\`.\`${sch}\`.${table}`;
}

function wh(): string {
  const id = process.env.DATABRICKS_WAREHOUSE_ID;
  if (!id) throw new Error('DATABRICKS_WAREHOUSE_ID not set');
  return id;
}

const num = (v: unknown) =>
  v === null || v === undefined || v === '' || isNaN(Number(v)) ? v : Number(v);
const clean = (rows: Record<string, unknown>[]) =>
  rows.map((r) =>
    Object.fromEntries(
      Object.entries(r)
        .filter(([, v]) => v !== null && v !== undefined)
        .map(([k, v]) => [k, typeof v === 'string' && /^-?\d+(\.\d+)?$/.test(v) ? num(v) : v]),
    ),
  );

/** One VP finding (or all three when id omitted): facts + per-account evidence + on-screen copy. */
export async function getVpFinding(findingId?: string | null) {
  const id = findingId && SAFE_ID.test(findingId) ? findingId.toUpperCase() : null;
  const where = id ? `WHERE finding_id = '${id}'` : '';
  const [facts, evidence, copy] = await Promise.all([
    execSql<Record<string, unknown>>(wh(), `SELECT * FROM ${fq('gold_vp_findings_facts')} ${where} ORDER BY finding_id`),
    execSql<Record<string, unknown>>(wh(), `SELECT * FROM ${fq('gold_vp_finding_evidence')} ${where} ORDER BY finding_id`),
    execSql<Record<string, unknown>>(
      wh(),
      `SELECT subject AS finding_id, headline AS title, body AS summary FROM ${fq('gold_insights')}
       WHERE surface = 'vp_finding' ${id ? `AND subject = '${id}'` : ''} ORDER BY subject`,
    ),
  ]);
  if (id && facts.length === 0) return { error: `No VP finding ${id}. Valid ids: VPF-01..VPF-03.` };
  return {
    note: 'Computed gold facts — the same numbers the VP screen shows. Quote them; do not recompute.',
    findings: clean(facts).map((f) => ({
      ...f,
      on_screen: clean(copy).find((c) => c.finding_id === f.finding_id) ?? null,
      evidence_rows: clean(evidence)
        .filter((e) => e.finding_id === f.finding_id)
        .map(({ finding_id: _x, ...rest }) => rest),
    })),
  };
}

/** P2 breach-window facts for a list of clients (soonest breach first). */
export async function getBreachWindows(clients: string[]) {
  if (clients.length === 0) return [];
  const list = clients.map((c) => `'${c.replace(/'/g, "''")}'`).join(', ');
  const rows = await execSql<Record<string, unknown>>(
    wh(),
    `SELECT client_name, sla_priority, p2_incidents_30d, p2_breaches_30d, p2_attainment_pct, sla_target_pct,
            sla_critical_floor_pct, breach_window_days, breaches_remaining_before_floor
     FROM ${fq('gold_sla_breach_window')} WHERE client_name IN (${list})
     ORDER BY breach_window_days NULLS LAST, p2_attainment_pct`,
  );
  return clean(rows);
}

