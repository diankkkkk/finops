/**
 * "Remediation" tab — Recommended Actions ranked by EVIDENCE: each path's
 * real metric share (gold_remediation_paths.evidence_pct, via
 * /api/charts/remediation_evidence) — no cadence groups, no invented
 * confidence score. Plus — after the agent's commit_remediation —
 * the created remediation tasks, the raised escalation, and the briefing
 * status. The "Draft this week's remediation" button hands off to the agent.
 */
import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, MessageSquare, Send } from 'lucide-react';
import { dockController } from '@/chat/dockController';
import type { ClientScorecard, FindingDetail, RemediationPath, RemediationTask } from '@/shared/types';
import { approveAction, fetchScorecard } from '@/lib/findings';
import { dataMutated } from '@/lib/events';
import { useChart } from '@/lib/useChart';
import { TaskControls, TaskStatusPill } from '@/tasks/TaskControls';

type EvidenceRow = {
  path_id: string;
  finding_id: string;
  evidence_pct: number | null;
  evidence_label: string | null;
  timeframe: string | null;
};
type RankedPath = { path: RemediationPath; ev: EvidenceRow | null };
type CoverageRow = {
  finding_id: string;
  cause_key: string;
  statement: string;
  evidence_pct: number | null;
  status: string;
  gap_reason: string | null;
};

type TargetRow = {
  benchmark_client: string;
  benchmark_design: string;
  client_name: string;
  intake_design: string;
  itsm_tool: string;
  hpi: number;
  benchmark_hpi: number;
  hpi_gap: number;
  fcr_pct: number | null;
  fcr_gap_pts: number | null;
  incidents_in_window: number;
  window_days: number;
  avoidable_handoffs: number;
  is_affected: boolean;
  rank: number;
};

const CADENCE_STYLE: Record<string, string> = {
  'DO NOW': 'bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]',
  'IN PARALLEL': 'bg-[var(--warning-subtle)] text-[var(--warning-subtle-foreground)]',
  'Q4 PROGRAM': 'bg-[var(--info-subtle)] text-[var(--info-subtle-foreground)]',
};

export function RemediationTab({ detail }: { detail: FindingDetail }) {
  const evRes = useChart<EvidenceRow>('remediation_evidence');
  const evById = new Map((evRes.rows ?? []).map((r) => [r.path_id, r]));
  // Top 3 paths by evidence share; paths without evidence sort last.
  const ranked: RankedPath[] = detail.paths
    .map((path) => ({ path, ev: evById.get(path.pathId) ?? null }))
    .sort((a, b) => (b.ev?.evidence_pct ?? -1) - (a.ev?.evidence_pct ?? -1))
    .slice(0, 3);
  // Causes the playbook doesn't cover (no play, or the data doesn't support it).
  const covRes = useChart<CoverageRow>('playbook_coverage');
  const gaps = (covRes.rows ?? []).filter(
    (r) => r.finding_id === detail.findingId && r.status !== 'covered',
  );
  // Hidden agent context for the action buttons (chat/hiddenContext.ts): the
  // finding id + which button was clicked, so the agent never has to match by
  // title or ask for an id. See MODE B / "REMEDIATION BUTTONS" in serviceops.ts.
  const actionCtx = (action: string, client?: string) =>
    `persona=delivery_manager; finding_id=${detail.findingId}; finding_title="${detail.title}"; ` +
    `clients=${detail.clientsAffected.join(' | ') || 'none'}; button=${action}; ` +
    (client
      ? action.endsWith('briefing')
        ? `briefing_client=${client}; `
        : `escalation_client=${client}; `
      : '') +
    `on_screen_ranked_paths=${ranked.map((r) => r.path.pathId).join(',') || 'none'}. ` +
    `Source: the Remediation tab of this finding.`;
  const shownPathIds = new Set(ranked.map((r) => r.path.pathId));
  const otherTasks = detail.tasks.filter((t) => !t.pathId || !shownPathIds.has(t.pathId));
  return (
    <div className="space-y-6 max-w-2xl">
      {/* Recommended actions — ranked by the evidence behind each path.
          (Was Do now / In parallel / Defer from hard-coded cadence labels —
          removed 2026-10-20; the Cadence component is kept below for restore.) */}
      {ranked.length > 0 && (
        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-[0.15em] text-[var(--severity-danger)]">
            Recommended Actions
          </div>
          <div className="text-xs text-muted-foreground">
            Ranked by evidence — the share of the problem the targeted root cause explains. Approve an action to create its remediation task.
          </div>
          <div className="rounded-xl border border-border bg-card divide-y divide-border">
            {ranked.map((r) => (
              <EvidenceAction
                key={r.path.pathId}
                path={r.path}
                ev={r.ev}
                task={detail.tasks.find((t) => t.pathId === r.path.pathId) ?? null}
                onApprove={async () => {
                  await approveAction(detail.findingId, r.path.pathId);
                  dataMutated.emit();
                }}
              />
            ))}
          </div>
          {detail.expectedImpact && (
            <div className="text-xs text-muted-foreground">
              <span className="font-semibold text-[var(--success-subtle-foreground)]">
                Expected impact:
              </span>{' '}
              {detail.expectedImpact}
              {detail.breachWindowDays != null && ` · SLA floor reached in about ${detail.breachWindowDays} days at the current trend`}
            </div>
          )}
        </div>
      )}

      {/* Playbook gaps — a cause with no matching action is shown, never silently dropped */}
      {gaps.length > 0 && (
        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground">
            Not Covered by the Playbook
          </div>
          <div className="text-xs text-muted-foreground">
            {ranked.length === 0
              ? 'No recommended action yet — these root causes have no matching playbook action.'
              : 'These root causes have no matching playbook action.'}
          </div>
          <ul className="rounded-xl border border-dashed border-border divide-y divide-border">
            {gaps.map((g) => (
              <li key={`${g.cause_key}-${g.statement}`} className="px-4 py-3 text-sm space-y-0.5">
                <div className="text-foreground">{g.statement}</div>
                {g.gap_reason && <div className="text-xs text-muted-foreground">{g.gap_reason}</div>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Where to apply it — pattern findings: comparable clients ranked by avoidable handoffs */}
      {detail.severity === 'pattern' && <WhereToApply />}

      {/* Escalations + customer briefings are per affected client — one row
          each, soonest breach first. */}
      {detail.severity !== 'pattern' && detail.clientsAffected.length > 0 && (
        <ClientActions
          detail={detail}
          run={(kind, c) => {
            // Every Prepare is a fresh chat; approval happens inside it.
            const prompt =
              kind === 'escalation'
                ? `Prepare an escalation for "${detail.title}" to the ${c} account team — draft it for my review before anything is sent.`
                : `Draft a customer briefing for ${c} on "${detail.title}" — editable, for my review before it goes out.`;
            dockController.newAndSend(prompt, actionCtx(`prepare_${kind}`, c));
          }}
        />
      )}

      {/*
        HIDDEN 2026-10-20 — "Ranked Remediation Paths" commented out (not deleted).
        Confidence scores use invented weights and the cadence labels
        (DO NOW / IN PARALLEL / Q4 PROGRAM) are hard-coded in the pipeline.
        To restore: uncomment this block (PathCard + CADENCE_STYLE are kept below).

      <div className="space-y-3">
        <div className="text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground">
          Ranked Remediation Paths
        </div>
        {detail.paths.length === 0 && (
          <div className="text-sm text-muted-foreground">
            No remediation paths on file for this finding.
          </div>
        )}
        {detail.paths.map((p, i) => (
          <PathCard key={p.pathId} path={p} rank={i} />
        ))}
      </div>
      */}

      {/* Tasks for actions outside the top 3 shown above (e.g. created in chat). */}
      {otherTasks.length > 0 && (
        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground">
            Other Remediation Tasks
          </div>
          <ul className="rounded-xl border border-border bg-card divide-y divide-border">
            {otherTasks.map((t) => (
              <li key={t.id} className="px-4 py-3 flex items-center gap-3 text-sm">
                <span className="font-medium flex-1 min-w-0">{t.title}</span>
                <span className="text-xs text-muted-foreground">{t.effort}</span>
                <TaskStatusPill status={t.status} />
                <TaskControls task={t} compact />
              </li>
            ))}
          </ul>
        </div>
      )}

      {detail.escalations.length > 0 && (
        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground">
            Escalations Raised
          </div>
          {detail.escalations.map((e) => (
            <div key={e.id} className="rounded-xl border border-border bg-card p-4 space-y-2">
              <div className="flex items-center gap-2 flex-wrap text-sm">
                <span className="font-medium">{e.clientName}</span>
                <span className="rounded-full px-2 py-0.5 text-[11px] bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]">
                  {e.priority} · {e.slaCount} SLAs
                </span>
                {e.breachWindowDays !== null && (
                  <span className="text-xs text-destructive">
                    breaches in {e.breachWindowDays}d
                  </span>
                )}
                <span className="ml-auto rounded-full px-2 py-0.5 text-[11px] bg-muted text-foreground">
                  {e.status}
                </span>
              </div>
              <p className="text-sm text-muted-foreground whitespace-pre-wrap leading-relaxed">
                {e.body}
              </p>
            </div>
          ))}
        </div>
      )}

      {(detail.briefings ?? []).length > 0 && (
        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground">
            Customer Briefings Approved
          </div>
          {detail.briefings.map((b) => (
            <div key={b.id} className="rounded-xl border border-border bg-card p-4 space-y-2">
              <div className="flex items-center gap-2 text-sm">
                <span className="font-medium">{b.clientName}</span>
                <span className="ml-auto rounded-full px-2 py-0.5 text-[11px] bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]">
                  {b.status}
                </span>
              </div>
              <p className="text-sm text-muted-foreground whitespace-pre-wrap leading-relaxed">{b.body}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}


function EvidenceAction({
  path,
  ev,
  task,
  onApprove,
}: RankedPath & { task: RemediationTask | null; onApprove: () => Promise<void> }) {
  const pct = ev?.evidence_pct;
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  return (
    <div className="px-4 py-3 flex items-start gap-3">
      <div className="w-20 shrink-0 text-center">
        <div className="text-lg font-semibold leading-none text-foreground font-mono">
          {pct != null ? `${Math.round(pct)}%` : '—'}
        </div>
        <div className="text-[10px] uppercase tracking-[0.12em] text-muted-foreground mt-1">
          evidence
        </div>
      </div>
      <div className="min-w-0 flex-1">
        <div className="text-sm text-foreground">{path.title}</div>
        {ev?.evidence_label && pct != null && (
          <div className="text-xs text-muted-foreground mt-0.5">
            {Math.round(pct)}% {ev.evidence_label}
          </div>
        )}
        <div className="text-xs text-muted-foreground mt-0.5">
          {[path.expectedImpact, path.effort, ev?.timeframe].filter(Boolean).join(' · ')}
        </div>
        {path.msaConstraint && (
          <div className="text-xs text-muted-foreground mt-0.5">
            <span className="font-semibold text-foreground">MSA/SOW:</span> {path.msaConstraint}
          </div>
        )}
        {err && <div className="text-xs text-destructive mt-1">{err}</div>}
        {task && (
          <div className="mt-2 flex items-center gap-2 flex-wrap rounded-md bg-muted/40 px-2 py-1.5">
            <span className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">Task</span>
            <TaskStatusPill status={task.status} />
            <TaskControls task={task} />
          </div>
        )}
      </div>
      <div className="shrink-0 pt-0.5 text-right">
        {task ? (
          <>
            <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]">
              <CheckCircle2 className="size-3.5" /> Approved
            </span>
          </>
        ) : (
          <button
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setErr(null);
              try {
                await onApprove();
              } catch {
                setErr("Couldn't approve — try again.");
              } finally {
                setBusy(false);
              }
            }}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-[var(--severity-danger)] text-white text-xs font-semibold hover:opacity-90 disabled:opacity-50"
          >
            <CheckCircle2 className="size-3.5" /> {busy ? 'Approving…' : 'Approve'}
          </button>
        )}
      </div>
    </div>
  );
}

// Kept for restore — the old Do now / In parallel / Defer row (hard-coded cadence).
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function Cadence({
  label,
  tone,
  path,
}: {
  label: string;
  tone: 'danger' | 'warning' | 'info';
  path: RemediationPath | null;
}) {
  const dot =
    tone === 'danger'
      ? 'bg-[var(--severity-danger)]'
      : tone === 'warning'
        ? 'bg-[var(--warning-subtle-foreground)]'
        : 'bg-[var(--info-subtle-foreground)]';
  return (
    <div className="px-4 py-3 flex items-start gap-3">
      <span className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground w-20 shrink-0 pt-0.5">
        {label}
      </span>
      <span className={`mt-1 size-2 rounded-full shrink-0 ${dot}`} />
      <div className="min-w-0 flex-1">
        <div className="text-sm text-foreground">
          {path ? path.title : <span className="text-muted-foreground">—</span>}
        </div>
        {path && (
          <div className="text-xs text-muted-foreground mt-0.5">
            {path.expectedImpact} · {path.effort} · {(path.confidence * 100).toFixed(0)}% confidence
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * Each action hands the request to the assistant in the chat dock (which does
 * the write). The button confirms the hand-off ("Sent to assistant") so it
 * never looks unresponsive; results land on this tab via dataMutated.
 */
export function ActionButton({
  label,
  onClick,
  primary,
  approve,
}: {
  label: string;
  onClick: () => void;
  primary?: boolean;
  approve?: boolean;
}) {
  const [sent, setSent] = useState(false);
  useEffect(() => {
    if (!sent) return;
    const t = window.setTimeout(() => setSent(false), 2500);
    return () => window.clearTimeout(t);
  }, [sent]);
  const base =
    'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all active:scale-95 cursor-pointer disabled:cursor-default';
  const style = primary
    ? 'bg-[var(--primary)] text-[var(--primary-foreground)] hover:opacity-90 shadow-sm'
    : approve
      ? 'border border-[var(--success-subtle-foreground)]/50 bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)] hover:border-[var(--success-subtle-foreground)] shadow-sm'
      : 'border border-border text-foreground hover:border-foreground/40';
  return (
    <button
      disabled={sent}
      onClick={() => {
        setSent(true);
        onClick();
      }}
      className={`${base} ${style}`}
    >
      {sent ? (
        <><Send className="size-3.5" /> Sent to assistant</>
      ) : (
        <>
          {approve && <CheckCircle2 className="size-3.5" />}
          {label}
        </>
      )}
    </button>
  );
}

// Kept for restore — referenced only by the commented-out ranked-paths block above.
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function PathCard({ path: p, rank }: { path: RemediationPath; rank: number }) {
  const cadence = CADENCE_STYLE[p.recommendation.toUpperCase()] ?? 'bg-muted text-foreground';
  const letter = String.fromCharCode(65 + rank); // A, B, C
  return (
    <div className="rounded-xl border border-border bg-card p-4 space-y-2">
      <div className="flex items-start gap-3">
        <div
          className="size-7 rounded-lg flex items-center justify-center shrink-0 text-sm font-semibold"
          style={{ background: 'var(--muted)', color: 'var(--foreground)' }}
        >
          {letter}
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${cadence}`}>
              {p.recommendation}
            </span>
            <span className="text-xs text-muted-foreground">{p.effort}</span>
            <span className="text-xs text-muted-foreground">
              {(p.confidence * 100).toFixed(0)}% confidence
            </span>
          </div>
          <div className="text-sm font-medium mt-1">{p.title}</div>
        </div>
      </div>
      {/* confidence bar */}
      <div className="h-1.5 rounded-full bg-muted overflow-hidden">
        <div
          className="h-full rounded-full"
          style={{ width: `${p.confidence * 100}%`, background: 'var(--primary)' }}
        />
      </div>
      <div className="text-sm text-muted-foreground">
        <span className="font-medium text-foreground">Impact:</span> {p.expectedImpact}
      </div>
      {p.addressesRootCause && (
        <div className="text-xs text-muted-foreground">{p.addressesRootCause}</div>
      )}
      {p.msaConstraint && (
        <div className="text-xs rounded-md bg-muted/60 px-3 py-2 text-muted-foreground">
          <span className="font-semibold text-foreground">MSA/SOW:</span> {p.msaConstraint}
        </div>
      )}
    </div>
  );
}

/** Comparable clients (same practice + ITSM tool, different intake design) ranked
 *  by the handoffs they would avoid at the benchmark's rate — gold_pattern_targets. */
function WhereToApply() {
  const { rows, error } = useChart<TargetRow>('pattern_targets');
  if (error || !rows || rows.length === 0) return null;
  const b = rows[0];
  return (
    <div className="space-y-2">
      <div className="text-xs font-semibold uppercase tracking-[0.15em] text-[var(--severity-danger)]">
        Where to Apply It
      </div>
      <div className="text-xs text-muted-foreground">
        Clients on the same ITSM tool ({b.itsm_tool}) in the same practice without a {b.benchmark_design} intake,
        ranked by handoffs avoided over the last {b.window_days} days if they matched {b.benchmark_client}'s{' '}
        {Number(b.benchmark_hpi).toFixed(2)} handoffs per incident. Arithmetic on observed values, not a forecast.
      </div>
      <div className="rounded-xl border border-border bg-card overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-[10px] uppercase tracking-[0.1em] text-muted-foreground bg-muted/50">
              <th className="text-left font-semibold px-3 py-2">Client</th>
              <th className="text-right font-semibold px-3 py-2">Handoffs / inc.</th>
              <th className="text-right font-semibold px-3 py-2">FCR gap</th>
              <th className="text-right font-semibold px-3 py-2">Avoidable handoffs</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows.map((r) => (
              <tr key={r.client_name}>
                <td className="px-3 py-2 text-foreground">
                  {r.client_name}
                  <span className="text-xs text-muted-foreground"> · {r.intake_design}</span>
                  {r.is_affected && (
                    <span className="ml-1.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-[var(--severity-danger)]">
                      flagged
                    </span>
                  )}
                </td>
                <td className="px-3 py-2 text-right tabular-nums">
                  {Number(r.hpi).toFixed(2)}
                  <span className="text-xs text-muted-foreground"> (+{Number(r.hpi_gap).toFixed(2)})</span>
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-muted-foreground">
                  {r.fcr_gap_pts == null ? '—' : `${Number(r.fcr_gap_pts) > 0 ? '−' : '+'}${Math.abs(Number(r.fcr_gap_pts)).toFixed(1)} pts`}
                </td>
                <td className="px-3 py-2 text-right tabular-nums font-medium">
                  {Number(r.avoidable_handoffs).toLocaleString()}
                  <span className="text-xs text-muted-foreground"> / {r.incidents_in_window} inc.</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="text-[11px] text-muted-foreground">
        "Flagged" clients also have an open handoff finding.
      </div>
    </div>
  );
}

/** One row per affected client: SLA position, then its escalation and its
 *  customer briefing — each Prepare / Approve, or a done chip. Sorted by days
 *  to the SLA floor (soonest first) from the client scorecard. */
type Kind = 'escalation' | 'briefing';
function ClientActions({
  detail,
  run,
}: {
  detail: FindingDetail;
  run: (kind: Kind, client: string) => void;
}) {
  // Clicked Prepare this session, before the server-side draft record is
  // refetched (it lands when the turn finishes).
  const [justPrepared, setJustPrepared] = useState<Set<string>>(new Set());
  const draftFor = (kind: Kind, name: string) =>
    (detail.drafts ?? []).find((d) => d.kind === kind && d.clientName === name) ?? null;
  const prepared = (kind: Kind, name: string) => {
    const d = draftFor(kind, name);
    if (d) return () => dockController.openConversation(d.conversationId);
    if (justPrepared.has(`${kind}|${name}`)) return () => dockController.open();
    return null;
  };
  const prepare = (kind: Kind, name: string) => {
    setJustPrepared((s) => new Set(s).add(`${kind}|${name}`));
    run(kind, name);
  };
  const [scorecard, setScorecard] = useState<ClientScorecard[]>([]);
  useEffect(() => {
    const load = () => fetchScorecard().then(setScorecard).catch(() => {});
    load();
    return dataMutated.subscribe(load);
  }, []);
  const rows = useMemo(() => {
    const byName = new Map(scorecard.map((c) => [c.clientName, c]));
    return detail.clientsAffected
      .map((name) => ({
        name,
        sc: byName.get(name) ?? null,
        esc: detail.escalations.find((e) => e.clientName === name && e.status !== 'closed') ?? null,
        brief: (detail.briefings ?? []).find((b) => b.clientName === name) ?? null,
      }))
      .sort(
        (a, b) =>
          (a.sc?.breachWindowDays ?? Infinity) - (b.sc?.breachWindowDays ?? Infinity) ||
          (a.sc?.slaAttainmentPct ?? 100) - (b.sc?.slaAttainmentPct ?? 100),
      );
  }, [scorecard, detail]);
  return (
    <div className="space-y-2">
      <div className="text-xs font-semibold uppercase tracking-[0.15em] text-[var(--severity-danger)]">
        Escalations &amp; Briefings by Client
      </div>
      <div className="text-xs text-muted-foreground">
        This finding affects {detail.clientsAffected.length} client
        {detail.clientsAffected.length === 1 ? '' : 's'}. Each gets its own escalation to its account team and its own
        customer briefing — soonest SLA breach first.
      </div>
      <ul className="rounded-xl border border-border bg-card divide-y divide-border">
        {rows.map(({ name, sc, esc, brief }, i) => (
          <li key={name} className="px-4 py-3 space-y-2 text-sm">
            <div>
              <span className="font-medium text-foreground">{name}</span>
              {i === 0 && sc?.breachWindowDays != null && (
                <span className="ml-2 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]">
                  Soonest breach
                </span>
              )}
              {sc && (
                <span className="ml-2 text-xs text-muted-foreground">
                  SLA {sc.slaAttainmentPct}%
                  {sc.breachWindowDays != null ? ` · floor in ~${sc.breachWindowDays}d` : ' · no breach clock'}
                </span>
              )}
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              <ActionCell
                label="Escalation"
                done={esc ? (esc.status === 'raised' ? 'Escalated' : `Escalation ${esc.status}`) : null}
                onResume={prepared('escalation', name)}
                onPrepare={() => prepare('escalation', name)}
              />
              <ActionCell
                label="Customer briefing"
                done={brief ? 'Briefing approved' : null}
                onResume={prepared('briefing', name)}
                onPrepare={() => prepare('briefing', name)}
              />
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** One client action: Prepare (fresh chat) → Prepared (resume that chat to
 *  approve, or ask it to redraft) → done chip once approved. */
function ActionCell({
  label,
  done,
  onPrepare,
  onResume,
}: {
  label: string;
  done: string | null;
  onPrepare: () => void;
  onResume: (() => void) | null;
}) {
  return (
    <div className="flex items-center gap-2 rounded-lg bg-muted/40 px-3 py-2">
      <span className="text-xs font-medium text-muted-foreground flex-1">{label}</span>
      {done ? (
        <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]">
          <CheckCircle2 className="size-3.5" /> {done}
        </span>
      ) : onResume ? (
        <button
          onClick={onResume}
          title="Back to the chat with this draft — approve it there"
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-[var(--severity-danger)] text-[var(--severity-danger)] bg-card text-xs font-semibold hover:bg-[var(--danger-subtle)]"
        >
          <MessageSquare className="size-3.5" /> Prepared
        </button>
      ) : (
        <button
          onClick={onPrepare}
          className="px-2.5 py-1 rounded-md bg-[var(--severity-danger)] text-white text-xs font-semibold hover:opacity-90"
        >
          Prepare
        </button>
      )}
    </div>
  );
}
