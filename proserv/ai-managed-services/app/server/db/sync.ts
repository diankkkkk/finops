import { createHash } from 'node:crypto';
import { and, eq, inArray, notInArray, sql } from 'drizzle-orm';
import { getExecutionContext } from '@databricks/appkit';
import type { AppDb } from './index.js';
import { clientScorecard, findingEvents, findings, remediationPaths, type DecisionLogEntry } from './schema.js';

/**
 * One-shot Delta → Lakebase sync for the Service Delivery Intelligence cockpit.
 *
 * Pulls three small gold tables into the Lakebase OLTP mirror:
 *   - gold_client_scorecard  → app.client_scorecard   (one row per client)
 *   - gold_findings          → app.findings           (ranked findings)
 *   - gold_remediation_paths → app.remediation_paths  (ranked paths)
 *
 * The write-surface tables (remediation_tasks, escalations) start empty — the
 * agent's commit_remediation tool fills them on approval.
 *
 * STATE-PRESERVING RECONCILE (specifications/13-state-and-modes.md):
 * gold owns the DATA columns; Lakebase owns the STATE (status, decision_log,
 * briefing_ready, created_at, tasks, escalations). On boot we fingerprint the
 * three gold tables; if unchanged → skip. If changed → reconcile:
 *   - new finding            → insert as 'open'
 *   - existing finding       → refresh data columns, KEEP state
 *   - material change        → (severity changed OR a new affected client)
 *                              append a decision_log entry and re-open
 *                              ('in_remediation'/'concluded' → 'open')
 *   - finding gone from gold → left untouched (no auto-resolve)
 *   - remediation paths      → upserted; stale paths for a finding removed
 *   - client_scorecard       → pure mirror, replaced
 *
 * IDENTITY (live mode): a finding is matched on gold `finding_key`
 * (detector|subject), not on the display id. The Lakebase id is assigned once
 * (gold id if free, else gold id + '-' + short hash) and kept for the key's
 * lifetime; remediation paths are remapped to it. Every reconcile writes one
 * `finding_events` row per key for the scan (new | changed | unchanged |
 * absent) — absent findings are NOT resolved, only marked not-seen.
 * The ONLY destructive path is Reset demo (`wipeMirroredTables` then
 * `syncFromDelta(..., { forceIfAnyEmpty: true })`) → the predictable zero state.
 */

export type DataConfig = {
  catalog: string;
  schema: string;
  tables: {
    /** gold_client_scorecard — one row per client (current snapshot). */
    clientScorecard: string;
    /** gold_findings — the ranked briefing findings. */
    findings: string;
    /** gold_remediation_paths — ranked remediation paths per finding. */
    remediationPaths: string;
  };
};

export type SyncResult = {
  skipped: boolean;
  scanTs?: string;
  new?: number;
  refreshed?: number;
  reopened?: number;
  absent?: number;
};

export async function syncFromDelta(
  db: AppDb,
  cfg: DataConfig,
  opts: { forceIfAnyEmpty?: boolean } = {},
): Promise<SyncResult> {
  const exists = await db.execute(sql`SELECT COUNT(*)::int AS n FROM app.findings`);
  const n = (exists.rows[0] as { n: number } | undefined)?.n ?? 0;

  const warehouseId = process.env.DATABRICKS_WAREHOUSE_ID;
  if (!warehouseId) {
    console.warn('[sync] DATABRICKS_WAREHOUSE_ID not set — skipping Delta sync');
    return { skipped: true };
  }

  const fq0 = (name: keyof DataConfig['tables']) =>
    `${cfg.catalog}.${cfg.schema}.${cfg.tables[name]}`;

  // Freshness: fingerprint the three gold sources. If the pipeline re-ran and
  // changed them, the mirror is stale → re-sync (keeps chat history; clears the
  // mirror + its write-surface rows, which belong to the old data).
  await db.execute(sql`CREATE TABLE IF NOT EXISTS app.sync_state (
    id int PRIMARY KEY, fingerprint text NOT NULL, synced_at timestamptz NOT NULL DEFAULT now())`);
  // ALTER needs table ownership even with IF NOT EXISTS (42501 when the app SP
  // isn't the owner) → only issue it when the column is actually missing.
  const hasScanTs = await db.execute(sql`SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'app' AND table_name = 'sync_state' AND column_name = 'scan_ts'`);
  if (!(hasScanTs as unknown as { rows: unknown[] }).rows.length) {
    await db.execute(sql`ALTER TABLE app.sync_state ADD COLUMN IF NOT EXISTS scan_ts timestamptz`);
  }
  const agg = (t: string) =>
    `(SELECT to_json(sort_array(collect_list(to_json(struct(*))))) FROM ${t})`;
  const [fpRow] = await execSql<{ fp: string }>(
    warehouseId,
    `SELECT md5(concat_ws('|', ${agg(fq0('clientScorecard'))}, ${agg(fq0('findings'))}, ${agg(fq0('remediationPaths'))})) AS fp`,
  );
  const fingerprint = fpRow?.fp ?? '';
  const prev = await db.execute(sql`SELECT fingerprint FROM app.sync_state WHERE id = 1`);
  const prevFp = (prev.rows[0] as { fingerprint: string } | undefined)?.fingerprint ?? null;

  if (n > 0 && !opts.forceIfAnyEmpty && prevFp === fingerprint) return { skipped: true };
  if (n > 0) {
    console.log(`[sync] gold tables changed since last sync (${prevFp ?? 'never stamped'} → ${fingerprint}) — reconciling (state preserved)`);
  }

  console.log('[sync] Starting Delta → Lakebase sync…');
  const t0 = Date.now();

  const fq = (name: keyof DataConfig['tables']) =>
    `${cfg.catalog}.${cfg.schema}.${cfg.tables[name]}`;

  const [scorecardRows, findingRows, pathRows] = await Promise.all([
    execSql<{
      client_name: string;
      practice: string | null;
      tier: number | string;
      region: string;
      is_affected: boolean | string;
      sla_attainment_pct: number | string | null;
      open_backlog: number | string | null;
      fcr_pct: number | string | null;
      avg_csat: number | string | null;
      cost_to_serve_usd: number | string | null;
      cost_per_ticket_usd: number | string | null;
      incidents_30d: number | string | null;
      backlog_trend_now: number | string | null;
      backlog_trend_base: number | string | null;
      backlog_trend_weeks: number | string | null;
      handoffs_per_incident: number | string | null;
      dwell_hours: number | string | null;
      credits_exposed_usd: number | string | null;
      sla_target_pct: number | string | null;
      fcr_target_pct: number | string | null;
      dwell_target_hours: number | string | null;
      margin_target_pct: number | string | null;
      arr_usd: number | string | null;
      renewal_in_days: number | string | null;
      msa_id: string | null;
      change_window_rule: string | null;
      named_resource_clause: boolean | string | null;
      manager_name: string | null;
      manager_email: string | null;
      health_status: string;
      breach_window_days: number | string | null;
    }>(
      warehouseId,
      `SELECT client_name, practice, tier, region, is_affected, sla_attainment_pct,
              open_backlog, fcr_pct, avg_csat, cost_to_serve_usd,
              handoffs_per_incident, dwell_hours, credits_exposed_usd,
              sla_target_pct, fcr_target_pct, dwell_target_hours, margin_target_pct,
              arr_usd, renewal_in_days, msa_id, change_window_rule,
              named_resource_clause, manager_name, manager_email,
              health_status, breach_window_days,
              cost_per_ticket_usd, incidents_30d, backlog_trend_now, backlog_trend_base, backlog_trend_weeks
       FROM ${fq('clientScorecard')}`,
    ),
    execSql<{
      finding_id: string;
      finding_key: string | null;
      title: string;
      severity: string;
      status: string;
      domain: string;
      clients_affected: string | null;
      summary: string;
      recommended_action: string | null;
      credits_exposed_usd: number | string | null;
      handoffs_per_incident: number | string | null;
      cohort_norm: number | string | null;
      fcr_delta: number | string | null;
      breach_window_days: number | string | null;
      escalating_weeks: number | string | null;
      expected_impact: string | null;
      created_at: string | null;
      mistriage_pct: number | string | null;
      handoff_growth_from_mistriage_pct: number | string | null;
      top_categories: string | null;
      benchmark_client: string | null;
      benchmark_hpi: number | string | null;
      benchmark_intake_design: string | null;
      breach_client: string | null;
      volume_change_pct: number | string | null;
      routing_not_demand: boolean | string | null;
      comparable_clients: number | string | null;
    }>(
      warehouseId,
      `SELECT finding_id, finding_key, title, severity, status, domain, clients_affected,
              summary, recommended_action, credits_exposed_usd, handoffs_per_incident,
              cohort_norm, fcr_delta, breach_window_days, escalating_weeks,
              expected_impact, created_at,
              mistriage_pct, handoff_growth_from_mistriage_pct, top_categories,
              benchmark_client, benchmark_hpi, benchmark_intake_design, breach_client,
              volume_change_pct, routing_not_demand, comparable_clients
       FROM ${fq('findings')}`,
    ),
    execSql<{
      path_id: string;
      finding_id: string;
      title: string;
      recommendation: string;
      confidence: number | string | null;
      expected_impact: string | null;
      effort: string | null;
      addresses_root_cause: string | null;
      msa_constraint: string | null;
    }>(
      warehouseId,
      `SELECT path_id, finding_id, title, recommendation, confidence,
              expected_impact, effort, addresses_root_cause, msa_constraint
       FROM ${fq('remediationPaths')}`,
    ),
  ]);
  console.log(`[sync]   queries done (${((Date.now() - t0) / 1000).toFixed(1)}s) — inserting…`);

  const num = (v: number | string | null | undefined): number | null =>
    v === null || v === undefined ? null : Number(v);
  const asBool = (v: boolean | string | null): boolean =>
    v === true || v === 'true' || v === 't' || v === '1';

  // Scan clock = gold created_at (the pipeline stamps findings with as_of_ts).
  const scanTsStr = findingRows.map((r) => r.created_at).filter(Boolean).sort().pop() ?? null;
  const scanTs = scanTsStr ? new Date(scanTsStr) : new Date();
  const keyOf = (r: { finding_key: string | null; finding_id: string }) => r.finding_key || `id|${r.finding_id}`;

  // Current state, so we can preserve it and detect material changes.
  const rows0 = await db.select({
    findingId: findings.findingId,
    findingKey: findings.findingKey,
    severity: findings.severity,
    status: findings.status,
    clientsAffected: findings.clientsAffected,
    decisionLog: findings.decisionLog,
  }).from(findings);
  // Backfill: rows synced before finding_key existed adopt the key of the gold
  // row with the same display id (demo upgrade path — same 3 ids, same keys).
  const goldKeyById = new Map(findingRows.map((r) => [r.finding_id, keyOf(r)]));
  for (const r of rows0) {
    if (!r.findingKey && goldKeyById.has(r.findingId)) {
      r.findingKey = goldKeyById.get(r.findingId)!;
      await db.update(findings).set({ findingKey: r.findingKey }).where(eq(findings.findingId, r.findingId));
    }
  }
  const existing = new Map(rows0.filter((r) => r.findingKey).map((r) => [r.findingKey!, r]));
  // Gold display id → Lakebase id (stable per key).
  const usedIds = new Set(rows0.map((r) => r.findingId));
  const idMap = new Map<string, string>();
  for (const r of findingRows) {
    const k = keyOf(r);
    let id = existing.get(k)?.findingId;
    if (!id) {
      id = usedIds.has(r.finding_id)
        ? `${r.finding_id}-${createHash('sha256').update(k).digest('hex').slice(0, 6).toUpperCase()}`
        : r.finding_id;
      usedIds.add(id);
    }
    idMap.set(r.finding_id, id);
  }
  const events: Array<typeof findingEvents.$inferInsert> = [];
  let nNew = 0, nUpdated = 0, nReopened = 0;

  // Upsert findings FIRST — remediation_paths FK into it.
  if (findingRows.length) {
    const values = findingRows.map((r) => ({
          findingId: idMap.get(r.finding_id)!,
          findingKey: keyOf(r),
          lastSeenAt: scanTs,
          title: r.title,
          // Pass gold severity through. LOW stays LOW (a weakened problem is
          // not a benchmark pattern); only unknown values map to 'pattern'.
          severity: (['HIGH', 'MEDIUM', 'LOW', 'pattern'].includes(r.severity)
            ? r.severity
            : 'pattern') as 'HIGH' | 'MEDIUM' | 'LOW' | 'pattern',
          // Always sync in the pristine (pre-agent) state so a reset returns
          // the demo to "open".
          status: 'open' as const,
          domain: r.domain,
          clientsAffected: splitClients(r.clients_affected),
          summary: r.summary,
          recommendedAction: r.recommended_action,
          creditsExposedUsd: num(r.credits_exposed_usd) ?? 0,
          handoffsPerIncident: num(r.handoffs_per_incident),
          cohortNorm: num(r.cohort_norm),
          fcrDelta: num(r.fcr_delta),
          breachWindowDays: num(r.breach_window_days),
          escalatingWeeks: num(r.escalating_weeks) ?? 0,
          expectedImpact: r.expected_impact,
          rootCause: {
            mistriagePct: num(r.mistriage_pct),
            handoffGrowthFromMistriagePct: num(r.handoff_growth_from_mistriage_pct),
            topCategories: r.top_categories,
            benchmarkClient: r.benchmark_client,
            benchmarkHpi: num(r.benchmark_hpi),
            benchmarkIntakeDesign: r.benchmark_intake_design,
            breachClient: r.breach_client,
            volumeChangePct: num(r.volume_change_pct),
            routingNotDemand:
              r.routing_not_demand === null || r.routing_not_demand === undefined
                ? null
                : asBool(r.routing_not_demand),
            comparableClients: num(r.comparable_clients),
          },
          briefingReady: false,
          decisionLog: [] as DecisionLogEntry[],
          ...(r.created_at ? { createdAt: new Date(r.created_at) } : {}),
        }));
    await db.transaction(async (tx) => {
      for (const v of values) {
        const prev = existing.get(v.findingKey);
        if (!prev) {
          await tx.insert(findings).values(v);
          events.push({ scanTs, findingKey: v.findingKey, findingId: v.findingId, event: 'new', reason: null });
          nNew++;
          continue;
        }
        // Data columns only — status / decision_log / briefing_ready / created_at stay.
        const { findingId, status: _s, briefingReady: _b, decisionLog: _d, createdAt: _c, ...data } = v as typeof v & { createdAt?: Date };
        void _s; void _b; void _d; void _c;
        const reasons: string[] = [];
        if (prev.severity !== v.severity) reasons.push(`severity ${prev.severity} → ${v.severity}`);
        const added = v.clientsAffected.filter((c) => !prev.clientsAffected.includes(c));
        if (added.length) reasons.push(`new affected client${added.length > 1 ? 's' : ''}: ${added.join(', ')}`);
        if (reasons.length) {
          const entry: DecisionLogEntry = {
            at: new Date().toISOString(),
            by: 'portfolio scan',
            action: prev.status === 'open' ? 'Finding changed' : 'Re-opened by data change',
            notes: reasons.join('; '),
          };
          await tx.update(findings)
            .set({ ...data, status: 'open', decisionLog: [...prev.decisionLog, entry] })
            .where(eq(findings.findingId, findingId));
          if (prev.status !== 'open') nReopened++;
          events.push({ scanTs, findingKey: v.findingKey, findingId, event: 'changed', reason: reasons.join('; ') });
        } else {
          // Clients dropping out is an improvement → refresh + mark changed, but
          // never re-open and never touch status / decision log.
          const removed = prev.clientsAffected.filter((c) => !v.clientsAffected.includes(c));
          await tx.update(findings).set(data).where(eq(findings.findingId, findingId));
          events.push(removed.length
            ? { scanTs, findingKey: v.findingKey, findingId, event: 'changed', reason: `no longer affected: ${removed.join(', ')}` }
            : { scanTs, findingKey: v.findingKey, findingId, event: 'unchanged', reason: null });
        }
        nUpdated++;
      }
    });
  }
  // Keys gold no longer emits: NOT resolved (human decision) — only marked not-seen.
  const goldKeys = new Set(findingRows.map(keyOf));
  for (const [k, r] of existing) {
    if (!goldKeys.has(k)) events.push({ scanTs, findingKey: k, findingId: r.findingId, event: 'absent', reason: 'not emitted by the latest scan' });
  }
  if (events.length) {
    // First observation of a key within a scan wins (a re-run of the same day is a no-op).
    await db.insert(findingEvents).values(events).onConflictDoNothing();
  }
  const nAbsent = events.filter((e) => e.event === 'absent').length;
  console.log(`[sync]   findings: ${findingRows.length} (new ${nNew}, refreshed ${nUpdated}, re-opened ${nReopened}, not seen ${nAbsent})`);

  // Remap gold path ids onto the Lakebase finding id ('PATH-02-X' → 'PATH-02-1A2B3C-X').
  const mapPath = (r: { path_id: string; finding_id: string }) => {
    const lb = idMap.get(r.finding_id) ?? r.finding_id;
    if (lb === r.finding_id) return { pathId: r.path_id, findingId: lb };
    const gp = `PATH-${r.finding_id.slice(4)}`, lp = `PATH-${lb.slice(4)}`;
    return { pathId: r.path_id.startsWith(gp) ? lp + r.path_id.slice(gp.length) : `${r.path_id}@${lb}`, findingId: lb };
  };

  if (pathRows.length) {
    await db
      .insert(remediationPaths)
      .values(
        pathRows.map((r) => ({
          ...mapPath(r),
          title: r.title,
          recommendation: r.recommendation,
          confidence: num(r.confidence) ?? 0,
          expectedImpact: r.expected_impact,
          effort: r.effort,
          addressesRootCause: r.addresses_root_cause,
          msaConstraint: r.msa_constraint,
        })),
      )
      .onConflictDoUpdate({
        target: remediationPaths.pathId,
        set: {
          findingId: sql`excluded.finding_id`,
          title: sql`excluded.title`,
          recommendation: sql`excluded.recommendation`,
          confidence: sql`excluded.confidence`,
          expectedImpact: sql`excluded.expected_impact`,
          effort: sql`excluded.effort`,
          addressesRootCause: sql`excluded.addresses_root_cause`,
          msaConstraint: sql`excluded.msa_constraint`,
        },
      });
    // Prune paths gold no longer proposes for a finding it still emits.
    const goldFindingIds = [...new Set(findingRows.map((r) => idMap.get(r.finding_id)!))];
    const keep = pathRows.map((r) => mapPath(r).pathId);
    await db.delete(remediationPaths).where(
      and(inArray(remediationPaths.findingId, goldFindingIds), notInArray(remediationPaths.pathId, keep)),
    );
  }
  console.log(`[sync]   remediation_paths: ${pathRows.length}`);

  if (scorecardRows.length) {
    // Pure mirror (no app-owned state) — replace it wholesale.
    await db.delete(clientScorecard);
    await db
      .insert(clientScorecard)
      .values(
        scorecardRows.map((r) => ({
          clientName: r.client_name,
          practice: r.practice,
          tier: num(r.tier) ?? 0,
          region: r.region,
          isAffected: asBool(r.is_affected),
          slaAttainmentPct: num(r.sla_attainment_pct),
          openBacklog: num(r.open_backlog),
          fcrPct: num(r.fcr_pct),
          avgCsat: num(r.avg_csat),
          costToServeUsd: num(r.cost_to_serve_usd),
          costPerTicketUsd: num(r.cost_per_ticket_usd),
          incidents30d: num(r.incidents_30d),
          backlogTrendNow: num(r.backlog_trend_now),
          backlogTrendBase: num(r.backlog_trend_base),
          backlogTrendWeeks: num(r.backlog_trend_weeks),
          handoffsPerIncident: num(r.handoffs_per_incident),
          dwellHours: num(r.dwell_hours),
          creditsExposedUsd: num(r.credits_exposed_usd),
          slaTargetPct: num(r.sla_target_pct),
          fcrTargetPct: num(r.fcr_target_pct),
          dwellTargetHours: num(r.dwell_target_hours),
          marginTargetPct: num(r.margin_target_pct),
          arrUsd: num(r.arr_usd),
          renewalInDays: num(r.renewal_in_days),
          msaId: r.msa_id,
          changeWindowRule: r.change_window_rule,
          namedResourceClause: r.named_resource_clause == null ? null : asBool(r.named_resource_clause),
          // eslint-disable-next-line @typescript-eslint/no-unnecessary-type-assertion
          // Contract: gold_client_scorecard.health_status is one of these four
          // (validated in validate.sql). An unknown value is a pipeline bug —
          // fail the sync rather than invent a status.
          healthStatus: (() => {
            if (!['healthy', 'watch', 'at_risk', 'benchmark'].includes(r.health_status))
              throw new Error(`sync: unknown health_status '${r.health_status}' for ${r.client_name}`);
            return r.health_status as 'healthy' | 'watch' | 'at_risk' | 'benchmark';
          })(),
          breachWindowDays: num(r.breach_window_days),
        })),
      )
      .onConflictDoNothing();
  }
  console.log(`[sync]   client_scorecard: ${scorecardRows.length}`);

  await db.execute(sql`INSERT INTO app.sync_state (id, fingerprint, synced_at, scan_ts) VALUES (1, ${fingerprint}, now(), ${scanTs.toISOString()})
    ON CONFLICT (id) DO UPDATE SET fingerprint = EXCLUDED.fingerprint, synced_at = now(), scan_ts = EXCLUDED.scan_ts`);
  const dt = ((Date.now() - t0) / 1000).toFixed(1);
  console.log(`[sync] Done in ${dt}s`);
  return { skipped: false, scanTs: scanTs.toISOString(), new: nNew, refreshed: nUpdated, reopened: nReopened, absent: nAbsent };
}

/** gold_findings.clients_affected is a comma-separated string in Delta. */
function splitClients(v: string | null): string[] {
  if (!v) return [];
  return v
    .split(',')
    .map((s) => s.trim())
    .filter((s) => s.length > 0);
}

export async function wipeMirroredTables(db: AppDb): Promise<void> {
  await db.transaction(async (tx) => {
    await tx.execute(sql`TRUNCATE TABLE app.feedback RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.messages RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.conversations RESTART IDENTITY CASCADE`);
    // Saved comparison reports are demo-created state too.
    await tx.execute(sql`TRUNCATE TABLE app.reports RESTART IDENTITY CASCADE`);
    // Write-surface + mirror tables. CASCADE handles the FK fan-out from
    // findings → paths/tasks/escalations.
    await tx.execute(sql`TRUNCATE TABLE app.finding_events RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.remediation_tasks RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.escalations RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.customer_briefings RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.client_action_drafts`);
    await tx.execute(sql`TRUNCATE TABLE app.remediation_paths RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.findings RESTART IDENTITY CASCADE`);
    await tx.execute(sql`TRUNCATE TABLE app.client_scorecard RESTART IDENTITY CASCADE`);
  });
}

export async function execSql<T>(
  warehouseId: string,
  statement: string,
): Promise<T[]> {
  const { client } = getExecutionContext();
  type StmtResp = {
    statement_id: string;
    status: { state: string; error?: { message: string } };
    manifest?: {
      schema: { columns: Array<{ name: string }> };
      chunks?: Array<{ chunk_index: number; row_count: number }>;
    };
    result?: {
      chunk_index: number;
      row_count: number;
      data_array?: Array<Array<unknown>>;
      next_chunk_index?: number;
    };
  };

  const initial = (await client.apiClient.request({
    method: 'POST',
    path: '/api/2.0/sql/statements',
    payload: {
      statement,
      warehouse_id: warehouseId,
      wait_timeout: '50s',
      on_wait_timeout: 'CONTINUE',
      disposition: 'INLINE',
      format: 'JSON_ARRAY',
    },
    headers: new Headers(),
    raw: false,
    query: {},
  })) as StmtResp;

  const POLL_DEADLINE_MS = 10 * 60 * 1000;
  const startedAt = Date.now();

  let cur = initial;
  while (
    cur.status.state !== 'SUCCEEDED' &&
    cur.status.state !== 'FAILED' &&
    cur.status.state !== 'CANCELED'
  ) {
    if (Date.now() - startedAt > POLL_DEADLINE_MS) {
      throw new Error(
        `[sync] SQL still ${cur.status.state} after 10 minutes — aborting (statement_id=${cur.statement_id})`,
      );
    }
    await new Promise((r) => setTimeout(r, 1000));
    cur = (await client.apiClient.request({
      method: 'GET',
      path: `/api/2.0/sql/statements/${cur.statement_id}`,
      headers: new Headers(),
      raw: false,
      query: {},
    })) as StmtResp;
  }
  if (cur.status.state !== 'SUCCEEDED') {
    throw new Error(
      `[sync] SQL failed: ${cur.status.error?.message ?? cur.status.state}`,
    );
  }

  const cols = cur.manifest?.schema.columns.map((c) => c.name) ?? [];
  const rows: T[] = [];
  let chunk = cur.result;
  while (chunk) {
    for (const row of chunk.data_array ?? []) {
      const obj: Record<string, unknown> = {};
      for (let i = 0; i < cols.length; i++) obj[cols[i]] = row[i];
      rows.push(obj as T);
    }
    if (chunk.next_chunk_index === undefined || chunk.next_chunk_index === null) break;
    chunk = (await client.apiClient.request({
      method: 'GET',
      path: `/api/2.0/sql/statements/${cur.statement_id}/result/chunks/${chunk.next_chunk_index}`,
      headers: new Headers(),
      raw: false,
      query: {},
    })) as StmtResp['result'];
  }
  return rows;
}
