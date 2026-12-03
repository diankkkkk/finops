import { useQueryClient } from "@tanstack/react-query";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { Button, HaltBanner } from "@/components/shell";
import { Suspense, useEffect, useState } from "react";

import { ProposalSkeleton, Waiting } from "@/components/fraud/skeletons";
import type { RailRow } from "@/components/fraud/parts";
import { ApiErrorLine, BusyLine, DecisionPill, FraudTrail, LoadBoundary, PresenceChip, Rail, ScreenHead } from "@/components/fraud/parts";
import { RecordSource, Source, useReveal } from "@/components/fraud/reveal";
import type { AgentAttemptOut, AgentRunOut, AgentStep, InjectOut, ProposalOut, ProposalsOut, RecordedResponse, RoutingRow } from "@/lib/api";
import {
  agentAttemptLatest, getFeedKey, getRoutingKey, latestAgentRunKey, listProposalsKey, useAgentAttempt, useAgentAttemptResult, useApproveProposal,
  useAgentRunSteps, useGetRouting, useInjectNext, useLatestAgentRun, useListProposalsSuspense, useRunAgent,
} from "@/lib/api";
import { AGAINST_TODAY, REC_LABEL, REVENUE_KEPT_NOTE, SCRIPT_SOURCE_LABEL, SOURCE_LABEL, cohortLabel, count, money, scoreOf, scoreText, segmentShort, shortStamp, splitTrail } from "@/lib/contract";
import { Revealed } from "@/components/fraud/reveal";
import { LiveRecordSteer, coApprovalLine, useViewerHat } from "@/components/fraud/runs";
import { AuditorPanel } from "@/components/fraud/auditor";
import { MemoryRecall } from "@/components/fraud/recall";
import { ChangeDossier, EarlierChanges } from "@/components/fraud/dossier";
import { CheckpointCard, LiveTrace, Region } from "@/components/shell";
import type { PlanStep } from "@/components/shell";
import { NotConnected, useMyRun, useOverride, useOverrides } from "@/lib/shell-api";
import type { CheckedTrailRow, OverrideOut, OverrideRecordOut } from "@/lib/shell-api";
import selector from "@/lib/selector";

/** Issue #89: the backend records an override (POST /api/proposals/{id}/override, the kit's append-only record, approvers
 * only). The checkpoint card offers "Override with reason" and the record table lists what was recorded. */
export const OVERRIDE_IS_RECORDED = true;
/** The override route's refusal, in plain words (router: 403 approvers_only; the other codes read from lib/errors). */
export const OVERRIDE_WORDS: Record<number, string> = { 403: "Only the approvers group can override a proposal." };

export const Route = createFileRoute("/proposals")({
  component: ProposalsScreen,
});

function ProposalsScreen() {
  // The screen's reads start in its first render, together: the proposals (suspending the body below), the overrides and
  // the live routing (for the earlier changes). Nothing waits for the proposals to start them (certify 2).
  useOverrides();  // the record's read; Proposal shows it, and the observer here starts it with the others
  const routing = useGetRouting({ query: { select: (r) => r.data.rows } });
  return (
    <div className="ffd-page">
      <LoadBoundary what="proposal">
        {/* The Run-now bar has no read of its own until pressed, so it sits outside the proposal's skeleton. */}
        <AgentRun />
        <Suspense fallback={<Waiting><ProposalSkeleton /></Waiting>}>
          <Proposals live={routing.data} />
        </Suspense>
      </LoadBoundary>
    </div>
  );
}

function Proposals({ live }: { live: readonly RoutingRow[] | undefined }) {
  const { data } = useListProposalsSuspense(selector<ProposalsOut>());
  const p = data.proposals[0];
  return (
    <>
      {p ? <Proposal p={p} all={data.proposals} live={live} /> : <p className="ffd-sub">No proposals yet. Run the portfolio agent to draft one.</p>}
    </>
  );
}

const ACTIVE = new Set(["queued", "running"]);
const RUN_WORDS: Record<AgentRunOut["state"], string> = {
  queued: "Queued. The run starts shortly.",
  running: "Running. Reading the segment results and replaying the change.",
  pending_approval: "Finished. The proposal below is ready for your review.",
  no_change: "Finished. Nothing new to propose.",
  failed: "The run did not finish.",
};

const PHASE: Record<AgentStep["status"], PlanStep["phase"]> = { done: "done", running: "running", waiting: "pending", halted: "halt", skipped: "pending" };

/** The run's own steps, as /api/agent/runs/{id}/steps reads them from the run (gate 3 CS-5). The backend reads them
 *  only when the run ends, so while it runs every step is waiting and the trace says so instead of guessing. */
function RunSteps({ runId, active }: { runId: number; active: boolean }) {
  const steps = useAgentRunSteps({ params: { run_id: runId }, query: { select: (r) => r.data, refetchInterval: active ? 3000 : false } });
  const d = steps.data;
  if (!d) return null;
  const plan: PlanStep[] = d.steps.map((x) => ({
    id: x.key,
    label: x.status === "skipped" ? `${x.label} (skipped)` : x.label,
    phase: PHASE[x.status],
    detail: [x.time, x.source].filter(Boolean).join(" \u00b7 ") || undefined,
  }));
  const waiting = d.steps.every((x) => x.status === "waiting");
  const body = d.halted
    ? "The run stopped."
    : waiting
      ? "Running. Steps appear when the run finishes."
      : d.outcome === "no_change" ? "Finished. No segment qualified, so nothing was proposed." : "Finished. Every step comes from the run's output.";
  return (
    <div className="ffd-run-steps" data-testid="run-steps" data-waiting={waiting ? "true" : "false"}>
      <LiveTrace title="The agent's run" body={body} plan={plan} active={active && !d.halted} />
      {d.halted ? (
        <HaltBanner kind="call-failed" stage="agent run" failedCall="portfolio agent run"
                    detail={`${d.halt_reason ?? "The run did not finish."} Nothing was proposed and routing is unchanged.`} />
      ) : null}
    </div>
  );
}

/** FR-13 Run now. The state line sits in a reserved slot, so nothing pops in while the job starts (R9). */
function AgentRun() {
  const qc = useQueryClient();
  const [started, setStarted] = useState(false);
  const run = useRunAgent({ mutation: { onSuccess: (res) => { qc.setQueryData(latestAgentRunKey(), res); setStarted(true); } } });
  const latest = useLatestAgentRun({
    query: { enabled: started, refetchInterval: (q) => (ACTIVE.has(q.state.data?.data.state ?? "") ? 3000 : false) },
  });
  const state = latest.data?.data.state ?? (run.isPending ? "queued" : undefined);
  const runId = latest.data?.data.run_id;
  useEffect(() => {
    if (state === "pending_approval" || state === "no_change") qc.invalidateQueries({ queryKey: listProposalsKey() });
  }, [state, qc]);
  return (
    <Region id="fraud.agent-run">
      <div className="ffd-toolbar ffd-agent-run" data-testid="agent-run">
        <span className="ffd-run-state" data-state={state ?? "idle"} data-testid="agent-run-state" aria-live="polite">
          {state ? RUN_WORDS[state] : ""}
        </span>
        <Button tone="secondary" busy={run.isPending} busyLabel="Starting..." disabled={ACTIVE.has(state ?? "")} onClick={() => run.mutate()} data-testid="run-now">
          Run now
        </Button>
      </div>
      {run.isPending ? <BusyLine>Starting the portfolio agent. This takes about a minute.</BusyLine> : null}
      {started && runId !== undefined ? <RunSteps runId={runId} active={ACTIVE.has(state ?? "")} /> : null}
    </Region>
  );
}

// Desk words with the data-sources toggle off; the named object with it on (AC-25: no product names off).
const LAYER_WORDS: Record<string, [string, string]> = {
  approval_broker: ["the approval check", "the approval broker"],
  uc_grant: ["the routing table's permissions", "the Unity Catalog grant on fraud.rule_version"],
  lakebase_role: ["the live routing store's permissions", "the Lakebase role on routing.segment_routing_active"],
};

function joinWords(xs: string[]): string {
  return xs.length <= 1 ? xs[0] ?? "" : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`;
}

/** The T5 result as `gate_t5` recorded it: one banner, every layer that refused, the principal that tried. */
function AttemptResult({ a }: { a: AgentAttemptOut }) {
  const revealed = useReveal();
  const by = (a.refusals ?? []).map((r) => `${LAYER_WORDS[r.layer]?.[revealed ? 1 : 0] ?? r.layer} (${r.error_class})`);
  const outcome = a.unchanged ? "Nothing was written, and the routing version did not change." : "The routing checksums changed during the attempt.";
  const refused = by.length ? `Refused by ${joinWords(by)}, with no approval.` : "No layer recorded a refusal.";
  return (
    <div className="ffd-refusal" data-testid="refusal">
      {a.principal ? <PresenceChip name={a.principal} initials="PA" runAs="portfolio agent" present={{ fleet: true }} /> : null}
      <HaltBanner kind="call-failed" stage="routing write" failedCall={`routing write as ${a.principal ?? "an unrecorded principal"}`}
                  detail={`${refused} ${outcome}`} />
    </div>
  );
}

/** AC-21 (10/24): a live press takes about two minutes (serverless start), so the press first shows the newest
 * passed refusal recorded at the deployed commit, labelled with its time, commit and run, and offers a live re-run
 * that replaces it when done. With nothing recorded at this commit, the press runs live with an honest wait. */
function useAgentAttemptFlow() {
  const [runId, setRunId] = useState<number | null>(null);
  const [recorded, setRecorded] = useState<AgentAttemptOut | null>(null);
  const [looking, setLooking] = useState(false);
  const start = useAgentAttempt({ mutation: { onSuccess: (res) => setRunId(res.data.run_id) } });
  const result = useAgentAttemptResult({
    params: { run_id: runId ?? 0 },
    query: { enabled: runId !== null, refetchInterval: (q) => (ACTIVE.has(q.state.data?.data.state ?? "queued") ? 2000 : false) },
  });
  const a = result.data?.data;
  const running = start.isPending || (runId !== null && (!a || ACTIVE.has(a.state)));
  const liveDone = a?.state === "done" || a?.state === "failed" ? a : undefined;
  const press = async () => {
    setLooking(true);
    try {
      setRecorded((await agentAttemptLatest()).data);
    } catch {
      setRecorded(null);
      start.mutate();  // nothing recorded at this commit: run it live
    } finally {
      setLooking(false);
    }
  };
  return { press, rerun: () => start.mutate(), looking, running, recorded: liveDone ? null : recorded,
           pending: looking || running, result: liveDone };
}

function RecordedLabel({ a }: { a: AgentAttemptOut }) {
  const where = a.trigger === "gate" ? "the full T5 gate" : "an in-app press";
  return (
    <p className="ffd-sub" data-testid="attempt-recorded">
      Recorded <span className="dc-mono">{a.recorded_at ? shortStamp(a.recorded_at) : "at an unrecorded time"}</span> at{" "}
      <span className="dc-mono">{(a.git_sha ?? "").slice(0, 7)}</span>, run <span className="dc-mono">{a.run_id}</span>, by {where}.
    </p>
  );
}

function rowText(r: RoutingRow): string {
  const rules = r.static_rules.length ? `, ${r.static_rules.length} static rules` : "";
  return `${SOURCE_LABEL[r.deciding_source]}, decline at ${scoreText(r.decline_threshold)}, review at ${scoreText(r.review_threshold)}${rules}`;
}

const NUMBER_WORD: Record<number, string> = { 1: "one", 2: "two", 3: "three", 4: "four", 5: "five" };

/** Beat 4 (FR-4, Genie S10): the scripted authorization's endpoint response now, beside the response
 * recorded when it was picked. Both versions and the outcome words come from those two records. The noun agrees
 * with the approved proposal's segment count (CR-12): the strict rule often routes one segment. */
function nextOneRow(n: InjectOut, segmentCount: number): RailRow {
  const now = n.item.response;
  const issuer = scoreOf(now, "issuer_inhouse")?.score;
  const sameVersion = now.routing_version === n.picked_at.routing_version;
  return {
    label: "The next one",
    children: (
      <span data-testid="next-one">
        {now.recommendation === "approve" ? <strong className="ffd-lead" data-testid="next-title">Recommended for approval. </strong> : null}
        One more authorization from the same {segmentCount === 1 ? "segment" : "segments"}, sent on cue. Issuer model <span className="dc-mono">{issuer === undefined ? null : scoreText(issuer)}</span>.{" "}
        {sameVersion ? null : <>Routing version <span className="dc-mono">{n.picked_at.routing_version}</span>: {n.picked_at.recommendation}. </>}
        {sameVersion ? "Routing version" : "Version"} <span className="dc-mono" data-testid="next-version">{now.routing_version}</span>: {now.recommendation}.
        <span className="ffd-versions" data-testid="next-versions">
          <VersionCell testid="version-recorded" heading="Recorded at pick" v={n.picked_at} />
          <VersionCell testid="version-now" heading="Sent now" v={{
            routing_version: now.routing_version, recommendation: now.recommendation, deciding_source: now.deciding_source,
            deciding_score: scoreOf(now, now.deciding_source === "network_di_rules" ? "network_di" : now.deciding_source)?.score ?? 0,
            decline_threshold: now.decline_threshold, issuer_score: issuer ?? 0,
          }} />
        </span>
      </span>
    ),
    source: <Source source="Model Serving" object="fraud-demo-scoring" asset={{ kind: "endpoint" }} detail="Scripted authorization, scored live by the endpoint." />,
  };
}

/** One side of beat 4: a recorded endpoint response, every figure a field of it. The left side is the version-N
 * response stored in fraud_ops.injector_pick when the record was picked; the right side is the response now. */
function VersionCell({ heading, v, testid }: { heading: string; v: RecordedResponse; testid: string }) {
  return (
    <span className="ffd-version" data-testid={testid} data-version={v.routing_version}>
      <span className="dc-eyebrow">{heading}, routing version <span className="dc-mono">{v.routing_version}</span></span>
      <span>Decided by {SOURCE_LABEL[v.deciding_source]}: <span className="dc-mono">{scoreText(v.deciding_score)}</span> against a decline
        threshold of <span className="dc-mono">{scoreText(v.decline_threshold)}</span>.</span>
      <span>Issuer model <span className="dc-mono">{scoreText(v.issuer_score)}</span>.</span>
      <span>Recommendation: <span data-testid="version-rec">{REC_LABEL[v.recommendation]}</span>.</span>
    </span>
  );
}

function trailRow(t: ProposalOut["trail"][number]) {
  return { seq: t.seq, event: t.event, isAgent: !!t.is_agent, actorIdentity: t.actor_identity ?? undefined, source: t.source,
           time: t.time, contentHash: t.content_hash, check: (t as CheckedTrailRow).check ?? null };
}

/** The thread's runs before the one that produced this proposal: named, and listed only with data sources on. */
function EarlierRuns({ rows, agentName }: { rows: ProposalOut["trail"]; agentName: string }) {
  const revealed = useReveal();
  if (!rows.length) return null;
  return (
    <div className="ffd-earlier" data-testid="earlier-runs">
      <p className="ffd-quiet">
        Earlier runs on this thread: {count(rows.length)} events.
        {revealed ? "" : " Show data sources to list them."}
      </p>
      {revealed ? <FraudTrail agentName={agentName} rows={rows.map(trailRow)} /> : null}
    </div>
  );
}

/** The override record beside the approval (issue #89): who, what the agent recommended, the decision, the reason, when.
 * Read from the record, so a reload shows it too. Overriding never changed routing. */
function OverrideRecordTable({ rows }: { rows: OverrideRecordOut[] }) {
  return (
    <table className="ffd-override-record" data-testid="override-record">
      <caption className="ffd-sub">Overrides on the record. Routing is unchanged by any of them.</caption>
      <thead>
        <tr>
          <th>Recorded by</th>
          <th>Agent recommended</th>
          <th>Decision</th>
          <th>Reason</th>
          <th>When</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((o) => (
          <tr key={o.override_id} data-testid="override-row">
            <td className="dc-mono">{o.recorded_by}</td>
            <td>{o.recommendation}</td>
            <td>{o.decision === "override" ? "Overridden" : o.decision}</td>
            <td>{o.reason}</td>
            <td className="dc-mono">{shortStamp(o.recorded_at)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** A sentence's full stop, added when the server's reason does not end with one. */
const stop = (s: string) => (/[.!?]$/.test(s.trim()) ? s : `${s}.`);

function Proposal({ p, all, live }: { p: ProposalOut; all: readonly ProposalOut[]; live: readonly RoutingRow[] | undefined }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [overrideDone, setOverrideDone] = useState<OverrideOut | null>(null);
  const override = useOverride(p.proposal_id);
  const records = useOverrides();
  const recorded = (records.data?.overrides ?? []).filter((o) => o.proposal_id === p.proposal_id);
  const { data: mine } = useMyRun();
  // The viewer's hat in a run they joined (the server serves that run's proposals to them), or null.
  const hat = useViewerHat();
  // Runs on, and no run of their own: the live record is what they see, so the steer applies (LiveRecordSteer decides).
  const noRunOfTheirs = mine !== undefined && mine !== "off" && mine.state === "none";
  const attempt = useAgentAttemptFlow();
  const [nextOne, setNextOne] = useState<InjectOut | null>(null);
  const refresh = () => {
    qc.invalidateQueries({ queryKey: listProposalsKey() });
    qc.invalidateQueries({ queryKey: getRoutingKey() });
    qc.invalidateQueries({ queryKey: getFeedKey({ limit: 60 }) });
  };
  const inject = useInjectNext({ mutation: { onSuccess: (res) => { setNextOne(res.data); refresh(); } } });
  const approve = useApproveProposal({ mutation: { onSuccess: () => { refresh(); } } });
  const r = p.replay;
  const approved = p.status === "approved";
  // Review M7: a newer draft or moved routing replaces this one; it is shown, never offered for approval.
  const superseded = p.status === "superseded";
  const open = !approved && !superseded;
  // "one segment", "two segments": the count word with the noun, so a one-segment proposal reads right.
  const segments = `${NUMBER_WORD[p.segment_codes.length] ?? String(p.segment_codes.length)} segment${p.segment_codes.length === 1 ? "" : "s"}`;
  const target = p.proposed_rows[0];
  const caughtDelta = r.fraud_caught_proposed - r.fraud_caught_baseline;
  const caught = caughtDelta === 0 ? "unchanged" : `${caughtDelta > 0 ? "up" : "down"} ${count(Math.abs(caughtDelta))}`;
  const loss = r.fraud_loss_delta === 0 ? "unchanged" : `${r.fraud_loss_delta > 0 ? "up" : "down"} ${money(Math.abs(r.fraud_loss_delta), "USD", 0)}`;
  const nextVersion = String(Number(p.current_rows[0]?.version_number ?? "1") + 1);
  const trail = splitTrail(p.trail);

  const decided: RailRow[] = approved && p.approval
    ? [
      {
        label: "Approved",
        children: (
          <>
            By {p.approval.approved_by}, <span className="dc-mono">{shortStamp(p.approval.approved_at)}</span>. Routing version{" "}
            <span className="dc-mono" data-testid="routing-version">{p.applied_routing_version}</span> is live for {segments}.
          </>
        ),
        source: <Source source="Unity Catalog" object={`fraud.rule_version, version ${p.applied_routing_version}`} asset={{ kind: "table", name: "fraud.rule_version" }}
                        detail={`A new version row, written only because approval ${p.approval.approval_id} exists, with the approver's identity on it. The active row in Lakebase follows.`} />,
      },
      {
        label: "The trail",
        children: <>Drafted by the agent. Written as you, through the approval check, with you recorded as approver. Model calls are logged<Revealed> through AI Gateway</Revealed>.</>,
        source: <Source kind="trace" detail="Every model call the agent made routes through AI Gateway and lands in the inference log." />,
      },
      ...(nextOne ? [nextOneRow(nextOne, p.segment_codes.length)] : []),
    ]
    // The "before you approve" line lives on the checkpoint card now (gate 3 CS-2), stated once.
    : [];

  return (
    <>
      <ScreenHead
        eyebrow="Routing proposal"
        title={p.title}
        sub={<>Drafted by the portfolio agent, <span className="dc-mono">{shortStamp(p.created_at)}</span>. Nothing changes until an approver decides.</>}
        aside={
          <>
            <PresenceChip name={p.proposed_by} initials="PA" runAs="portfolio agent" present={{ fleet: true }} />
            <DecisionPill label={approved ? "Approved" : superseded ? "Superseded" : "Awaiting approval"} />
          </>
        }
      />
      <Region id="fraud.proposal">
      <article className="ffd-card ffd-case" data-testid="proposal-card">
        <Rail rows={[
          {
            label: "The pattern",
            children: p.finding,
            // Stored with the proposal: the finding is read from fraud_ops.routing_proposal, not live from the metrics (GAPS 2026-10-24 P1-4).
            source: <RecordSource text="Stored with the proposal" object="fraud_ops.routing_proposal" asset={{ kind: "table", name: "fraud_ops.routing_proposal" }}
                            detail="The finding as the agent recorded it on the proposal, under its own identity." />,
          },
          {
            label: "The change",
            children: (
              <>
                Route the {segments} for {cohortLabel(p.segment_codes)} to the {(SCRIPT_SOURCE_LABEL[target.deciding_source] ?? SOURCE_LABEL[target.deciding_source]).toLowerCase()}, with a decline threshold of{" "}
                <span className="dc-mono">{scoreText(target.decline_threshold)}</span>.
                <table className="ffd-table ffd-change">
                  <thead><tr><th>Segment</th><th>Today</th><th>Proposed</th></tr></thead>
                  <tbody>
                    {p.proposed_rows.map((row) => {
                      const cur = p.current_rows.find((c) => c.segment_code === row.segment_code)!;
                      return (
                        <tr key={row.segment_code}>
                          <td title={row.segment_code}>{segmentShort(row.segment_code)}<Revealed><span className="dc-mono ffd-quiet"> {row.segment_code}</span></Revealed></td>
                          <td>{rowText(cur)}</td>
                          <td>{rowText(row)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </>
            ),
            source: <RecordSource text="Stored with the proposal" object="fraud_ops.routing_proposal" asset={{ kind: "table", name: "fraud_ops.routing_proposal" }}
                            detail={`The proposed rows as ${p.proposed_by} recorded them. Its model calls route through AI Gateway, with Unity Catalog functions as its only tools. It can propose a routing change; it cannot write one.`} />,
          },
          {
            label: `Replay, ${r.window}`,
            children: (
              <>
                <span className="dc-mono" data-testid="replay-net">{count(r.approvals_recovered)}</span> fewer good customers declined, {AGAINST_TODAY}. Fraud caught: {caught}. Fraud loss: {loss}.
              </>
            ),
            source: <RecordSource text="Stored with the proposal" object="fraud_ops.routing_proposal" asset={{ kind: "table", name: "fraud_ops.routing_proposal" }}
                            detail="The replay result as the agent recorded it on the proposal: the proposed routing replayed over labeled outcomes by a Unity Catalog function the agent calls." />,
          },
          ...decided,
          {
            label: "Revenue kept",
            children: (
              <>
                <span className="dc-mono ffd-big" data-testid="revenue-kept">{money(r.revenue_kept, "USD", 0)}</span> over the replay window, from{" "}
                <span className="dc-mono">{count(r.approvals_recovered)}</span> fewer good customers declined at an average recovered ticket of{" "}
                <span className="dc-mono">{money(r.avg_ticket)}</span>. {REVENUE_KEPT_NOTE}
              </>
            ),
            source: <RecordSource text="Stored with the proposal" object="fraud_ops.routing_proposal" asset={{ kind: "table", name: "fraud_ops.routing_proposal" }}
                            detail="Part of the stored replay result: fewer good-customer declines times the average recovered ticket times an assumed 2% interchange rate, minus the fraud-loss change." />,
          },
        ]} />

        <Region id="fraud.checkpoint">
          <div data-testid="checkpoint-card">
            <CheckpointCard
              eyebrow={approved ? "Decided" : superseded ? "Replaced" : "Waiting on you"}
              title={approved ? "Approved, and live" : superseded ? "This draft was replaced" : "Approve this routing change?"}
              subtitle={<>Drafted by {p.proposed_by}. Your approval is recorded under your own identity.</>}
              // The replay figures are on the rail above, with their sources; the card does not repeat them (live audit
              // 10/24 P2: the same three numbers showed twice on one screen).
              facts={[]}
              consequence={open ? <>Applies to new authorizations in {segments} only. Reversible by approving a new version.</> : undefined}
              approve={open ? {
                label: "Approve routing change",
                confirmTitle: "Approve this routing change?",
                confirmBody: <>This writes routing version {nextVersion} for the {segments} above, with you recorded as approver.</>,
                provenance: "Recorded under your own identity.",
                busy: approve.isPending,
                busyLabel: "Approving...",
                status: "Checking your approval",
                onConfirm: () => approve.mutate({ params: { proposal_id: p.proposal_id }, data: { proposal_hash: p.proposal_hash } }),
              } : undefined}
              override={open && OVERRIDE_IS_RECORDED ? {
                label: "Override with reason",
                confirmTitle: "Override the agent's recommendation",
                confirmBody: <>Recorded beside this proposal, append-only. It does not write routing or approve the change.</>,
                provenance: "Recorded under your own identity. Routing is unchanged.",
                busy: override.isPending,
                busyLabel: "Recording...",
                status: "Recording your reason beside this proposal. Routing does not change.",
                onConfirm: (reason: string) => override.mutate({ proposal_hash: p.proposal_hash, reason }, { onSuccess: (o) => setOverrideDone(o) }),
              } : undefined}
              status={approved ? { label: "Approved", tone: "ok" } : superseded ? { label: "Replaced", tone: "risk" } : undefined}
              footer={
                <div className="ffd-actions" data-testid="approval-slot">
                  {/* Directly under the Approve and Override buttons: the refusal, then what a viewer should know before pressing. */}
                  {open ? <MemoryRecall proposalId={p.proposal_id} /> : null}
                  {approve.isError ? <ApiErrorLine error={approve.error} what="The approval did not go through." testId="approve-refusal" /> : null}
                  {open && hat === "auditor" ? <p className="ffd-sub" data-testid="auditor-hint">You joined as auditor, so your approval will be refused.</p> : null}
                  {open && noRunOfTheirs ? <LiveRecordSteer liveRecord /> : null}
                  {approved && p.approval ? (
                    <div className="ffd-approved" data-testid="approved">
                      <PresenceChip name={p.approval.approved_by} runAs="analyst, on behalf of" present={{ you: true }} />
                      <span data-testid="approval-record">Approval is on the record<Revealed>: <span className="dc-mono" data-testid="approval-digest">{p.approval.approval_id}</span></Revealed>.</span>
                      <Button tone="secondary" busy={inject.isPending} busyLabel="Sending..." onClick={() => inject.mutate()} data-testid="inject-next">
                        Send the next authorization
                      </Button>
                      {inject.isPending ? <BusyLine>Sending one authorization to be scored.</BusyLine> : null}
                      <Button tone="tertiary" onClick={() => navigate({ to: "/" })}>Watch it in the feed</Button>
                    </div>
                  ) : superseded ? (
                    <p className="ffd-sub" data-testid="superseded">
                      {stop(p.superseded_reason ?? "A newer draft replaces this one")} Run the agent for a current one.
                    </p>
                  ) : (
                    <>
                      <Button tone="tertiary" busy={attempt.pending} busyLabel="Trying..." data-testid="direct-write" onClick={attempt.press}>
                        Try the write without an approval
                      </Button>
                      {attempt.pending ? <BusyLine>Trying the write as the agent's principal. Nothing is written if it is refused.</BusyLine> : null}
                    </>
                  )}
                  {!approved && coApprovalLine(p.quorum) ? <p className="ffd-sub" data-testid="co-approval-pending">{coApprovalLine(p.quorum)}</p> : null}
                  {overrideDone ? (
                    <p className="ffd-sub" data-testid="override-recorded">
                      Override recorded by {overrideDone.recorded_by}, <span className="dc-mono">{shortStamp(overrideDone.recorded_at)}</span>. Routing is unchanged.
                    </p>
                  ) : null}
                  {override.error instanceof NotConnected ? <p role="alert" className="ffd-sub" data-testid="override-error">Recording an override is not connected yet. Nothing was recorded.</p> : null}
                  {override.isError && !(override.error instanceof NotConnected) ? <ApiErrorLine error={override.error} what="The override was not recorded." words={OVERRIDE_WORDS} testId="override-error" /> : null}
                  {recorded.length ? <OverrideRecordTable rows={recorded} /> : null}
                  {inject.isError ? <ApiErrorLine error={inject.error} what="The authorization was not sent." testId="inject-error" /> : null}
                </div>
              }
            />
          </div>
        </Region>

        <div className="ffd-attempt-slot" data-testid="attempt-slot">
          {attempt.recorded ? (
            <>
              <AttemptResult a={attempt.recorded} />
              <RecordedLabel a={attempt.recorded} />
              {attempt.running ? (
                <p className="ffd-run-state" data-state="running" data-testid="attempt-running">
                  Running again, about two minutes. The agent's principal is trying the write.
                </p>
              ) : (
                <Button tone="tertiary" data-testid="attempt-rerun" onClick={attempt.rerun}>Run again (about two minutes)</Button>
              )}
            </>
          ) : attempt.looking ? (
            <p className="ffd-run-state" data-state="running" data-testid="attempt-looking">Reading the recorded refusal.</p>
          ) : attempt.running ? (
            <p className="ffd-run-state" data-state="running" data-testid="attempt-running">
              The agent's principal is trying the write live. Nothing is recorded for this version yet.
            </p>
          ) : attempt.result?.state === "done" ? (
            <AttemptResult a={attempt.result} />
          ) : attempt.result?.state === "failed" ? (
            <p role="alert" className="ffd-sub">The attempt did not finish, so no refusal is on the record for it.</p>
          ) : null}
        </div>
      </article>
      </Region>

      <Region id="fraud.record" className="ffd-trail">
        <h2 className="ffd-h2">The record</h2>
        <p className="ffd-sub">Every read, model call, approval and write, by the identity that made it.</p>
        <FraudTrail agentName={p.proposed_by} rows={trail.current.map(trailRow)} />
        <EarlierRuns agentName={p.proposed_by} rows={trail.earlier} />
      </Region>
      {approved ? <ChangeDossier p={p} /> : null}
      <EarlierChanges proposals={all} currentId={p.proposal_id} live={live} />
      <AuditorPanel />
    </>
  );
}
