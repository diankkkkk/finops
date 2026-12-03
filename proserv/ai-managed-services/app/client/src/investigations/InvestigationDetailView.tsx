/**
 * Investigation workspace — the full-page view behind "Open investigation".
 *
 * Layout mirrors the reference app:
 *   - back link + "02 · Investigation workspace" eyebrow + title + one-line thesis
 *   - 4 stat tiles (handoffs · mttr_h · escalations · credits)
 *   - Exhibit 1: backlog vs cohort · Exhibit 2: FCR vs FS cohort (per-client bars)
 *   - Record spine (append-only decision thread) with Accept / four-eyes actions
 *   - Evidence · X-ray governance panel (UC OBO reads, AI-Gateway model,
 *     append-only writes, audit id, value-if-actioned, send-to)
 *   - follow-up ask bar (reactive path → chat dock)
 *
 * Data: fetchFinding(:id) for the finding + paths + decision log, fetchScorecard
 * for the per-client FCR/backlog bars and this client's dwell/handoffs. Every
 * figure is computed: cohort = median of unaffected clients, peer = the
 * finding's benchmark client, focus = the breach client (else first affected),
 * send-to = the focus client's manager from the scorecard.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useParams, useNavigate } from 'react-router';
import { ArrowLeft, ArrowRight } from 'lucide-react';
import { fetchFinding, fetchScorecard } from '@/lib/findings';
import { dataMutated } from '@/lib/events';
import { dockController } from '@/chat/dockController';
import type { FindingDetail, ClientScorecard } from '@/shared/types';
import { titleCase } from '@/lib/titleCase';
import { TaskControls, TaskStatusPill } from '@/tasks/TaskControls';

export function InvestigationDetailView() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [finding, setFinding] = useState<FindingDetail | null>(null);
  const [scorecard, setScorecard] = useState<ClientScorecard[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    if (!id) return;
    fetchFinding(id)
      .then(setFinding)
      .catch((e) => setError(String(e?.message ?? e)));
    fetchScorecard().then(setScorecard).catch(() => {});
  }, [id]);
  useEffect(() => load(), [load]);
  useEffect(() => dataMutated.subscribe(load), [load]);

  const focusClient =
    finding?.rootCause?.breachClient ?? finding?.clientsAffected?.[0] ?? null;
  const focus = useMemo(
    () => scorecard.find((c) => c.clientName === focusClient) ?? null,
    [scorecard, focusClient],
  );
  const cohortFcr = useMemo(() => {
    const xs = scorecard
      .filter((c) => !c.isAffected)
      .map((c) => c.fcrPct)
      .sort((a, b) => a - b);
    if (!xs.length) return null;
    const m = Math.floor(xs.length / 2);
    return Number((xs.length % 2 ? xs[m] : (xs[m - 1] + xs[m]) / 2).toFixed(1));
  }, [scorecard]);
  const peer = useMemo(() => {
    const named = finding?.rootCause?.benchmarkClient;
    return named ? (scorecard.find((c) => c.clientName === named) ?? null) : null;
  }, [scorecard, finding]);

  if (error) {
    return (
      <div className="h-full flex items-center justify-center text-sm text-destructive">
        {error}
      </div>
    );
  }
  if (!finding) {
    return (
      <div className="h-full flex items-center justify-center text-sm text-muted-foreground">
        Loading…
      </div>
    );
  }

  const dwell = focus?.dwellHours ?? null;
  // Thesis: built only from computed figures; falls back to the AI summary.
  const parts: string[] = [];
  if (focus && dwell != null)
    parts.push(
      `${focus.clientName} dwell ${dwell}h${
        peer && peer.clientName !== focus.clientName ? ` vs ${peer.dwellHours}h at ${peer.clientName}` : ''
      }.`,
    );
  if (focus && cohortFcr != null) {
    const d = Number((focus.fcrPct - cohortFcr).toFixed(1));
    parts.push(
      `FCR ${focus.fcrPct}% is ${Math.abs(d)} pts ${d < 0 ? 'below' : 'above'} the cohort median (${cohortFcr}%).`,
    );
  }
  const thesis = parts.length ? parts.join(' ') : finding.summary;

  const askPrompt = `Open the investigation: ${finding.title}. What are the key metrics behind it, and which remediation path is recommended?`;

  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10 space-y-5">
        {/* header */}
        <div>
          <button
            onClick={() => navigate('/investigations')}
            className="inline-flex items-center gap-1 text-sm font-semibold text-[var(--severity-danger)] hover:opacity-80 mb-1"
          >
            <ArrowLeft className="size-4" /> Investigations
          </button>
          <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)]">
            02 · Investigation workspace
          </div>
          <h1 className="display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground mt-1 mb-2 max-w-3xl">
            {titleCase(finding.title)}
          </h1>
          <p className="text-muted-foreground max-w-3xl">{thesis}</p>
        </div>

        {/* stat tiles */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
          <Stat label="handoffs" value={finding.handoffsPerIncident.toFixed(1)} />
          <Stat label="mttr_h" value={dwell != null ? dwell.toFixed(1) : '—'} />
          <Stat
            label="escalating_wks"
            value={String(finding.escalatingWeeks)}
            danger={finding.escalatingWeeks > 0}
          />
          <Stat label="credits" value={compactUsd(finding.creditsExposedUsd)} />
        </div>

        {/* exhibits */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 sm:gap-4">
          <Panel eyebrow="Exhibit 1" title="Backlog vs cohort">
            <BacklogVsCohort scorecard={scorecard} focusClient={focusClient} />
          </Panel>
          <Panel eyebrow="Exhibit 2" title="FCR vs cohort">
            <FcrBars
              scorecard={scorecard}
              focusClient={focusClient}
              cohortFcr={cohortFcr}
            />
          </Panel>
        </div>

        {/* remediation tasks — the approved actions being worked */}
        {finding.tasks.length > 0 && (
          <Panel eyebrow="Remediation tasks" title="">
            <ul className="divide-y divide-border -mt-1">
              {finding.tasks.map((t) => (
                <li key={t.id} className="py-2 flex items-center gap-3 flex-wrap text-sm">
                  <span className={`flex-1 min-w-[180px] ${t.status === 'done' ? 'text-muted-foreground line-through' : 'text-foreground'}`}>
                    {t.title}
                  </span>
                  {t.effort && <span className="text-xs text-muted-foreground">{t.effort}</span>}
                  <TaskStatusPill status={t.status} />
                  <TaskControls task={t} compact />
                </li>
              ))}
            </ul>
          </Panel>
        )}

        {/* record spine + evidence */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 sm:gap-4">
          <Panel eyebrow="Record spine · append only" title="">
            <RecordSpine finding={finding} />
          </Panel>
          <Panel eyebrow="Evidence · X-ray" title="">
            <EvidenceXray finding={finding} focus={focus} focusClient={focusClient} />
          </Panel>
        </div>

        {/* follow-up ask bar */}
        <button
          onClick={() => dockController.newAndSend(askPrompt)}
          className="w-full flex items-center gap-2 rounded-xl border border-border bg-card px-4 py-3 text-left hover:border-foreground/30 transition-colors"
        >
          <span className="text-sm text-muted-foreground flex-1">
            Ask a follow-up — reactive path
          </span>
          <span className="size-7 rounded-full flex items-center justify-center bg-[var(--severity-danger)] text-white shrink-0">
            <ArrowRight className="size-4" />
          </span>
        </button>
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────────────────────── sub-parts

function Stat({
  label,
  value,
  danger,
}: {
  label: string;
  value: string;
  danger?: boolean;
}) {
  return (
    <div className="rounded-xl border border-border bg-card p-4 sm:p-5">
      <div className="text-xs font-mono text-muted-foreground">{label}</div>
      <div
        className={`mt-1 display text-3xl font-semibold tracking-tight ${danger ? 'text-[var(--severity-danger)]' : 'text-foreground'}`}
      >
        {value}
      </div>
    </div>
  );
}

function Panel({
  eyebrow,
  title,
  children,
}: {
  eyebrow: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-border bg-card p-4 sm:p-5">
      <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)]">
        {eyebrow}
      </div>
      {title && (
        <div className="text-base font-semibold text-foreground mt-0.5 mb-3">
          {titleCase(title)}
        </div>
      )}
      {!title && <div className="mb-3" />}
      {children}
    </div>
  );
}

/** Exhibit 1 — open backlog per client, focus client highlighted. */
function BacklogVsCohort({
  scorecard,
  focusClient,
}: {
  scorecard: ClientScorecard[];
  focusClient: string | null;
}) {
  const rows = [...scorecard].sort((a, b) => b.openBacklog - a.openBacklog);
  const max = Math.max(1, ...rows.map((r) => r.openBacklog));
  if (!rows.length)
    return <div className="text-sm text-muted-foreground">No data.</div>;
  return (
    <div className="space-y-2">
      {rows.map((r) => {
        const isFocus = r.clientName === focusClient;
        return (
          <div key={r.clientName} className="grid grid-cols-[9rem_1fr_auto] items-center gap-2">
            <span
              className={`text-xs truncate ${isFocus ? 'font-semibold text-foreground' : 'text-muted-foreground'}`}
            >
              {r.clientName}
            </span>
            <div className="h-2.5 rounded-full bg-muted overflow-hidden">
              <div
                className="h-full rounded-full"
                style={{
                  width: `${(r.openBacklog / max) * 100}%`,
                  background: r.isAffected
                    ? 'var(--severity-danger)'
                    : 'var(--success-subtle-foreground)',
                }}
              />
            </div>
            <span className="text-xs tabular-nums text-right w-10">
              {r.openBacklog}
            </span>
          </div>
        );
      })}
    </div>
  );
}

/** Exhibit 2 — FCR per client, red below cohort / green at-or-above. */
function FcrBars({
  scorecard,
  focusClient,
  cohortFcr,
}: {
  scorecard: ClientScorecard[];
  focusClient: string | null;
  cohortFcr: number | null;
}) {
  const rows = [...scorecard].sort((a, b) => a.tier - b.tier || a.fcrPct - b.fcrPct);
  const max = Math.max(100, ...rows.map((r) => r.fcrPct));
  if (!rows.length)
    return <div className="text-sm text-muted-foreground">No data.</div>;
  return (
    <div className="space-y-2">
      {rows.map((r) => {
        const good = cohortFcr == null || r.fcrPct >= cohortFcr;
        const isFocus = r.clientName === focusClient;
        return (
          <div key={r.clientName} className="grid grid-cols-[9rem_1fr_auto] items-center gap-2">
            <span
              className={`text-xs truncate ${isFocus ? 'font-semibold text-foreground' : 'text-muted-foreground'}`}
            >
              {r.clientName}
            </span>
            <div className="h-2.5 rounded-full bg-muted overflow-hidden">
              <div
                className="h-full rounded-full"
                style={{
                  width: `${(r.fcrPct / max) * 100}%`,
                  background: good
                    ? 'var(--success-subtle-foreground)'
                    : 'var(--severity-danger)',
                }}
              />
            </div>
            <span className="text-xs tabular-nums text-right w-12">
              {r.fcrPct}%
            </span>
          </div>
        );
      })}
    </div>
  );
}

/** Record spine — the append-only decision thread. Static intake + evidence +
 *  recommendation beats, then any committed decision-log entries. */
function RecordSpine({ finding }: { finding: FindingDetail }) {
  const topPath = [...finding.paths].sort((a, b) => b.confidence - a.confidence)[0];
  const confidence = Math.round((finding.confidence ?? 0) * 100);
  const beats = [
    {
      title: 'Portfolio scan intake',
      body: topPath
        ? `Proactive finding from the overnight scan; top-action evidence ${confidence}% (${topPath.title}).`
        : 'Proactive finding from the overnight scan.',
    },
    {
      title: 'Evidence from gold',
      body: `Computed from the gold tables, read through Unity Catalog under the caller's identity. Domain: ${finding.domain}.`,
    },
    {
      title: 'Recommendation',
      body: topPath
        ? [topPath.title, topPath.msaConstraint].filter(Boolean).join('. ')
        : finding.summary,
    },
    ...finding.decisionLog.map((d) => ({
      title: d.action,
      body: `${d.notes ?? ''}${d.by ? ` — ${d.by}` : ''}`,
    })),
  ];
  return (
    <div className="flex flex-col h-full">
      <ol className="space-y-3 flex-1">
        {beats.map((b, i) => (
          <li key={i} className="flex gap-3">
            <span className="mt-1 size-2.5 rounded-full bg-[var(--severity-danger)] shrink-0" />
            <div>
              <div className="text-sm font-semibold text-foreground">
                {b.title}
              </div>
              {b.body && (
                <div className="text-xs text-muted-foreground leading-snug mt-0.5">
                  {b.body}
                </div>
              )}
            </div>
          </li>
        ))}
      </ol>
      <div className="flex items-center gap-2 mt-4">
        <button
          onClick={() =>
            dockController.newAndSend(
              `Draft the change for the top evidence-ranked action on "${finding.title}"${topPath ? ` (${topPath.title})` : ''} for ${finding.clientsAffected.join(', ') || 'the affected clients'}. Prepare it for my review.`,
            )
          }
          className="flex-1 truncate px-3 py-2 rounded-lg border border-border text-sm text-foreground hover:border-foreground/40 transition-colors text-left"
        >
          Draft the top action for review
        </button>
        <button
          onClick={() =>
            dockController.newAndSend(
              `Accept the recommendation for "${finding.title}" with four-eyes approval and write the decision back to the record.`,
            )
          }
          className="px-4 py-2 rounded-lg bg-[var(--success-subtle-foreground)] text-white text-sm font-semibold hover:opacity-90 shrink-0"
        >
          Accept · four-eyes
        </button>
      </div>
    </div>
  );
}

/** Evidence X-ray — the governance read-out. */
function EvidenceXray({
  finding,
  focus,
  focusClient,
}: {
  finding: FindingDetail;
  focus: ClientScorecard | null;
  focusClient: string | null;
}) {
  const rows: Array<[string, React.ReactNode]> = [
    ['Reads', 'Unity Catalog, on behalf of the signed-in user'],
    ['Narration', 'ai_query over the computed evidence only (gold_findings)'],
    ['Writes', 'Append-only decision log (Lakebase)'],
  ];
  return (
    <div className="space-y-3 text-sm">
      {rows.map(([k, v]) => (
        <div key={k}>
          <span className="text-foreground font-medium">{k}:</span>{' '}
          <span className="text-foreground">{v}</span>
        </div>
      ))}
      <div className="text-xs text-muted-foreground pt-1">
        {finding.decisionLog.length} decision{finding.decisionLog.length === 1 ? '' : 's'} recorded · domain {finding.domain}
      </div>
      {finding.expectedImpact && (
        <div className="text-sm text-foreground pt-1">
          Value if actioned: {finding.expectedImpact}
        </div>
      )}
      {focus?.managerName && (
        <div className="text-sm text-foreground">
          Send to: {focus.managerName}, Client Manager · {focusClient}
        </div>
      )}
    </div>
  );
}

const compactUsd = (n: number) =>
  '$' +
  new Intl.NumberFormat(undefined, {
    notation: 'compact',
    maximumFractionDigits: 0,
  }).format(n);
