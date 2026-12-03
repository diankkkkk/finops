// Contracts for the coworker-shell endpoints (gate 3, CS-3 to CS-9) and the hooks the shell reads.
// The backend stream (g2-fb) owns these routes. Until a route answers, each hook derives the same facts
// from endpoints that already exist (proposals, feed, comparison, routing), and says so in `basis`.
// Nothing is invented: where no real source exists yet (spend, record checks) the hook reports
// `connected: false` and the shell says "not connected" or "not checked".
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { RunOut } from "@/lib/api";

import type { AgentRunOut, CasesOut, ChatContext, FeedOut, ProposalOut, ProposalsOut, RoutingRow, T4HeadlineOut, TrailRow } from "@/lib/api";
import { ApiError, getFeed, getFeedKey, listProposals, listProposalsKey } from "@/lib/api";
import { startWake } from "@/lib/wake";

// ---- contracts (the shapes g2-fb serves) ----

/** One sentence of the agent's brief, with the query or table it came from. */
export interface StandupLine {
  /** Which part of the business case the sentence carries. */
  kind?: "watched" | "hurt" | "proposal" | "money" | "ask";
  text: string;
  source: string;
  link?: { to: string; label: string } | null;
}

/** GET /api/standup (CS-3): the agent's first-person brief for the signed-in user. */
export interface StandupOut {
  as_of: string;
  lines: StandupLine[];
  /** "template": built from queried facts; "llm_checked": LLM phrasing that passed the number check. */
  phrasing: "template" | "llm_checked";
}

export type QueueKind = "proposal" | "false_decline";

/** One item waiting on the user, with its one action (CS-4). */
export interface QueueItem {
  kind: QueueKind;
  id: string;
  title: string;
  detail: string;
  action: { label: string; to: string };
  source: string;
}

/** GET /api/queue (CS-4). */
export interface QueueOut {
  items: QueueItem[];
}

export type AgentStepKey =
  | "metrics_read" | "candidate_selected" | "replay_run" | "card_drafted" | "number_check" | "proposal_recorded" | "no_change";

export interface AgentStep {
  key: AgentStepKey;
  label: string;
  state: "done" | "running" | "pending" | "failed";
  at?: string | null;
  detail?: string | null;
}

/** GET /api/agent/runs/{run_id}/steps (CS-5), from the agent's own record. */
export interface AgentStepsOut {
  run_id: number;
  state: AgentRunOut["state"];
  steps: AgentStep[];
  halted?: { kind: "call-failed" | "injection"; detail: string } | null;
}

export interface SpendLine {
  tokens: number;
  usd: number;
  cap_usd?: number | null;
}

/** GET /api/spend (CS-8): SpendLedger per operator and fleet, plus the agent SP meter. */
export interface SpendOut {
  window: string;
  operator: SpendLine & { email: string };
  fleet: SpendLine;
  agent_sp?: SpendLine | null;
}

/** A computed check on one decision-record row (CS-6). The UI shows only what this returns. */
export interface RecordCheck {
  status: "passed" | "failed" | "not_checked";
  detail: string;
}

export type CheckedTrailRow = TrailRow & { check?: RecordCheck | null };

/** GET /api/proposals/{id}/reconstruct (CS-7): reconstruction.py reconstruct() routed. */
export interface ReconstructOut {
  proposal_id: string;
  proposed_by: string;
  approved_by: string | null;
  approved_at: string | null;
  before_version: string | null;
  after_version: string | null;
  rows: RoutingRow[];
  digest_matches: boolean;
  findings: string[];
}

/** POST /api/proposals/{id}/override (issue #89, the kit's override record): recorded append-only beside the approval;
 * never writes routing and never approves. A second override by the same approver returns the first record. */
export interface OverrideIn {
  proposal_hash: string;
  reason: string;
}
export interface OverrideOut {
  override_id: string;
  recorded_at: string;
  recorded_by: string;
  already_recorded?: boolean;
}
/** One override as the record holds it, listed by GET /api/overrides beside each proposal. */
export interface OverrideRecordOut {
  override_id: string;
  proposal_id: string;
  proposal_hash: string;
  recommendation: string;
  decision: string;
  recorded_by: string;
  reason: string;
  recorded_at: string;
}
export interface OverridesOut {
  overrides: OverrideRecordOut[];
}

/** /api/me as gate 3 serves it: the roster-resolved desk (CS-8). */
export interface ShellMe {
  desk?: string | null;
}

// ---- fetching ----

export class NotConnected extends Error {}

async function getJson<T>(path: string): Promise<T> {
  const r = await fetch(path, { headers: { Accept: "application/json" } });
  if (r.status === 404 || r.status === 501) throw new NotConnected(path);
  if (!r.ok) throw new ApiError(r.status, r.statusText, await r.json().catch(() => null));
  return (await r.json()) as T;
}

async function getOptional<T>(path: string): Promise<T | null> {
  try {
    return await getJson<T>(path);
  } catch (e) {
    if (e instanceof NotConnected) return null;
    throw e;
  }
}

/** "loading": no answer yet, from the endpoint or the derivation. Screens show a neutral state, not an empty one. */
export type Basis = "endpoint" | "derived" | "not_connected" | "loading";

export interface Sourced<T> {
  data: T | null;
  basis: Basis;
}

// ---- derivations from endpoints that exist today ----

const pct = (x: number) => `${(x * 100).toFixed(1)}%`;

/** The pending proposal, newest first; superseded and approved cards are not waiting. */
/** The screen the analyst is on, sent with each chat question as ids: the authorization on a detail page, the proposal
 * on Proposals. The chat's tools read everything else. The route is the screen's own path. */
export function chatContext(pathname: string, proposalId?: string | null): ChatContext {
  const detail = /^\/auth\/(\d+)$/.exec(pathname);
  return {
    route: pathname,
    ...(detail ? { authorization_id: Number(detail[1]) } : {}),
    ...(pathname === "/proposals" && proposalId ? { proposal_id: proposalId } : {}),
  };
}

export function pendingProposal(p: ProposalsOut | undefined): ProposalOut | undefined {
  return p?.proposals.find((x) => x.status === "pending_approval");
}

type FeedItem = FeedOut["items"][number];

/** Hero-cohort authorizations the network declined while the issuer model scored them under its threshold:
 *  the disagreement the agent flags. Uses only what the host saw at swipe time (no ground truth). */
export function flaggedDeclines(feed: FeedOut | undefined, limit = 3): FeedItem[] {
  if (!feed) return [];
  return feed.items
    .filter((it) => {
      const c = it.context as { is_hero_cohort?: boolean };
      const r = it.response as { recommendation?: string; scores?: { source: string; score: number }[] };
      const issuer = r.scores?.find((s) => s.source === "issuer_inhouse")?.score;
      return c.is_hero_cohort === true && r.recommendation === "decline" && issuer !== undefined && issuer < 1;
    })
    .slice(0, limit);
}

export function deriveQueue(p: ProposalsOut | undefined, feed: FeedOut | undefined): QueueOut {
  const items: QueueItem[] = [];
  const pend = pendingProposal(p);
  if (pend) {
    items.push({
      kind: "proposal",
      id: pend.proposal_id,
      title: pend.title,
      detail: `${pend.replay.approvals_recovered.toLocaleString()} fewer good customers declined in the replay. Nothing changes until you approve.`,
      action: { label: "Review the change", to: "/proposals" },
      source: "fraud_ops.routing_proposal",
    });
  }
  for (const it of flaggedDeclines(feed)) {
    const id = String((it.request as { authorization_id: number }).authorization_id);
    const amount = (it.request as { amount_requested: number; currency_code: string });
    items.push({
      kind: "false_decline",
      id,
      title: `Declined ${amount.currency_code} ${amount.amount_requested.toFixed(2)}, the issuer model would approve`,
      detail: "5+ year cardholder. The network score crossed the threshold; the issuer model scored it low risk.",
      action: { label: "Open it", to: `/auth/${id}` },
      source: "fraud_ops.feed_event",
    });
  }
  return { items };
}

/** The agent's business case, built only from facts the app already serves: what it watches (the feed),
 *  who is hurt (the proposal's own finding), the change, the money (the replay's net revenue kept) and the ask. */
export function deriveStandup(p: ProposalsOut | undefined, feed: FeedOut | undefined, money: (n: number) => string): StandupOut {
  const lines: StandupLine[] = [];
  if (feed) {
    lines.push({
      kind: "watched",
      text: `I'm watching the authorization feed: ${feed.total.toLocaleString()} scored so far under routing version ${feed.routing_version}.`,
      source: "fraud_ops.feed_event",
      link: { to: "/", label: "Open the feed" },
    });
  }
  const pend = pendingProposal(p);
  if (pend) {
    const r = pend.replay;
    lines.push({ kind: "hurt", text: pend.finding.split(/(?<=\.)\s/)[0], source: "fraud.segment_metrics, via the proposal" });
    lines.push({
      kind: "proposal",
      text: `So I drafted one change: ${pend.title.charAt(0).toLowerCase()}${pend.title.slice(1)}. Replayed on ${r.window}, it declines ${r.approvals_recovered.toLocaleString()} fewer good customers, and fraud caught goes from ${r.fraud_caught_baseline} to ${r.fraud_caught_proposed}.`,
      source: "fraud.replay_routing, via the proposal",
    });
    lines.push({
      kind: "money",
      text: `That keeps about ${money(r.revenue_kept)} of interchange over the replay window, net of the fraud-loss change.`,
      source: "fraud.replay_routing, via the proposal",
    });
    lines.push({
      kind: "ask",
      text: "Review it and approve. Nothing changes until a person approves.",
      source: "approval broker",
      link: { to: "/proposals", label: "Review the change" },
    });
  } else if (p) {
    lines.push({ kind: "ask", text: "Nothing is waiting on your approval right now.", source: "fraud_ops.routing_proposal" });
  }
  return { as_of: new Date().toISOString(), lines, phrasing: "template" };
}

const STEP_ORDER: AgentStepKey[] = ["metrics_read", "candidate_selected", "replay_run", "card_drafted", "number_check", "proposal_recorded"];
export const STEP_LABEL: Record<AgentStepKey, string> = {
  metrics_read: "Read the segment results",
  candidate_selected: "Picked the segments to change",
  replay_run: "Replayed the change on the last 15 days",
  card_drafted: "Drafted the card",
  number_check: "Checked every number against the tools",
  proposal_recorded: "Recorded the proposal",
  no_change: "Nothing qualified; no proposal",
};

/** Steps from the proposal's own record events (the trail), for the run that drafted it. */
export function deriveSteps(run: AgentRunOut | undefined, trail: TrailRow[] | undefined): AgentStepsOut | null {
  if (!run) return null;
  const seen = new Map<string, TrailRow>();
  for (const t of trail ?? []) if (!seen.has(t.event)) seen.set(t.event, t);
  const active = run.state === "queued" || run.state === "running";
  const done = run.state === "pending_approval";
  const steps: AgentStep[] = STEP_ORDER.map((key, i) => {
    const row = seen.get(key);
    const state: AgentStep["state"] = row || done ? "done" : active && i === seen.size ? "running" : run.state === "failed" ? "failed" : "pending";
    return { key, label: STEP_LABEL[key], state, at: row?.time ?? null, detail: row?.source ?? null };
  });
  if (run.state === "no_change") steps.push({ key: "no_change", label: STEP_LABEL.no_change, state: "done" });
  return {
    run_id: run.run_id,
    state: run.state,
    steps,
    halted: run.state === "failed" ? { kind: "call-failed", detail: "The run did not finish. Nothing was proposed and routing is unchanged." } : null,
  };
}

// ---- hooks ----

// The generated fetchers and keys, so the shell shares one cache entry ({ data }) with the screens.
const unwrap = <T,>(d: { data: T }) => d.data;
const proposalsQuery = (enabled: boolean) =>
  ({ queryKey: listProposalsKey(), queryFn: () => listProposals(), select: unwrap<ProposalsOut>, enabled }) as const;
const feedQuery = (enabled: boolean) =>
  ({ queryKey: getFeedKey(), queryFn: () => getFeed(), select: unwrap<FeedOut>, enabled }) as const;

/** The FB endpoint's wire shapes (gate-2 backend): standup sends `sentences`, the queue sends flat action fields.
 * Normalized here so the dock and queue read one shape, endpoint or derived. */
interface StandupWire { sentences?: { text: string; source: string }[]; lines?: StandupLine[]; as_of?: string;
  phrasing?: StandupOut["phrasing"] }
interface QueueWireItem { kind: QueueKind; id: string; title: string; detail: string; source: string;
  action?: { label: string; to: string }; action_label?: string; action_href?: string }

function kindOf(text: string, i: number, n: number): StandupLine["kind"] {
  if (i === n - 1 && /approv/i.test(text)) return "ask";
  if (/\$[0-9]/.test(text) || /keeps|interchange|revenue/i.test(text)) return "money";
  if (/drafted|proposed one change|propose/i.test(text)) return "proposal";
  if (/declin|hurt/i.test(text) && i > 0) return "hurt";
  return "watched";
}

export function normalizeStandup(w: StandupWire | null): StandupOut | null {
  if (!w) return null;
  if (w.lines) return { as_of: w.as_of ?? "", lines: w.lines, phrasing: w.phrasing ?? "template" };
  const ss = w.sentences ?? [];
  return { as_of: w.as_of ?? "", phrasing: w.phrasing ?? "template",
           lines: ss.map((x, i) => ({ kind: kindOf(x.text, i, ss.length), text: x.text, source: x.source })) };
}

export function normalizeQueue(w: { items?: QueueWireItem[] } | null): QueueOut | null {
  if (!w) return null;
  return { items: (w.items ?? []).map((x) => ({ kind: x.kind, id: x.id, title: x.title, detail: x.detail, source: x.source,
           action: x.action ?? { label: x.action_label ?? "Open", to: x.action_href ?? "/" } })) };
}

export function useStandup(money: (n: number) => string): Sourced<StandupOut> {
  const ep = useQuery({ queryKey: ["/api/standup"], queryFn: async () => normalizeStandup(await getOptional<StandupWire>("/api/standup")), staleTime: 15_000 });
  const p = useQuery(proposalsQuery(ep.data === null));
  const f = useQuery(feedQuery(ep.data === null));
  if (ep.data) return { data: ep.data, basis: "endpoint" };
  if (ep.data === null && (p.data || f.data)) return { data: deriveStandup(p.data, f.data, money), basis: "derived" };
  return { data: null, basis: ep.data === null ? "derived" : "not_connected" };
}

export function useQueue(): Sourced<QueueOut> {
  const ep = useQuery({ queryKey: ["/api/queue"], queryFn: async () => normalizeQueue(await getOptional<{ items?: QueueWireItem[] }>("/api/queue")), staleTime: 10_000 });
  // The derivation runs once the endpoint is known not to be served (null) or has failed. Until the derived inputs
  // answer too, the queue has no answer yet: the rail says it is checking, not that nothing is waiting (GAPS P1-2).
  const fallback = ep.data === null || ep.isError;
  const p = useQuery(proposalsQuery(fallback));
  const f = useQuery(feedQuery(fallback));
  if (ep.data) return { data: ep.data, basis: "endpoint" };
  if (ep.isPending || p.isLoading || f.isLoading) return { data: null, basis: "loading" };
  return { data: p.data ? deriveQueue(p.data, f.data) : null, basis: "derived" };
}

/** The routing-segment population every screen leads with (Demo PRD Rev 3 §4): "Cases like it" for a hero segment. */
export function useHeroPopulation() {
  return useQuery({ queryKey: ["/api/cases/T3PXTRV"], queryFn: () => getOptional<CasesOut>("/api/cases/T3PXTRV"), staleTime: 60_000 });
}

export function useT4Headline() {
  return useQuery({ queryKey: ["/api/comparison/t4"], queryFn: () => getOptional<T4HeadlineOut>("/api/comparison/t4"), staleTime: 60_000 });
}

export function useAgentSteps(run: AgentRunOut | undefined, trail: TrailRow[] | undefined): Sourced<AgentStepsOut> {
  const runId = run?.run_id;
  const active = run?.state === "queued" || run?.state === "running";
  const ep = useQuery({
    queryKey: ["/api/agent/runs/steps", runId],
    queryFn: () => getOptional<AgentStepsOut>(`/api/agent/runs/${runId}/steps`),
    enabled: runId !== undefined,
    refetchInterval: active ? 2000 : false,
  });
  if (ep.data) return { data: ep.data, basis: "endpoint" };
  const d = deriveSteps(run, trail);
  return { data: d, basis: d ? "derived" : "not_connected" };
}

export function useSpend(): Sourced<SpendOut> {
  const ep = useQuery({ queryKey: ["/api/spend"], queryFn: () => getOptional<SpendOut>("/api/spend"), refetchInterval: 30_000 });
  return ep.data ? { data: ep.data, basis: "endpoint" } : { data: null, basis: "not_connected" };
}

/** The reconstruction for an approved proposal; until the route exists, the dossier reads the proposal itself. */
export function useReconstruct(p: ProposalOut): Sourced<ReconstructOut> {
  const ep = useQuery({
    queryKey: ["/api/proposals/reconstruct", p.proposal_id],
    queryFn: () => getOptional<ReconstructOut>(`/api/proposals/${encodeURIComponent(p.proposal_id)}/reconstruct`),
    enabled: p.status === "approved",
  });
  if (ep.data) return { data: ep.data, basis: "endpoint" };
  if (p.status !== "approved") return { data: null, basis: "not_connected" };
  return {
    data: {
      proposal_id: p.proposal_id,
      proposed_by: p.proposed_by,
      approved_by: p.approval?.approved_by ?? null,
      approved_at: p.approval?.approved_at ?? null,
      before_version: null,
      after_version: p.applied_routing_version ?? null,
      rows: p.proposed_rows,
      digest_matches: false,
      findings: [],
    },
    basis: "derived",
  };
}

/** GET /api/overrides: every override record on the proposals, read beside the approval. Null when not connected. */
export function useOverrides() {
  return useQuery({
    queryKey: ["/api/overrides"],
    queryFn: () => getOptional<OverridesOut>("/api/overrides"),
    staleTime: 5_000,
  });
}

export function useOverride(proposalId: string) {
  const qc = useQueryClient();
  return useMutation({
    onSuccess: () => qc.invalidateQueries({ queryKey: ["/api/overrides"] }),
    mutationFn: async (body: OverrideIn): Promise<OverrideOut> => {
      const r = await fetch(`/api/proposals/${encodeURIComponent(proposalId)}/override`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(body),
      });
      if (r.status === 404 || r.status === 501) throw new NotConnected("override");
      if (!r.ok) throw new ApiError(r.status, r.statusText, await r.json().catch(() => null));
      return (await r.json()) as OverrideOut;
    },
  });
}

// ---- Reset the demo (DEMO-OPS 2026-10-24): POST /api/demo/reset queues a reset (one request row; the job's trigger starts
// it); GET /api/demo/reset/status reads the queue and the job's latest run. Hand-written like useOverride.

export interface DemoResetOut {
  /** Null while queued: the trigger has not started the run yet. */
  run_id: number | null;
  state: "queued" | "running" | "succeeded" | "failed";
  started_at: string;
}

export interface DemoResetStatusOut {
  run_id: number | null;
  state: "none" | "queued" | "running" | "succeeded" | "failed";
  started_at: string | null;
}

/** A refused or failed reset start: the HTTP status and the backend's error word (403 approvers_only, 409 reset_running). */
export class DemoResetError extends ApiError {
  code: string;
  constructor(status: number, code: string) {
    super(status, "", { error: code });
    this.name = "DemoResetError";
    this.code = code;
  }
}

export function isResetActive(state: string | undefined): boolean {
  return state === "queued" || state === "running";
}

export function useDemoResetStatus(enabled: boolean) {
  return useQuery({
    queryKey: ["/api/demo/reset/status"],
    queryFn: () => getJson<DemoResetStatusOut>("/api/demo/reset/status"),
    enabled,
    refetchInterval: (q) => (isResetActive(q.state.data?.state) ? 2000 : false),
  });
}

export function useDemoReset() {
  return useMutation({
    mutationFn: async (): Promise<DemoResetOut> => {
      const r = await fetch("/api/demo/reset", { method: "POST", headers: { Accept: "application/json" } });
      if (r.status === 404 || r.status === 501) throw new NotConnected("demo/reset");
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new DemoResetError(r.status, (body as { error?: string } | null)?.error ?? "");
      return body as DemoResetOut;
    },
  });
}

export const percent = pct;

// ---- Per-presenter runs (docs/PER-PRESENTER-RUNS-PLAN.md), dark-launched: the routes answer 404 runs_off while the flag
// is off, and the hooks then report `off` so the single-run tile shows exactly as before. Hand-written like useDemoReset.

/** The presenter's run, or "off" when per-presenter runs are not on in this deployment. */
// RunOut.run_name lands in the generated api.ts with the join API (Task 9); declared here until then.
export type MyRun = (RunOut & { run_name?: string | null }) | "off";

export function isRunPending(run: MyRun | undefined): boolean {
  return run !== "off" && run?.state === "queued";
}

export function useMyRun(enabled = true) {
  return useQuery({
    queryKey: ["/api/runs/mine"],
    queryFn: async (): Promise<MyRun> => {
      const r = await fetch("/api/runs/mine", { headers: { Accept: "application/json" } });
      if (r.status === 404) return "off";
      if (!r.ok) throw new ApiError(r.status, r.statusText, await r.json().catch(() => null));
      return (await r.json()) as RunOut;
    },
    enabled,
    // While start_run serves the press (about a minute), poll; otherwise once a minute, so "ended" shows on time.
    refetchInterval: (q) => (isRunPending(q.state.data) ? 3000 : 60_000),
  });
}

/** A refused Start my run: 403 approvers_only, 409 run_open, 503 not_ready. An ApiError, so the copy reads the body. */
export class RunStartError extends ApiError {
  code: string;
  constructor(status: number, code: string) {
    super(status, "", { error: code });
    this.name = "RunStartError";
    this.code = code;
  }
}

export function useStartMyRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (): Promise<RunOut> => {
      const r = await fetch("/api/runs/start", { method: "POST", headers: { Accept: "application/json" } });
      const body = await r.json().catch(() => null);
      if (!r.ok) throw new RunStartError(r.status, (body as { error?: string } | null)?.error ?? "");
      return body as RunOut;
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["/api/runs/mine"] }),
  });
}

// Join a run (ADR 0023 item 5), hand-written like useMyRun. 404 runs_off reads as off; the join_run job serves a join in
// about a minute, so the status polls while queued.
export type RunHat = "viewer" | "auditor" | "co_approver";

/** GET and POST /api/runs/join (backend models.RunJoinOut). */
export interface RunJoinOut {
  state: "none" | "queued" | "joined" | "refused" | "ended";
  run_name?: string | null;
  run_id?: string | null;
  hat?: RunHat | null;
  code?: string | null;
  message?: string | null;
  requested_at?: string | null;
  expires_at?: string | null;
}

export type MyJoin = RunJoinOut | "off";

export function useMyJoin(enabled = true) {
  return useQuery({
    queryKey: ["/api/runs/join"],
    queryFn: async (): Promise<MyJoin> => {
      const r = await fetch("/api/runs/join", { headers: { Accept: "application/json" } });
      if (r.status === 404) return "off";
      if (!r.ok) throw new ApiError(r.status, r.statusText, await r.json().catch(() => null));
      return (await r.json()) as RunJoinOut;
    },
    enabled,
    refetchInterval: (q) => (q.state.data !== "off" && q.state.data?.state === "queued" ? 3000 : 60_000),
  });
}

/** A refused join: 400 bad_run_name, 403 join_refused, 409 join_open, 503 not_ready. An ApiError, so the copy reads the body. */
export class RunJoinError extends ApiError {
  code: string;
  serverMessage: string | null;
  constructor(status: number, code: string, serverMessage: string | null = null) {
    super(status, "", { error: code, message: serverMessage });
    this.name = "RunJoinError";
    this.code = code;
    this.serverMessage = serverMessage;
  }
}

/** GET /api/runs/open (OpenRunsOut): every run that has not ended, newest first. "off" while runs are off (404). The join
 * dialog lists these, so it polls while it is open. */
export type MyOpenRuns = { runs: RunOut[] } | "off";

export function useOpenRuns(enabled = true) {
  return useQuery({
    queryKey: ["/api/runs/open"],
    queryFn: async (): Promise<MyOpenRuns> => {
      const r = await fetch("/api/runs/open", { headers: { Accept: "application/json" } });
      if (r.status === 404) return "off";
      if (!r.ok) throw new ApiError(r.status, r.statusText, await r.json().catch(() => null));
      return (await r.json()) as { runs: RunOut[] };
    },
    enabled,
    refetchInterval: enabled ? 15_000 : false,
  });
}

export function useJoinRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (vars: { run: string; hat: RunHat }): Promise<RunJoinOut> => {
      const r = await fetch("/api/runs/join", { method: "POST", body: JSON.stringify(vars),
        headers: { Accept: "application/json", "Content-Type": "application/json" } });
      const body = await r.json().catch(() => null);
      if (!r.ok) {
        const b = body as { error?: string; message?: string } | null;
        throw new RunJoinError(r.status, b?.error ?? "", b?.message ?? null);
      }
      return body as RunJoinOut;
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["/api/runs/join"] });
      void queryClient.invalidateQueries({ queryKey: ["/api/runs/open"] });
      void queryClient.invalidateQueries({ queryKey: ["/api/runs/mine"] });
    },
  });
}

// Wake on arrival (2026-11-06): the shell asks the server to wake its cold dependencies, once per page load. Fire and forget:
// no retry, no UI, and a failure changes nothing on the screen.
let warmed = false;
export function wakeOnArrival(): void {
  if (warmed) return;
  warmed = true;
  void startWake();
}
