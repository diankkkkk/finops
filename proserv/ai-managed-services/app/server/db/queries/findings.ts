import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';
import type { DecisionLogEntry, FindingRootCause } from '../schema.js';

/**
 * OLTP queries for the Service Delivery Intelligence cockpit.
 *
 * The primary entity is `findings`. The agent's write surface is
 * `remediation_tasks` + `escalations` + the append-only
 * `findings.decision_log`. `commitRemediation` is the single atomic write
 * that closes the demo loop.
 */

export type HealthStatus = 'healthy' | 'watch' | 'at_risk' | 'benchmark';
export type FindingSeverity = 'HIGH' | 'MEDIUM' | 'LOW' | 'pattern';
export type FindingStatus = 'open' | 'in_remediation' | 'concluded';

export type ClientScorecardRow = {
  clientName: string;
  practice: string | null;
  tier: number;
  region: string;
  isAffected: boolean;
  slaAttainmentPct: number;
  openBacklog: number;
  fcrPct: number;
  avgCsat: number;
  costToServeUsd: number;
  costPerTicketUsd: number;
  handoffsPerIncident: number;
  dwellHours: number;
  creditsExposedUsd: number;
  slaTargetPct: number | null;
  fcrTargetPct: number | null;
  dwellTargetHours: number | null;
  marginTargetPct: number | null;
  arrUsd: number | null;
  renewalInDays: number | null;
  msaId: string | null;
  changeWindowRule: string | null;
  namedResourceClause: boolean | null;
  managerName: string | null;
  managerEmail: string | null;
  healthStatus: HealthStatus;
  breachWindowDays: number | null;
};

const numOrNull = (v: unknown): number | null =>
  v === null || v === undefined ? null : Number(v);

export async function listScorecard(db: AppDb): Promise<ClientScorecardRow[]> {
  const res = await db.execute(sql`
    SELECT
      client_name, practice, tier, region, is_affected,
      sla_attainment_pct, open_backlog, fcr_pct, avg_csat,
      cost_to_serve_usd, cost_per_ticket_usd, handoffs_per_incident, dwell_hours, credits_exposed_usd,
      sla_target_pct, fcr_target_pct, dwell_target_hours, margin_target_pct,
      arr_usd, renewal_in_days, msa_id, change_window_rule, named_resource_clause,
      manager_name, manager_email,
      health_status, breach_window_days
    FROM app.client_scorecard
    ORDER BY is_affected DESC, credits_exposed_usd DESC
  `);
  return (res.rows as Array<Record<string, unknown>>).map((r) => ({
    clientName: r.client_name as string,
    practice: (r.practice as string | null) ?? null,
    tier: Number(r.tier),
    region: r.region as string,
    isAffected: r.is_affected === true,
    slaAttainmentPct: Number(r.sla_attainment_pct ?? 0),
    openBacklog: Number(r.open_backlog ?? 0),
    fcrPct: Number(r.fcr_pct ?? 0),
    avgCsat: Number(r.avg_csat ?? 0),
    costToServeUsd: Number(r.cost_to_serve_usd ?? 0),
    costPerTicketUsd: Number(r.cost_per_ticket_usd ?? 0),
    handoffsPerIncident: Number(r.handoffs_per_incident ?? 0),
    dwellHours: Number(r.dwell_hours ?? 0),
    creditsExposedUsd: Number(r.credits_exposed_usd ?? 0),
    slaTargetPct: numOrNull(r.sla_target_pct),
    fcrTargetPct: numOrNull(r.fcr_target_pct),
    dwellTargetHours: numOrNull(r.dwell_target_hours),
    marginTargetPct: numOrNull(r.margin_target_pct),
    arrUsd: numOrNull(r.arr_usd),
    renewalInDays: numOrNull(r.renewal_in_days),
    msaId: (r.msa_id as string | null) ?? null,
    changeWindowRule: (r.change_window_rule as string | null) ?? null,
    namedResourceClause:
      r.named_resource_clause === null || r.named_resource_clause === undefined
        ? null
        : r.named_resource_clause === true,
    managerName: (r.manager_name as string | null) ?? null,
    managerEmail: (r.manager_email as string | null) ?? null,
    healthStatus: r.health_status as HealthStatus,
    breachWindowDays:
      r.breach_window_days === null || r.breach_window_days === undefined
        ? null
        : Number(r.breach_window_days),
  }));
}

export type BenchmarkResult = {
  /** Clients actually pooled into the benchmark (focus client excluded). */
  members: string[];
  fcrPct: number;
  costToServe: number; // per ticket (cost_per_ticket_usd, trailing 30d), matches the UI tile
  openBacklog: number;
  slaAttainmentPct: number;
};

/**
 * Benchmark = MEDIAN of each KPI across the union of the selected clients and
 * every client in the selected verticals (practices), focus client excluded.
 * Empty selection → whole portfolio (all other clients).
 */
export async function computeBenchmark(
  db: AppDb,
  opts: { focus: string | null; clients: string[]; verticals: string[] },
): Promise<BenchmarkResult> {
  const all = opts.clients.length === 0 && opts.verticals.length === 0;
  const clientsArr = `{${opts.clients.map((c) => `"${c.replace(/(["\\])/g, '\\$1')}"`).join(',')}}`;
  const vertArr = `{${opts.verticals.map((c) => `"${c.replace(/(["\\])/g, '\\$1')}"`).join(',')}}`;
  const res = await db.execute(sql`
    WITH pool AS (
      SELECT * FROM app.client_scorecard
      WHERE client_name IS DISTINCT FROM ${opts.focus}
        AND (
          ${all}::boolean
          OR client_name = ANY(${clientsArr}::text[])
          OR practice    = ANY(${vertArr}::text[])
        )
    )
    SELECT
      COALESCE(array_agg(client_name ORDER BY client_name), '{}')                       AS members,
      percentile_cont(0.5) WITHIN GROUP (ORDER BY fcr_pct)::float8                      AS fcr,
      percentile_cont(0.5) WITHIN GROUP (ORDER BY cost_per_ticket_usd)::float8          AS cost,
      percentile_cont(0.5) WITHIN GROUP (ORDER BY open_backlog)::float8                 AS backlog,
      percentile_cont(0.5) WITHIN GROUP (ORDER BY sla_attainment_pct)::float8           AS sla
    FROM pool
  `);
  const r = (res.rows as Array<Record<string, unknown>>)[0] ?? {};
  return {
    members: (r.members as string[] | null) ?? [],
    fcrPct: Number(r.fcr ?? 0),
    costToServe: Number(r.cost ?? 0),
    openBacklog: Number(r.backlog ?? 0),
    slaAttainmentPct: Number(r.sla ?? 0),
  };
}

export type PathRow = {
  pathId: string;
  findingId: string;
  title: string;
  recommendation: string;
  confidence: number;
  expectedImpact: string;
  effort: string;
  addressesRootCause: string;
  msaConstraint: string;
};

export type TaskRow = {
  id: string;
  findingId: string;
  pathId: string | null;
  title: string;
  owner: string;
  effort: string;
  status: 'created' | 'in_progress' | 'done';
  createdBy: string;
  createdAt: string;
};

export type EscalationRow = {
  id: string;
  findingId: string;
  clientName: string;
  priority: string;
  slaCount: number;
  breachWindowDays: number | null;
  body: string;
  raisedBy: string;
  status: 'raised' | 'ack' | 'closed';
  createdAt: string;
};

export type FindingRow = {
  findingId: string;
  title: string;
  severity: FindingSeverity;
  status: FindingStatus;
  domain: string;
  clientsAffected: string[];
  summary: string;
  creditsExposedUsd: number;
  handoffsPerIncident: number;
  cohortNorm: number;
  fcrDelta: number;
  breachWindowDays: number | null;
  escalatingWeeks: number;
  expectedImpact: string;
  recommendedAction: string | null;
  rootCause: FindingRootCause | null;
  briefingReady: boolean;
  decisionLog: DecisionLogEntry[];
  createdAt: string;
  pathCount: number;
  taskCount: number;
  escalationCount: number;
  confidence: number;
  /** The highest-confidence remediation path — the concrete "what to do". */
  topAction: string | null;
  /** Its cadence/recommendation label (DO NOW / IN PARALLEL / Q4 PROGRAM). */
  topActionCadence: string | null;
  /** Latest reconcile event for this finding (live mode; null before any scan). */
  scanEvent: 'new' | 'changed' | 'unchanged' | 'absent' | null;
  scanEventReason: string | null;
  scanEventTs: string | null;
  lastSeenAt: string | null;
};

const SEVERITY_RANK = sql`CASE f.severity WHEN 'HIGH' THEN 0 WHEN 'MEDIUM' THEN 1 ELSE 2 END`;

function toFindingRow(r: Record<string, unknown>): FindingRow {
  return {
    findingId: r.finding_id as string,
    title: r.title as string,
    severity: r.severity as FindingSeverity,
    status: r.status as FindingStatus,
    domain: r.domain as string,
    clientsAffected: Array.isArray(r.clients_affected)
      ? (r.clients_affected as string[])
      : typeof r.clients_affected === 'string'
        ? (JSON.parse(r.clients_affected) as string[])
        : [],
    summary: r.summary as string,
    creditsExposedUsd: Number(r.credits_exposed_usd ?? 0),
    handoffsPerIncident: Number(r.handoffs_per_incident ?? 0),
    cohortNorm: Number(r.cohort_norm ?? 0),
    fcrDelta: Number(r.fcr_delta ?? 0),
    breachWindowDays:
      r.breach_window_days === null || r.breach_window_days === undefined
        ? null
        : Number(r.breach_window_days),
    escalatingWeeks: Number(r.escalating_weeks ?? 0),
    expectedImpact: (r.expected_impact as string) ?? '',
    recommendedAction: (r.recommended_action as string | null) ?? null,
    rootCause:
      r.root_cause == null
        ? null
        : typeof r.root_cause === 'string'
          ? (JSON.parse(r.root_cause) as FindingRootCause)
          : (r.root_cause as FindingRootCause),
    briefingReady: r.briefing_ready === true,
    decisionLog: Array.isArray(r.decision_log)
      ? (r.decision_log as DecisionLogEntry[])
      : typeof r.decision_log === 'string'
        ? (JSON.parse(r.decision_log) as DecisionLogEntry[])
        : [],
    createdAt: String(r.created_at ?? ''),
    pathCount: Number(r.path_count ?? 0),
    taskCount: Number(r.task_count ?? 0),
    escalationCount: Number(r.escalation_count ?? 0),
    confidence: Number(r.confidence ?? 0),
    topAction: (r.top_action as string | null) ?? null,
    topActionCadence: (r.top_action_cadence as string | null) ?? null,
    scanEvent: (r.scan_event as FindingRow['scanEvent']) ?? null,
    scanEventReason: (r.scan_event_reason as string | null) ?? null,
    scanEventTs: r.scan_event_ts ? new Date(r.scan_event_ts as string).toISOString() : null,
    lastSeenAt: r.last_seen_at ? new Date(r.last_seen_at as string).toISOString() : null,
  };
}

export async function listFindings(
  db: AppDb,
  opts: { status?: FindingStatus; client?: string } = {},
): Promise<FindingRow[]> {
  const whereStatus = opts.status ? sql`AND f.status = ${opts.status}` : sql``;
  // clients_affected is JSONB array of strings — match a client name against it.
  const whereClient = opts.client
    ? sql`AND f.clients_affected @> ${JSON.stringify([opts.client])}::jsonb`
    : sql``;
  const res = await db.execute(sql`
    SELECT
      f.*,
      (SELECT COUNT(*)::int FROM app.remediation_paths p WHERE p.finding_id = f.finding_id) AS path_count,
      (SELECT COUNT(*)::int FROM app.remediation_tasks t WHERE t.finding_id = f.finding_id) AS task_count,
      (SELECT COUNT(*)::int FROM app.escalations e WHERE e.finding_id = f.finding_id) AS escalation_count,
      (SELECT MAX(p.confidence)::float8 FROM app.remediation_paths p WHERE p.finding_id = f.finding_id) AS confidence,
      top.title          AS top_action,
      top.recommendation AS top_action_cadence,
      ev.event           AS scan_event,
      ev.reason          AS scan_event_reason,
      ev.scan_ts         AS scan_event_ts
    FROM app.findings f
    LEFT JOIN LATERAL (
      SELECT e.event, e.reason, e.scan_ts FROM app.finding_events e
      WHERE e.finding_key = f.finding_key ORDER BY e.scan_ts DESC LIMIT 1
    ) ev ON true
    LEFT JOIN LATERAL (
      SELECT p.title, p.recommendation
      FROM app.remediation_paths p
      WHERE p.finding_id = f.finding_id
      ORDER BY p.confidence DESC
      LIMIT 1
    ) top ON true
    WHERE 1=1 ${whereStatus} ${whereClient}
    ORDER BY ${SEVERITY_RANK}, f.credits_exposed_usd DESC
  `);
  return (res.rows as Array<Record<string, unknown>>).map(toFindingRow);
}

export type BriefingRow = {
  id: string;
  findingId: string;
  clientName: string;
  body: string;
  status: 'ready' | 'sent';
  approvedBy: string;
  createdAt: string;
};

export type FindingDetailRow = FindingRow & {
  paths: PathRow[];
  tasks: TaskRow[];
  escalations: EscalationRow[];
  briefings: BriefingRow[];
};

export async function listBriefings(db: AppDb, findingId: string): Promise<BriefingRow[]> {
  const res = await db.execute(sql`
    SELECT id, finding_id, client_name, body, status, approved_by, created_at
    FROM app.customer_briefings WHERE finding_id = ${findingId} ORDER BY created_at
  `);
  return (res.rows as Record<string, unknown>[]).map((r) => ({
    id: String(r.id),
    findingId: r.finding_id as string,
    clientName: r.client_name as string,
    body: r.body as string,
    status: r.status as BriefingRow['status'],
    approvedBy: r.approved_by as string,
    createdAt: new Date(r.created_at as string).toISOString(),
  }));
}

export async function getFinding(
  db: AppDb,
  id: string,
): Promise<FindingDetailRow | null> {
  const res = await db.execute(sql`
    SELECT
      f.*,
      (SELECT COUNT(*)::int FROM app.remediation_paths p WHERE p.finding_id = f.finding_id) AS path_count,
      (SELECT COUNT(*)::int FROM app.remediation_tasks t WHERE t.finding_id = f.finding_id) AS task_count,
      (SELECT COUNT(*)::int FROM app.escalations e WHERE e.finding_id = f.finding_id) AS escalation_count,
      (SELECT MAX(p.confidence)::float8 FROM app.remediation_paths p WHERE p.finding_id = f.finding_id) AS confidence
    FROM app.findings f
    WHERE f.finding_id = ${id}
    LIMIT 1
  `);
  const row = res.rows[0] as Record<string, unknown> | undefined;
  if (!row) return null;
  const base = toFindingRow(row);
  const [paths, tasks, escs, briefings] = await Promise.all([
    listPaths(db, id),
    listTasks(db, id),
    listEscalations(db, id),
    listBriefings(db, id),
  ]);
  return { ...base, paths, tasks, escalations: escs, briefings };
}

export async function listPaths(db: AppDb, findingId: string): Promise<PathRow[]> {
  const res = await db.execute(sql`
    SELECT path_id, finding_id, title, recommendation, confidence,
           expected_impact, effort, addresses_root_cause, msa_constraint
    FROM app.remediation_paths
    WHERE finding_id = ${findingId}
    ORDER BY confidence DESC
  `);
  return (res.rows as Array<Record<string, unknown>>).map((r) => ({
    pathId: r.path_id as string,
    findingId: r.finding_id as string,
    title: r.title as string,
    recommendation: r.recommendation as string,
    confidence: Number(r.confidence ?? 0),
    expectedImpact: (r.expected_impact as string) ?? '',
    effort: (r.effort as string) ?? '',
    addressesRootCause: (r.addresses_root_cause as string) ?? '',
    msaConstraint: (r.msa_constraint as string) ?? '',
  }));
}

export async function listTasks(db: AppDb, findingId: string): Promise<TaskRow[]> {
  const res = await db.execute(sql`
    SELECT id, finding_id, path_id, title, owner, effort, status,
           created_by, created_at
    FROM app.remediation_tasks
    WHERE finding_id = ${findingId}
    ORDER BY created_at ASC
  `);
  return (res.rows as Array<Record<string, unknown>>).map((r) => ({
    id: r.id as string,
    findingId: r.finding_id as string,
    pathId: (r.path_id as string | null) ?? null,
    title: r.title as string,
    owner: r.owner as string,
    effort: (r.effort as string) ?? '',
    status: r.status as 'created' | 'in_progress' | 'done',
    createdBy: r.created_by as string,
    createdAt: String(r.created_at ?? ''),
  }));
}

export async function listEscalations(
  db: AppDb,
  findingId: string,
): Promise<EscalationRow[]> {
  const res = await db.execute(sql`
    SELECT id, finding_id, client_name, priority, sla_count,
           breach_window_days, body, raised_by, status, created_at
    FROM app.escalations
    WHERE finding_id = ${findingId}
    ORDER BY created_at DESC
  `);
  return (res.rows as Array<Record<string, unknown>>).map((r) => ({
    id: r.id as string,
    findingId: r.finding_id as string,
    clientName: r.client_name as string,
    priority: r.priority as string,
    slaCount: Number(r.sla_count ?? 0),
    breachWindowDays:
      r.breach_window_days === null || r.breach_window_days === undefined
        ? null
        : Number(r.breach_window_days),
    body: r.body as string,
    raisedBy: r.raised_by as string,
    status: r.status as 'raised' | 'ack' | 'closed',
    createdAt: String(r.created_at ?? ''),
  }));
}

export type FindingsSummary = {
  openFindings: number;
  clientsAtRisk: number;
  creditsExposed: number;
  remediationTasks: number;
  escalations: number;
  // Portfolio KPIs for the Briefing header tiles (computed from the scorecard).
  slaAttainmentPct: number;
  openBacklog: number;
  fcrPct: number;
  fcrCohortPct: number;
  fcrBenchmarkPct: number | null;
  fcrBenchmarkClient: string | null;
  costToServePerTicketUsd: number;
  costToServeWorstClient: string | null;
  costToServeWorstUsd: number | null;
  backlogWorstClients: string | null;
  /** Affected clients' open backlog change, latest complete week vs N weeks earlier (null if no base). */
  backlogTrendPct: number | null;
  backlogTrendWeeks: number | null;
};

export async function findingsSummary(db: AppDb): Promise<FindingsSummary> {
  const res = await db.execute(sql`
    SELECT
      (SELECT COUNT(*)::int FROM app.findings WHERE status = 'open') AS open_findings,
      (SELECT COUNT(*)::int FROM app.client_scorecard WHERE health_status = 'at_risk') AS clients_at_risk,
      (SELECT COALESCE(SUM(credits_exposed_usd), 0)::float8 FROM app.client_scorecard) AS credits_exposed,
      (SELECT COUNT(*)::int FROM app.remediation_tasks) AS remediation_tasks,
      (SELECT COUNT(*)::int FROM app.escalations) AS escalations,
      (SELECT ROUND(AVG(sla_attainment_pct)::numeric, 1)::float8 FROM app.client_scorecard) AS sla_attainment_pct,
      (SELECT COALESCE(SUM(open_backlog), 0)::int FROM app.client_scorecard) AS open_backlog,
      (SELECT ROUND(AVG(fcr_pct)::numeric, 1)::float8 FROM app.client_scorecard) AS fcr_pct,
      (SELECT ROUND(AVG(fcr_pct)::numeric, 1)::float8 FROM app.client_scorecard WHERE NOT is_affected) AS fcr_cohort_pct,
      (SELECT ROUND((SUM(cost_to_serve_usd) / NULLIF(SUM(incidents_30d), 0))::numeric, 2)::float8 FROM app.client_scorecard) AS cost_to_serve,
      (SELECT ROUND((100.0 * (SUM(backlog_trend_now) - SUM(backlog_trend_base)) / NULLIF(SUM(backlog_trend_base), 0))::numeric, 0)::float8
         FROM app.client_scorecard WHERE is_affected) AS backlog_trend_pct,
      (SELECT MAX(backlog_trend_weeks)::int FROM app.client_scorecard) AS backlog_trend_weeks
  `);
  const r = (res.rows[0] ?? {}) as Record<string, unknown>;

  // Best-in-cohort (benchmark) client for the FCR subline, and the single
  // costliest client for the cost-to-serve subline — both from the scorecard.
  const bench = await db.execute(sql`
    SELECT client_name, fcr_pct FROM app.client_scorecard
    WHERE health_status = 'benchmark' ORDER BY fcr_pct DESC LIMIT 1
  `);
  const worst = await db.execute(sql`
    SELECT client_name, cost_per_ticket_usd FROM app.client_scorecard
    ORDER BY cost_per_ticket_usd DESC NULLS LAST LIMIT 1
  `);
  const backlog = await db.execute(sql`
    SELECT client_name FROM app.client_scorecard
    WHERE is_affected ORDER BY open_backlog DESC LIMIT 2
  `);
  const bRow = bench.rows[0] as Record<string, unknown> | undefined;
  const wRow = worst.rows[0] as Record<string, unknown> | undefined;
  const backlogClients = (backlog.rows as Array<Record<string, unknown>>)
    .map((x) => x.client_name as string)
    .join(' + ');

  return {
    openFindings: Number(r.open_findings ?? 0),
    clientsAtRisk: Number(r.clients_at_risk ?? 0),
    creditsExposed: Number(r.credits_exposed ?? 0),
    remediationTasks: Number(r.remediation_tasks ?? 0),
    escalations: Number(r.escalations ?? 0),
    slaAttainmentPct: Number(r.sla_attainment_pct ?? 0),
    openBacklog: Number(r.open_backlog ?? 0),
    fcrPct: Number(r.fcr_pct ?? 0),
    fcrCohortPct: Number(r.fcr_cohort_pct ?? 0),
    fcrBenchmarkPct: bRow?.fcr_pct != null ? Number(bRow.fcr_pct) : null,
    fcrBenchmarkClient: bRow ? (bRow.client_name as string) : null,
    costToServePerTicketUsd: Number(r.cost_to_serve ?? 0),
    costToServeWorstClient: wRow ? (wRow.client_name as string) : null,
    costToServeWorstUsd: wRow?.cost_per_ticket_usd != null ? Number(wRow.cost_per_ticket_usd) : null,
    backlogWorstClients: backlogClients || null,
    backlogTrendPct: r.backlog_trend_pct == null ? null : Number(r.backlog_trend_pct),
    backlogTrendWeeks: r.backlog_trend_weeks == null ? null : Number(r.backlog_trend_weeks),
  };
}

// ============================================================================
// Recent activity — the agent's writes, newest first. Powers the home feed.
// ============================================================================

// ============================================================================
// commit_remediation — the single atomic write that closes the demo loop.
// ============================================================================

export type CommitRemediationArgs = {
  findingId: string;
  selectedPaths: string[];
  escalation: {
    clientName: string;
    priority: string;
    slaCount: number;
    breachWindowDays: number | null;
    body: string;
  } | null;
  briefingBody: string | null;
  /** Affected client the briefing is for (required with briefingBody). */
  briefingClient: string | null;
  decisionNote: string;
  userEmail: string;
};

export type CommitRemediationResult = {
  findingId: string;
  status: FindingStatus;
  tasksCreated: number;
  escalationsRaised: number;
  decisionLogged: boolean;
  briefingReady: boolean;
  taskTitles: string[];
  escalationClient: string | null;
  briefingClient: string | null;
};

/**
 * ONE atomic transaction that:
 *   1. flips the finding to in_remediation,
 *   2. inserts a remediation_tasks row per selected path (owner/effort read
 *      from remediation_paths — the agent only passes path IDs, never echoes
 *      the task bodies),
 *   3. inserts one escalations row (if provided),
 *   4. appends a decision_log entry,
 *   5. marks the briefing ready.
 * The finding_id is re-asserted on every write so a stray call can't drift.
 */
export async function commitRemediation(
  db: AppDb,
  args: CommitRemediationArgs,
): Promise<CommitRemediationResult> {
  return db.transaction(async (tx) => {
    const now = new Date().toISOString();

    // Resolve selected paths → task bodies from the mirror. Scalar filter
    // (finding_id + path ids), no echoing of free-form task text.
    const pathsRes = await tx.execute(sql`
      SELECT path_id, title, recommendation, effort, expected_impact
      FROM app.remediation_paths
      WHERE finding_id = ${args.findingId}
    `);
    const allPaths = pathsRes.rows as Array<{
      path_id: string;
      title: string;
      recommendation: string;
      effort: string | null;
      expected_impact: string | null;
    }>;
    // A path that already has a task is never tasked twice (per-action
    // Approve on the Remediation tab, or a repeat approval in chat).
    const existingRes = await tx.execute(sql`
      SELECT path_id FROM app.remediation_tasks
      WHERE finding_id = ${args.findingId} AND path_id IS NOT NULL
    `);
    const alreadyTasked = new Set(
      (existingRes.rows as Array<{ path_id: string }>).map((r) => r.path_id),
    );
    const selected = allPaths.filter(
      (p) => args.selectedPaths.includes(p.path_id) && !alreadyTasked.has(p.path_id),
    );

    // No owner data exists for plays, so tasks are created unassigned
    // (assigned in the delivery team's own tracker) — never invented here.
    const ownerFor = (_rec: string): string => 'Unassigned';

    const taskTitles: string[] = [];
    for (const p of selected) {
      await tx.execute(sql`
        INSERT INTO app.remediation_tasks
          (finding_id, path_id, title, owner, effort, status, created_by)
        VALUES
          (${args.findingId}, ${p.path_id}, ${p.title},
           ${ownerFor(p.recommendation)}, ${p.effort ?? ''}, 'created', ${args.userEmail})
      `);
      taskTitles.push(p.title);
    }

    let escalationsRaised = 0;
    let escalationClient: string | null = null;
    if (args.escalation) {
      await tx.execute(sql`
        INSERT INTO app.escalations
          (finding_id, client_name, priority, sla_count, breach_window_days,
           body, raised_by, status)
        VALUES
          (${args.findingId}, ${args.escalation.clientName}, ${args.escalation.priority},
           ${args.escalation.slaCount}, ${args.escalation.breachWindowDays},
           ${args.escalation.body}, ${args.userEmail}, 'raised')
      `);
      escalationsRaised = 1;
      escalationClient = args.escalation.clientName;
    }

    let briefingClient: string | null = null;
    if (args.briefingBody && args.briefingClient) {
      await tx.execute(sql`
        INSERT INTO app.customer_briefings (finding_id, client_name, body, status, approved_by)
        VALUES (${args.findingId}, ${args.briefingClient}, ${args.briefingBody}, 'ready', ${args.userEmail})
        ON CONFLICT (finding_id, client_name)
        DO UPDATE SET body = EXCLUDED.body, approved_by = EXCLUDED.approved_by, created_at = now()
      `);
      briefingClient = args.briefingClient;
    }

    const decisionEntry: DecisionLogEntry = {
      at: now,
      by: args.userEmail,
      action: 'Remediation approved',
      notes: args.decisionNote,
    };

    const updRes = await tx.execute(sql`
      UPDATE app.findings
      SET status = 'in_remediation',
          -- Additive: a later scoped approval (e.g. escalation only) must not
          -- clear a briefing approved earlier.
          briefing_ready = briefing_ready OR ${args.briefingBody ? true : false},
          decision_log = decision_log || ${JSON.stringify([decisionEntry])}::jsonb
      WHERE finding_id = ${args.findingId}
      RETURNING status, briefing_ready
    `);
    const upd = updRes.rows[0] as
      | { status: FindingStatus; briefing_ready: boolean }
      | undefined;

    return {
      findingId: args.findingId,
      status: upd?.status ?? 'in_remediation',
      tasksCreated: taskTitles.length,
      escalationsRaised,
      decisionLogged: true,
      briefingReady: upd?.briefing_ready ?? false,
      taskTitles,
      escalationClient,
      briefingClient,
    };
  });
}

// ============================================================================
// Investigations — findings someone has actually picked up.
//   investigating  = open, and asked about in Ask Genie (conversation link) or
//                    acted on by a human (decision-log entry not by the scan)
//   in_remediation = a plan has been approved
//   concluded      = closed out
// Untouched open findings stay on the Briefing only.
// ============================================================================

export type InvestigationStage = 'investigating' | 'in_remediation' | 'concluded';

export type InvestigationRow = {
  findingId: string;
  title: string;
  severity: FindingSeverity;
  status: FindingStatus;
  stage: InvestigationStage;
  domain: string;
  clientsAffected: string[];
  creditsExposedUsd: number;
  breachWindowDays: number | null;
  expectedImpact: string;
  lastActivityAt: string | null;
  lastActivityBy: string | null;
  lastAction: string | null;
  tasks: { total: number; done: number; inProgress: number };
  escalation: { clientName: string; priority: string; status: string } | null;
  chats: Array<{ id: string; title: string; updatedAt: string }>;
  chatCountAllUsers: number;
  decisionCount: number;
};

export async function listInvestigations(
  db: AppDb,
  userEmail: string,
): Promise<InvestigationRow[]> {
  const res = await db.execute(sql`
    WITH human_log AS (
      SELECT f.finding_id, e->>'at' AS at, e->>'by' AS by, e->>'action' AS action
      FROM app.findings f,
           LATERAL jsonb_array_elements(COALESCE(f.decision_log, '[]'::jsonb)) e
      WHERE COALESCE(e->>'by', '') <> 'portfolio scan'
    ),
    links AS (
      SELECT cf.finding_id, c.id, c.title, c.updated_at, c.user_email
      FROM app.conversation_findings cf
      JOIN app.conversations c ON c.id = cf.conversation_id
    ),
    activity AS (
      SELECT finding_id, at::timestamptz AS at, by, action FROM human_log
      UNION ALL
      SELECT finding_id, created_at, created_by, 'Task created: ' || title FROM app.remediation_tasks
      UNION ALL
      SELECT finding_id, created_at, raised_by, 'Escalation raised (' || client_name || ')' FROM app.escalations
      UNION ALL
      SELECT finding_id, created_at, approved_by, 'Customer briefing approved (' || client_name || ')' FROM app.customer_briefings
      UNION ALL
      SELECT finding_id, updated_at, user_email, 'Asked Genie: ' || title FROM links
    )
    SELECT
      f.finding_id, f.title, f.severity, f.status, f.domain, f.clients_affected,
      f.credits_exposed_usd, f.breach_window_days, f.expected_impact,
      la.at  AS last_at, la.by AS last_by, la.action AS last_action,
      (SELECT COUNT(*)::int FROM app.remediation_tasks t WHERE t.finding_id = f.finding_id) AS t_total,
      (SELECT COUNT(*)::int FROM app.remediation_tasks t WHERE t.finding_id = f.finding_id AND t.status = 'done') AS t_done,
      (SELECT COUNT(*)::int FROM app.remediation_tasks t WHERE t.finding_id = f.finding_id AND t.status = 'in_progress') AS t_prog,
      esc.client_name AS esc_client, esc.priority AS esc_priority, esc.status AS esc_status,
      (SELECT COALESCE(jsonb_agg(jsonb_build_object('id', l.id, 'title', l.title, 'updatedAt', l.updated_at) ORDER BY l.updated_at DESC), '[]'::jsonb)
         FROM links l WHERE l.finding_id = f.finding_id AND l.user_email = ${userEmail}) AS chats,
      (SELECT COUNT(*)::int FROM links l WHERE l.finding_id = f.finding_id) AS chat_count,
      (SELECT COUNT(*)::int FROM human_log h WHERE h.finding_id = f.finding_id) AS decision_count
    FROM app.findings f
    LEFT JOIN LATERAL (
      SELECT a.at, a.by, a.action FROM activity a
      WHERE a.finding_id = f.finding_id ORDER BY a.at DESC NULLS LAST LIMIT 1
    ) la ON true
    LEFT JOIN LATERAL (
      SELECT e.client_name, e.priority, e.status FROM app.escalations e
      WHERE e.finding_id = f.finding_id ORDER BY e.created_at DESC LIMIT 1
    ) esc ON true
    WHERE f.status IN ('in_remediation', 'concluded')
       OR EXISTS (SELECT 1 FROM links l WHERE l.finding_id = f.finding_id)
       OR EXISTS (SELECT 1 FROM human_log h WHERE h.finding_id = f.finding_id)
    ORDER BY la.at DESC NULLS LAST, ${SEVERITY_RANK}
  `);
  return (res.rows as Record<string, unknown>[]).map((r) => {
    const status = r.status as FindingStatus;
    const chats = (typeof r.chats === 'string' ? JSON.parse(r.chats) : r.chats) as Array<{
      id: string; title: string; updatedAt: string;
    }>;
    return {
      findingId: r.finding_id as string,
      title: r.title as string,
      severity: r.severity as FindingSeverity,
      status,
      stage: status === 'open' ? 'investigating' : status,
      domain: r.domain as string,
      clientsAffected: Array.isArray(r.clients_affected)
        ? (r.clients_affected as string[])
        : typeof r.clients_affected === 'string'
          ? (JSON.parse(r.clients_affected) as string[])
          : [],
      creditsExposedUsd: Number(r.credits_exposed_usd ?? 0),
      breachWindowDays: r.breach_window_days == null ? null : Number(r.breach_window_days),
      expectedImpact: (r.expected_impact as string) ?? '',
      lastActivityAt: r.last_at ? new Date(r.last_at as string).toISOString() : null,
      lastActivityBy: (r.last_by as string | null) ?? null,
      lastAction: (r.last_action as string | null) ?? null,
      tasks: { total: Number(r.t_total ?? 0), done: Number(r.t_done ?? 0), inProgress: Number(r.t_prog ?? 0) },
      escalation: r.esc_client
        ? { clientName: r.esc_client as string, priority: r.esc_priority as string, status: r.esc_status as string }
        : null,
      chats: (chats ?? []).map((c) => ({ ...c, updatedAt: new Date(c.updatedAt).toISOString() })),
      chatCountAllUsers: Number(r.chat_count ?? 0),
      decisionCount: Number(r.decision_count ?? 0),
    };
  });
}

// ============================================================================
// Tasks — every remediation task across findings (Investigations → Tasks),
// plus the status / owner update. Each update appends to the finding's
// decision_log so the audit trail stays complete.
// ============================================================================

export type TaskBoardRow = {
  id: string;
  findingId: string;
  findingTitle: string;
  severity: FindingSeverity;
  findingStatus: FindingStatus;
  clientsAffected: string[];
  pathId: string | null;
  title: string;
  owner: string;
  effort: string | null;
  status: 'created' | 'in_progress' | 'done';
  createdBy: string;
  createdAt: string;
};

export async function listAllTasks(db: AppDb): Promise<TaskBoardRow[]> {
  const res = await db.execute(sql`
    SELECT t.id, t.finding_id, f.title AS finding_title, f.severity,
           f.status AS finding_status, f.clients_affected, t.path_id, t.title,
           t.owner, t.effort, t.status, t.created_by, t.created_at
    FROM app.remediation_tasks t
    JOIN app.findings f ON f.finding_id = t.finding_id
    ORDER BY t.created_at DESC
  `);
  return (res.rows as Array<Record<string, unknown>>).map((r) => ({
    id: String(r.id),
    findingId: String(r.finding_id),
    findingTitle: String(r.finding_title),
    severity: r.severity as FindingSeverity,
    findingStatus: r.finding_status as FindingStatus,
    clientsAffected: (r.clients_affected as string[] | null) ?? [],
    pathId: (r.path_id as string | null) ?? null,
    title: String(r.title),
    owner: String(r.owner),
    effort: (r.effort as string | null) || null,
    status: r.status as TaskBoardRow['status'],
    createdBy: String(r.created_by),
    createdAt: new Date(r.created_at as string).toISOString(),
  }));
}

const TASK_STATUS_LABEL = { created: 'To do', in_progress: 'In progress', done: 'Done' } as const;

export async function updateTask(
  db: AppDb,
  args: { id: string; status?: 'created' | 'in_progress' | 'done'; owner?: string; userEmail: string },
): Promise<boolean> {
  return db.transaction(async (tx) => {
    const cur = await tx.execute(sql`
      SELECT finding_id, title, owner, status FROM app.remediation_tasks WHERE id = ${args.id}::uuid
    `);
    const t = cur.rows[0] as { finding_id: string; title: string; owner: string; status: keyof typeof TASK_STATUS_LABEL } | undefined;
    if (!t) return false;
    const status = args.status ?? t.status;
    const owner = args.owner?.trim() || t.owner;
    if (status === t.status && owner === t.owner) return true;
    await tx.execute(sql`
      UPDATE app.remediation_tasks SET status = ${status}, owner = ${owner} WHERE id = ${args.id}::uuid
    `);
    const notes: string[] = [];
    if (status !== t.status) notes.push(`${TASK_STATUS_LABEL[t.status]} → ${TASK_STATUS_LABEL[status]}`);
    if (owner !== t.owner) notes.push(`owner ${t.owner} → ${owner}`);
    const entry: DecisionLogEntry = {
      at: new Date().toISOString(),
      by: args.userEmail,
      action: `Task updated: ${t.title}`,
      notes: notes.join('; '),
    };
    await tx.execute(sql`
      UPDATE app.findings
      SET decision_log = decision_log || ${JSON.stringify([entry])}::jsonb
      WHERE finding_id = ${t.finding_id}
    `);
    return true;
  });
}
