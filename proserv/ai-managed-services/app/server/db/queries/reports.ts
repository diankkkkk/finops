import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';
import type { ReportPayload } from '../schema.js';

/**
 * Saved comparison reports — the Reports tab. A report is a self-contained
 * snapshot (the KPI figures + findings + note captured at generate time) so
 * the Delivery Manager can reopen, re-download, or re-share it later even
 * after the live scorecard moves on.
 */

export type ReportRow = {
  id: string;
  kind: string;
  title: string;
  focusClient: string;
  benchName: string;
  payload: ReportPayload;
  createdBy: string;
  createdAt: string;
  lastSharedAt: string | null;
  sharedTo: string | null;
};

function toRow(r: Record<string, unknown>): ReportRow {
  return {
    id: r.id as string,
    kind: (r.kind as string) ?? 'comparison',
    title: r.title as string,
    focusClient: r.focus_client as string,
    benchName: r.bench_name as string,
    payload:
      typeof r.payload === 'string'
        ? (JSON.parse(r.payload) as ReportPayload)
        : (r.payload as ReportPayload),
    createdBy: r.created_by as string,
    createdAt: String(r.created_at ?? ''),
    lastSharedAt: r.last_shared_at ? String(r.last_shared_at) : null,
    sharedTo: (r.shared_to as string | null) ?? null,
  };
}

export async function listReports(db: AppDb): Promise<ReportRow[]> {
  const res = await db.execute(sql`
    SELECT id, kind, title, focus_client, bench_name, payload,
           created_by, created_at, last_shared_at, shared_to
    FROM app.reports
    ORDER BY created_at DESC
    LIMIT 100
  `);
  return (res.rows as Array<Record<string, unknown>>).map(toRow);
}

export async function saveReport(
  db: AppDb,
  args: {
    kind?: string;
    title: string;
    focusClient: string;
    benchName: string;
    payload: ReportPayload;
    createdBy: string;
  },
): Promise<ReportRow> {
  const res = await db.execute(sql`
    INSERT INTO app.reports
      (kind, title, focus_client, bench_name, payload, created_by)
    VALUES
      (${args.kind ?? 'comparison'}, ${args.title}, ${args.focusClient},
       ${args.benchName}, ${JSON.stringify(args.payload)}::jsonb, ${args.createdBy})
    RETURNING id, kind, title, focus_client, bench_name, payload,
              created_by, created_at, last_shared_at, shared_to
  `);
  return toRow(res.rows[0] as Record<string, unknown>);
}

export async function markReportShared(
  db: AppDb,
  id: string,
  sharedTo: string,
): Promise<ReportRow | null> {
  const res = await db.execute(sql`
    UPDATE app.reports
    SET last_shared_at = now(), shared_to = ${sharedTo}
    WHERE id = ${id}
    RETURNING id, kind, title, focus_client, bench_name, payload,
              created_by, created_at, last_shared_at, shared_to
  `);
  const row = res.rows[0] as Record<string, unknown> | undefined;
  return row ? toRow(row) : null;
}
