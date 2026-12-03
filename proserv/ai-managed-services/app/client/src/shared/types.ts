/**
 * Types that cross the client/server boundary for the Service Delivery
 * Intelligence cockpit. Keep in sync with server/db/queries/findings.ts +
 * server/db/queries/chat.ts.
 */

export type HealthStatus = 'healthy' | 'watch' | 'at_risk' | 'benchmark';
export type FindingSeverity = 'HIGH' | 'MEDIUM' | 'LOW' | 'pattern';
export type FindingStatus = 'open' | 'in_remediation' | 'concluded';
export type TaskStatus = 'created' | 'in_progress' | 'done';
export type EscalationStatus = 'raised' | 'ack' | 'closed';

/** One client row in the portfolio scorecard (mirror of gold_client_scorecard). */
export type ClientScorecard = {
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
  /** Modelled cost to serve per ticket, trailing 30 days. */
  costPerTicketUsd: number;
  handoffsPerIncident: number;
  dwellHours: number;
  creditsExposedUsd: number;
  // Contract targets (from the client's MSA/SOW).
  slaTargetPct: number | null;
  fcrTargetPct: number | null;
  dwellTargetHours: number | null;
  marginTargetPct: number | null;
  arrUsd: number | null;
  renewalInDays: number | null;
  msaId: string | null;
  changeWindowRule: string | null;
  namedResourceClause: boolean | null;
  // Owning client/delivery manager.
  managerName: string | null;
  managerEmail: string | null;
  healthStatus: HealthStatus;
  breachWindowDays: number | null;
};

/** Computed root-cause facts (gold_findings); null fields = not applicable. */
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

/** Append-only decision-log entry on a finding. */
export type DecisionLogEntry = {
  at: string;
  by: string;
  action: string;
  notes?: string;
};

export type RemediationPath = {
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

export type RemediationTask = {
  id: string;
  findingId: string;
  pathId: string | null;
  title: string;
  owner: string;
  effort: string;
  status: TaskStatus;
  createdBy: string;
  createdAt: string;
};

export type Escalation = {
  id: string;
  findingId: string;
  clientName: string;
  priority: string;
  slaCount: number;
  breachWindowDays: number | null;
  body: string;
  raisedBy: string;
  status: EscalationStatus;
  createdAt: string;
};

/** A ranked briefing finding (mirror of gold_findings + the operational
 *  write surface the agent appends to). */
export type Finding = {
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
  /** AI-generated imperative "what to do this week". */
  recommendedAction: string | null;
  rootCause: FindingRootCause | null;
  briefingReady: boolean;
  decisionLog: DecisionLogEntry[];
  createdAt: string;
  /** Rollups attached on the list endpoint. */
  pathCount: number;
  taskCount: number;
  escalationCount: number;
  /** Max confidence across the finding's remediation paths (0–1). */
  confidence: number;
  /** Highest-confidence remediation path title — the concrete action. */
  topAction: string | null;
  /** Its cadence label (DO NOW / IN PARALLEL / Q4 PROGRAM). */
  topActionCadence: string | null;
  /** Live mode: latest reconcile event (new / changed / unchanged / absent). */
  scanEvent?: 'new' | 'changed' | 'unchanged' | 'absent' | null;
  scanEventReason?: string | null;
  scanEventTs?: string | null;
  lastSeenAt?: string | null;
};

/** An approved customer briefing — one per (finding, affected client). */
export type CustomerBriefing = {
  id: string;
  findingId: string;
  clientName: string;
  body: string;
  status: 'ready' | 'sent';
  approvedBy: string;
  createdAt: string;
};

export type FindingDetail = Finding & {
  paths: RemediationPath[];
  tasks: RemediationTask[];
  escalations: Escalation[];
  briefings: CustomerBriefing[];
  /** Prepared (not yet approved) client actions, in this user's chats. */
  drafts?: Array<{ kind: 'escalation' | 'briefing'; clientName: string; conversationId: string; createdAt: string }>;
};

export type FindingsSummary = {
  openFindings: number;
  clientsAtRisk: number;
  creditsExposed: number;
  remediationTasks: number;
  escalations: number;
  // Portfolio KPIs for the Briefing header tiles.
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
  backlogTrendPct: number | null;
  backlogTrendWeeks: number | null;
};

/** A saved comparison report (Reports tab). Mirrors server ReportRow. */
/** Operating profile snapshot (gold_client_ops_profile); benchmark = member median. */
export type ReportOps = {
  queues: number | null;
  kbPct: number | null;
  autoResolvePct: number | null;
  slaPct: number | null;
  /** Focus client only: top multi-hop payments path. */
  topPath?: string | null;
};

export type ReportPayload = {
  focusClient: string;
  benchName: string;
  slaAttainmentPct: number;
  /** Added later — older saved reports don't have these. */
  focusOps?: ReportOps | null;
  benchOps?: ReportOps | null;
  focusKpis: { fcr: number; cost: number; backlog: number };
  benchKpis: { fcr: number; cost: number; backlog: number };
  allKpis: { fcr: number; cost: number; backlog: number };
  findings: Array<{
    findingId: string;
    domain: string;
    confidence: number;
    title: string;
    summary: string;
    recommendedAction?: string | null;
    expectedImpact?: string | null;
  }>;
  note: string;
  /** Peer-comparison report (added 2026-11-05) — older saved reports lack it. */
  peer?: PeerReport | null;
};

/** One client's operating snapshot for the peer report. */
export type PeerOps = {
  client: string;
  intake: string | null;
  tool: string | null;
  kbPct: number | null;
  autoResolvePct: number | null;
  queuesPerIncident: number | null;
  handoffs: number;
  fcr: number;
  costPerTicket: number;
  backlog: number;
  incidents30d: number | null;
};
/** An operating choice where the peer does measurably better. */
export type PeerDiff = { key: 'intake' | 'kb' | 'auto' | 'queues'; label: string; focus: string; peer: string; change: string };
/** A diagnosed cause from the focus client's own open findings. */
export type PeerCause = { findingId: string; findingTitle: string; statement: string; action: string | null; impact: string | null };
export type PeerReport = {
  practice: string | null;
  /** Why this peer: same practice / same ITSM tool / best FCR, or user-selected. */
  matchReason: string;
  focus: PeerOps;
  /** null → the focus client already leads its practice. */
  peer: PeerOps | null;
  diffs: PeerDiff[];
  causes: PeerCause[];
  /** Monthly value of closing the gap to the peer, at current volume. */
  prize: { handoffs: number | null; firstContact: number | null; costMonthUsd: number | null };
  /** Ordered change list: diagnosed fixes first, then copy-the-peer changes. */
  changes: Array<{ title: string; why: string; source: 'finding' | 'peer'; findingId?: string; impact?: string | null }>;
  /** Client-safe talking points (peer anonymised). */
  talkingPoints: string[];
  /** Leader case: practice clients that would pick the focus as their peer. */
  learners: string[];
};

export type SavedReport = {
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

/** An in-flight investigation (GET /api/investigations). Mirrors server InvestigationRow. */
export type InvestigationStage = 'investigating' | 'in_remediation' | 'concluded';
export type Investigation = {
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
  /** The current user's linked Ask Genie conversations, newest first. */
  chats: Array<{ id: string; title: string; updatedAt: string }>;
  chatCountAllUsers: number;
  decisionCount: number;
};

/** One remediation task across all findings (Investigations → Tasks). */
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
  status: TaskStatus;
  createdBy: string;
  createdAt: string;
};
