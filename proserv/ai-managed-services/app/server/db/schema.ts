import {
  text,
  timestamp,
  uuid,
  integer,
  doublePrecision,
  jsonb,
  pgSchema,
  index,
  uniqueIndex,
  boolean,
} from 'drizzle-orm/pg-core';

/**
 * Lakebase schema, under `app.*` — the Service Delivery Intelligence cockpit.
 *
 * Three groups:
 *   1. Chat state      (conversations, messages, feedback) — REUSE AS-IS.
 *   2. Delta mirror    (client_scorecard, findings, remediation_paths) —
 *                      OLTP copies of the lakehouse gold tables that
 *                      db/sync.ts pulls at boot.
 *   3. Write surface   (remediation_tasks, escalations + the append-only
 *                      findings.decision_log JSONB) — empty until the agent's
 *                      commit_remediation tool writes to them on approval.
 */
export const appSchema = pgSchema('app');

// ============================================================================
// Chat state
// ============================================================================

export const conversations = appSchema.table(
  'conversations',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    userEmail: text('user_email').notNull(),
    title: text('title').notNull(),
    kind: text('kind', { enum: ['default', 'demo_dock'] })
      .notNull()
      .default('default'),
    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
    updatedAt: timestamp('updated_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
  },
  (t) => [
    index('conversations_user_idx').on(t.userEmail, t.updatedAt),
    index('conversations_kind_idx').on(t.userEmail, t.kind),
  ],
);

export const messages = appSchema.table(
  'messages',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    conversationId: uuid('conversation_id')
      .notNull()
      .references(() => conversations.id, { onDelete: 'cascade' }),
    role: text('role', { enum: ['user', 'assistant', 'system'] }).notNull(),
    content: text('content').notNull(),
    position: integer('position').notNull(),
    traceId: text('trace_id'),
    thinking: jsonb('thinking').$type<ThinkingEntry[]>().notNull().default([]),
    error: text('error'),
    canceled: boolean('canceled').notNull().default(false),
    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
  },
  (t) => [
    uniqueIndex('messages_convo_pos_uq').on(t.conversationId, t.position),
  ],
);

export const feedback = appSchema.table(
  'feedback',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    messageId: uuid('message_id')
      .notNull()
      .references(() => messages.id, { onDelete: 'cascade' }),
    userEmail: text('user_email').notNull(),
    value: text('value', { enum: ['up', 'down'] }).notNull(),
    rationale: text('rationale'),
    traceId: text('trace_id'),
    mlflowAssessmentId: text('mlflow_assessment_id'),
    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
  },
  (t) => [index('feedback_message_idx').on(t.messageId)],
);

// ============================================================================
// Delta mirror — portfolio scorecard (gold_client_scorecard)
// ============================================================================

export const clientScorecard = appSchema.table('client_scorecard', {
  clientName: text('client_name').primaryKey(),
  practice: text('practice'),
  tier: integer('tier').notNull(),
  region: text('region').notNull(),
  isAffected: boolean('is_affected').notNull().default(false),
  slaAttainmentPct: doublePrecision('sla_attainment_pct'),
  openBacklog: integer('open_backlog'),
  fcrPct: doublePrecision('fcr_pct'),
  avgCsat: doublePrecision('avg_csat'),
  costToServeUsd: doublePrecision('cost_to_serve_usd'),
  costPerTicketUsd: doublePrecision('cost_per_ticket_usd'),
  incidents30d: integer('incidents_30d'),
  // Briefing backlog trend (latest complete week vs briefing_trend_weeks earlier).
  backlogTrendNow: integer('backlog_trend_now'),
  backlogTrendBase: integer('backlog_trend_base'),
  backlogTrendWeeks: integer('backlog_trend_weeks'),
  handoffsPerIncident: doublePrecision('handoffs_per_incident'),
  dwellHours: doublePrecision('dwell_hours'),
  creditsExposedUsd: doublePrecision('credits_exposed_usd'),
  // Contract targets (from gold_client_scorecard ← silver_contract).
  slaTargetPct: doublePrecision('sla_target_pct'),
  fcrTargetPct: doublePrecision('fcr_target_pct'),
  dwellTargetHours: doublePrecision('dwell_target_hours'),
  marginTargetPct: doublePrecision('margin_target_pct'),
  arrUsd: doublePrecision('arr_usd'),
  renewalInDays: integer('renewal_in_days'),
  msaId: text('msa_id'),
  changeWindowRule: text('change_window_rule'),
  namedResourceClause: boolean('named_resource_clause'),
  // Owning client/delivery manager.
  managerName: text('manager_name'),
  managerEmail: text('manager_email'),
  healthStatus: text('health_status', {
    enum: ['healthy', 'watch', 'at_risk', 'benchmark'],
  }).notNull(),
  breachWindowDays: integer('breach_window_days'),
});

// ============================================================================
// Findings — the primary entity. Mirror of gold_findings + the write surface.
// ============================================================================

export const findings = appSchema.table(
  'findings',
  {
    findingId: text('finding_id').primaryKey(),
    // Stable identity from gold: detector|subject (e.g. analyst_concentration|client=X).
    // The reconcile matches on this; finding_id is the display id assigned at first insert.
    findingKey: text('finding_key'),
    // Scan clock (gold created_at) of the latest scan that emitted this finding.
    lastSeenAt: timestamp('last_seen_at', { withTimezone: true }),
    title: text('title').notNull(),
    severity: text('severity', { enum: ['HIGH', 'MEDIUM', 'LOW', 'pattern'] }).notNull(),
    status: text('status', {
      enum: ['open', 'in_remediation', 'concluded'],
    })
      .notNull()
      .default('open'),
    domain: text('domain').notNull(),
    // Stored as a JSONB array of client names.
    clientsAffected: jsonb('clients_affected').$type<string[]>().notNull().default([]),
    summary: text('summary').notNull(),
    creditsExposedUsd: doublePrecision('credits_exposed_usd').notNull().default(0),
    handoffsPerIncident: doublePrecision('handoffs_per_incident'),
    cohortNorm: doublePrecision('cohort_norm'),
    fcrDelta: doublePrecision('fcr_delta'),
    breachWindowDays: integer('breach_window_days'),
    escalatingWeeks: integer('escalating_weeks').notNull().default(0),
    expectedImpact: text('expected_impact'),
    // AI-generated imperative "what to do this week" (gold_findings.recommended_action).
    recommendedAction: text('recommended_action'),
    // Computed root-cause facts from gold_findings (null fields = not applicable).
    rootCause: jsonb('root_cause').$type<FindingRootCause>(),
    // Marked true when the agent's commit_remediation drafts + files the
    // customer briefing.
    briefingReady: boolean('briefing_ready').notNull().default(false),
    // Append-only decision timeline: { at, by, action, notes? }.
    decisionLog: jsonb('decision_log')
      .$type<DecisionLogEntry[]>()
      .notNull()
      .default([]),
    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
  },
  (t) => [
    index('findings_status_idx').on(t.status, t.severity),
    uniqueIndex('findings_key_uidx').on(t.findingKey),
  ],
);

// Per-scan history written by the reconcile: one row per finding per scan.
// event: new | changed | unchanged | absent (finding not emitted this scan).
export const findingEvents = appSchema.table(
  'finding_events',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    scanTs: timestamp('scan_ts', { withTimezone: true }).notNull(),
    findingKey: text('finding_key').notNull(),
    findingId: text('finding_id').notNull(),
    event: text('event', { enum: ['new', 'changed', 'unchanged', 'absent'] }).notNull(),
    reason: text('reason'),
    createdAt: timestamp('created_at', { withTimezone: true }).notNull().defaultNow(),
  },
  (t) => [
    uniqueIndex('finding_events_scan_key_uidx').on(t.scanTs, t.findingKey),
    index('finding_events_finding_idx').on(t.findingId),
  ],
);

// App-created — which findings a chat worked on. Written server-side when the
// agent reads, plans or commits a finding in that conversation; drives the
// Investigations page ("resume the chat"). Many-to-many: one dock chat can
// touch several findings. Cascades with both sides.
export const conversationFindings = appSchema.table(
  'conversation_findings',
  {
    conversationId: uuid('conversation_id')
      .notNull()
      .references(() => conversations.id, { onDelete: 'cascade' }),
    findingId: text('finding_id')
      .notNull()
      .references(() => findings.findingId, { onDelete: 'cascade' }),
    linkedAt: timestamp('linked_at', { withTimezone: true }).notNull().defaultNow(),
  },
  (t) => [
    uniqueIndex('conversation_findings_uidx').on(t.conversationId, t.findingId),
    index('conversation_findings_finding_idx').on(t.findingId),
  ],
);

// Mirror of gold_remediation_paths — the 3 ranked paths for FND-01.
export const remediationPaths = appSchema.table(
  'remediation_paths',
  {
    pathId: text('path_id').primaryKey(),
    findingId: text('finding_id')
      .notNull()
      .references(() => findings.findingId, { onDelete: 'cascade' }),
    title: text('title').notNull(),
    recommendation: text('recommendation').notNull(),
    confidence: doublePrecision('confidence').notNull().default(0),
    expectedImpact: text('expected_impact'),
    effort: text('effort'),
    addressesRootCause: text('addresses_root_cause'),
    msaConstraint: text('msa_constraint'),
  },
  (t) => [index('remediation_paths_finding_idx').on(t.findingId)],
);

// App-created — empty until the agent's commit_remediation writes.
export const remediationTasks = appSchema.table(
  'remediation_tasks',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    findingId: text('finding_id')
      .notNull()
      .references(() => findings.findingId, { onDelete: 'cascade' }),
    pathId: text('path_id'),
    title: text('title').notNull(),
    owner: text('owner').notNull(),
    effort: text('effort'),
    status: text('status', { enum: ['created', 'in_progress', 'done'] })
      .notNull()
      .default('created'),
    createdBy: text('created_by').notNull(),
    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
  },
  (t) => [index('remediation_tasks_finding_idx').on(t.findingId)],
);

// App-created — empty until the agent raises an escalation.
export const escalations = appSchema.table(
  'escalations',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    findingId: text('finding_id')
      .notNull()
      .references(() => findings.findingId, { onDelete: 'cascade' }),
    clientName: text('client_name').notNull(),
    priority: text('priority').notNull(),
    slaCount: integer('sla_count').notNull().default(0),
    breachWindowDays: integer('breach_window_days'),
    body: text('body').notNull(),
    raisedBy: text('raised_by').notNull(),
    status: text('status', { enum: ['raised', 'ack', 'closed'] })
      .notNull()
      .default('raised'),
    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
  },
  (t) => [index('escalations_finding_idx').on(t.findingId)],
);

// App-created — one approved customer briefing per (finding, affected client).
// findings.briefing_ready stays as the finding-level "any briefing ready" flag.
export const customerBriefings = appSchema.table(
  'customer_briefings',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    findingId: text('finding_id')
      .notNull()
      .references(() => findings.findingId, { onDelete: 'cascade' }),
    clientName: text('client_name').notNull(),
    body: text('body').notNull(),
    status: text('status', { enum: ['ready', 'sent'] }).notNull().default('ready'),
    approvedBy: text('approved_by').notNull(),
    createdAt: timestamp('created_at', { withTimezone: true }).notNull().defaultNow(),
  },
  (t) => [uniqueIndex('customer_briefings_uidx').on(t.findingId, t.clientName)],
);

// App-created — the Ask Genie chat holding the latest prepared (not yet
// approved) escalation / customer briefing per (finding, client, kind).
// Written when a Remediation-tab "Prepare" turn arrives; drives "Prepared →
// resume chat". Cascades away with the conversation or the finding.
export const clientActionDrafts = appSchema.table(
  'client_action_drafts',
  {
    findingId: text('finding_id')
      .notNull()
      .references(() => findings.findingId, { onDelete: 'cascade' }),
    clientName: text('client_name').notNull(),
    kind: text('kind', { enum: ['escalation', 'briefing'] }).notNull(),
    conversationId: uuid('conversation_id')
      .notNull()
      .references(() => conversations.id, { onDelete: 'cascade' }),
    createdAt: timestamp('created_at', { withTimezone: true }).notNull().defaultNow(),
  },
  (t) => [uniqueIndex('client_action_drafts_uidx').on(t.findingId, t.clientName, t.kind)],
);

// App-created — saved comparison reports (the Reports tab). Each row is a
// self-contained snapshot so a report can be re-rendered / re-shared later
// even if the underlying scorecard has moved on.
export const reports = appSchema.table(
  'reports',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    kind: text('kind').notNull().default('comparison'),
    title: text('title').notNull(),
    focusClient: text('focus_client').notNull(),
    benchName: text('bench_name').notNull(),
    payload: jsonb('payload').$type<ReportPayload>().notNull(),
    createdBy: text('created_by').notNull(),
    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
    lastSharedAt: timestamp('last_shared_at', { withTimezone: true }),
    sharedTo: text('shared_to'),
  },
  (t) => [index('reports_created_idx').on(t.createdAt)],
);

// ============================================================================
// JSONB entry shapes
// ============================================================================

/** Self-contained snapshot stored on a saved report so it re-renders later. */
export type ReportPayload = {
  focusClient: string;
  benchName: string;
  slaAttainmentPct: number;
  focusKpis: { fcr: number; cost: number; backlog: number };
  benchKpis: { fcr: number; cost: number; backlog: number };
  allKpis: { fcr: number; cost: number; backlog: number };
  findings: Array<{
    findingId: string;
    domain: string;
    confidence: number;
    title: string;
    summary: string;
  }>;
  note: string;
};

export type FindingRootCause = {
  mistriagePct: number | null;
  handoffGrowthFromMistriagePct: number | null;
  topCategories: string | null;
  benchmarkClient: string | null;
  benchmarkHpi: number | null;
  benchmarkIntakeDesign: string | null;
  breachClient: string | null;
  volumeChangePct: number | null;
  routingNotDemand: boolean | null;
  comparableClients: number | null;
};

export type DecisionLogEntry = {
  at: string;
  by: string;
  action: string;
  notes?: string;
};

export type ThinkingEntry =
  | { kind: 'tool_call'; callId: string; name: string; args: string }
  | { kind: 'tool_output'; callId: string; output: string }
  | { kind: 'intermediate_message'; text: string };
