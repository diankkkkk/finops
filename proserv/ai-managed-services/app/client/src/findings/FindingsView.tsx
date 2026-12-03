/**
 * Findings — the primary operational surface of the Service Delivery cockpit.
 *
 * Ian works the ranked portfolio findings here; the agent's commit_remediation
 * writes (decision + escalation + tasks) land live via the dataMutated bus.
 * Not a dense table — a stack of ranked finding cards above the portfolio
 * client scorecard, so a screenshot reads as "a service-delivery cockpit".
 *
 * - KPI tiles (open findings · clients at risk · credits exposed · remediation
 *   tasks) load from /api/findings/summary and tick on agent writes.
 * - Scorecard panel (7 clients) → clicking a client filters the findings list.
 * - Status tabs (All / Open / In remediation / Concluded).
 * - Clicking a finding opens the drawer; selection is URL-synced (?finding=).
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useSearchParams } from 'react-router';
import { ArrowRight, Clock } from 'lucide-react';
import {
  fetchFindings,
  fetchFindingsSummary,
  fetchScorecard,
} from '@/lib/findings';
import { dataMutated } from '@/lib/events';
import { SeverityBadge } from '@/shared/badges';
import type {
  Finding,
  FindingStatus,
  FindingsSummary,
  ClientScorecard,
} from '@/shared/types';
import { aiPrescription } from './recommendations';
import { KpiCards } from './KpiCards';
import { AskGenieButton } from '@/chat/AskGenieButton';
import { usePageAssistant } from '@/chat/pageContext';
import { titleCase } from '@/lib/titleCase';
import { ScorecardPanel } from './ScorecardPanel';
import { FindingDrawer } from './FindingDrawer';
import { useScanContext } from '@/lib/useChart';
import { useAppMode } from '@/lib/live';

const STATUS_TABS: { key: FindingStatus | 'all'; label: string }[] = [
  { key: 'all', label: 'All' },
  { key: 'open', label: 'Open' },
  { key: 'in_remediation', label: 'In remediation' },
  { key: 'concluded', label: 'Concluded' },
];

const usd = (n: number) =>
  '$' + Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 });

export function FindingsView() {
  const [params, setParams] = useSearchParams();
  const selectedFinding = params.get('finding');
  const clientFilter = params.get('client');
  const [statusTab, setStatusTab] = useState<FindingStatus | 'all'>('all');
  const { scanTime } = useScanContext();

  const [findings, setFindings] = useState<Finding[]>([]);
  const [summary, setSummary] = useState<FindingsSummary | null>(null);
  const [scorecard, setScorecard] = useState<ClientScorecard[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    const status = statusTab === 'all' ? undefined : statusTab;
    fetchFindings({ status, client: clientFilter ?? undefined })
      .then(setFindings)
      .catch((e) => setError(String(e?.message ?? e)));
    fetchFindingsSummary().then(setSummary).catch(() => {});
    fetchScorecard().then(setScorecard).catch(() => {});
  }, [statusTab, clientFilter]);

  useEffect(() => {
    load();
  }, [load]);

  // `#findings` (e.g. Clients → Findings) jumps to the findings list once it
  // has rendered — once per navigation, so live refreshes don't re-scroll.
  const location = useLocation();
  const findingsRef = useRef<HTMLDivElement | null>(null);
  const scrolledFor = useRef<string | null>(null);
  useEffect(() => {
    if (location.hash !== '#findings' || scrolledFor.current === location.key) return;
    if (!findings.length && !error) return;
    scrolledFor.current = location.key;
    requestAnimationFrame(() =>
      findingsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
    );
  }, [location.hash, location.key, findings, error]);

  // Live refresh when the agent commits a remediation.
  useEffect(() => dataMutated.subscribe(load), [load]);

  const setFinding = (id: string | null) => {
    setParams((p) => {
      const next = new URLSearchParams(p);
      if (id) next.set('finding', id);
      else next.delete('finding');
      return next;
    });
  };

  const setClient = (client: string | null) => {
    setParams((p) => {
      const next = new URLSearchParams(p);
      if (client) next.set('client', client);
      else next.delete('client');
      return next;
    });
  };

  const sorted = useMemo(() => {
    const rank: Record<string, number> = { HIGH: 0, MEDIUM: 1, LOW: 2, pattern: 3 };
    return [...findings].sort(
      (a, b) => (rank[a.severity] ?? 9) - (rank[b.severity] ?? 9),
    );
  }, [findings]);

  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10 space-y-6">
        <div className="flex items-start justify-between gap-3 flex-wrap">
          <div>
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--severity-danger)] mb-1">
              {briefingDate(scanTime)}
            </div>
            <div className="flex items-center gap-3">
              <div className="display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground">
                Weekly Briefing
              </div>
              <AskGenieButton
                question={
                  summary
                    ? `Walk me through this week's briefing (${briefingDate(scanTime)}): SLA attainment ${summary.slaAttainmentPct}%, ${summary.openFindings} open findings, ${summary.clientsAtRisk} clients at risk, ${usd(summary.creditsExposed)} in service credits exposed, FCR ${summary.fcrPct}% vs cohort ${summary.fcrCohortPct}%. What changed and what needs my attention first?`
                    : `Walk me through this week's briefing: what changed and what needs my attention first?`
                }
                context={`persona=delivery_manager; genie_space=delivery; open_findings=${sorted
                  .filter((f) => f.status !== 'concluded')
                  .map((f) => `${f.findingId} "${f.title}" (${f.severity}, credits $${Math.round(f.creditsExposedUsd)}, clients ${f.clientsAffected.join(' | ') || 'none'})`)
                  .join('; ') || 'none loaded'}. Lead with the open findings: call get_finding_detail for the top one or two by exposure; use query_data space=delivery for week-over-week changes.`}
              />
            </div>
          </div>
        </div>

        <KpiCards summary={summary} />

        {error && (
          <div className="rounded-lg border border-destructive/40 bg-destructive/5 px-4 py-3 text-sm text-destructive">
            {error}
          </div>
        )}

        <ScorecardPanel
          rows={scorecard}
          selected={clientFilter}
          onSelect={setClient}
        />

        <div
          ref={findingsRef}
          id="findings"
          className="display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground scroll-mt-4"
        >
          Actionable Findings
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {STATUS_TABS.map((t) => (
            <button
              key={t.key}
              onClick={() => setStatusTab(t.key)}
              className={`px-3 py-1.5 rounded-full text-xs font-medium border transition-colors ${
                statusTab === t.key
                  ? 'bg-foreground text-background border-foreground'
                  : 'border-border text-muted-foreground hover:text-foreground'
              }`}
            >
              {t.label}
            </button>
          ))}
          {clientFilter && (
            <button
              onClick={() => setClient(null)}
              className="px-3 py-1.5 rounded-full text-xs font-medium border border-border text-muted-foreground hover:text-foreground"
            >
              Client: {clientFilter} ✕
            </button>
          )}
        </div>

        <div className="space-y-3">
          {sorted.length === 0 && !error && (
            <div className="rounded-xl border border-border bg-card px-4 py-10 text-center text-sm text-muted-foreground">
              No findings in this view.
            </div>
          )}
          {sorted.map((f) => (
            <FindingCard key={f.findingId} finding={f} onOpen={setFinding} />
          ))}
        </div>

        <AskBar />
      </div>

      <FindingDrawer
        id={selectedFinding}
        open={!!selectedFinding}
        onOpenChange={(o) => !o && setFinding(null)}
      />
    </div>
  );

  /**
   * Finding card, v3 layout: a three-column "happening → cost → action" flow
   * so the card reads top-to-bottom as a story. Every value is a live field on
   * the finding; the Review button (or
   * the card) opens the finding drawer, where approval happens.
   */
  function FindingCard({
    finding: f,
    onOpen,
  }: {
    finding: Finding;
    onOpen: (id: string) => void;
  }) {
    const confidence = Math.round((f.confidence ?? 0) * 100);
    const rx = aiPrescription(f);
    // The concrete action is AI-generated (gold_findings.recommended_action),
    // same as the title/summary. Fall back to the top path or the derived
    // prescription only if it's missing.
    const action = f.recommendedAction ?? f.topAction ?? rx.primary;
    // Live mode only: marker from the latest reconcile event (finding_events).
    const modeInfo = useAppMode();
    const latestScan = modeInfo?.mode === 'live' ? modeInfo.scanTs : null;
    const marker =
      latestScan && f.scanEvent === 'absent'
        ? { label: 'Not seen in latest scan', cls: 'border-border bg-muted text-muted-foreground' }
        : latestScan && f.scanEventTs === latestScan && f.scanEvent === 'new'
          ? { label: 'New this scan', cls: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300' }
          : latestScan && f.scanEventTs === latestScan && f.scanEvent === 'changed'
            ? { label: 'Changed since last scan', cls: 'border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300' }
            : null;
    const accent =
      f.severity === 'pattern'
        ? 'border-l-[var(--success-subtle-foreground)]'
        : f.severity === 'MEDIUM'
          ? 'border-l-[var(--warning-subtle-foreground)]'
          : f.severity === 'LOW'
            ? 'border-l-[var(--muted-foreground)]'
            : 'border-l-[var(--severity-danger)]';

    // Status pill: breach window if we have one, else escalating/pattern.
    const pill =
      f.breachWindowDays != null
        ? `${sevWord(f.severity)} · SLA breach in ${f.breachWindowDays} days`
        : f.escalatingWeeks > 1
          ? `${sevWord(f.severity)} · escalating ${f.escalatingWeeks} wks`
          : sevWord(f.severity);

    // Cost column adapts: show $ exposure when there is one, otherwise lead
    // with the metric that defines the finding (FCR gap or handoff gap).
    const hasCredits = f.creditsExposedUsd > 0;
    const costBig = hasCredits
      ? usd(f.creditsExposedUsd)
      : f.fcrDelta !== 0
        ? `${f.fcrDelta > 0 ? '+' : ''}${f.fcrDelta} pts`
        : `${f.handoffsPerIncident}`;
    const costSub = hasCredits
      ? `at risk across ${f.clientsAffected.length || 'several'} client${f.clientsAffected.length === 1 ? '' : 's'}`
      : f.fcrDelta !== 0
        ? 'first-contact resolution vs cohort'
        : 'handoffs per incident';

    return (
      <div
        className={`w-full rounded-xl border border-border bg-card overflow-hidden border-l-[3px] ${accent} ${marker && f.scanEvent === 'absent' ? 'opacity-60' : ''}`}
      >
        {/* header */}
        <div className="flex items-start gap-3 px-4 sm:px-6 py-3.5 border-b border-border">
          <div className="flex items-start gap-2 min-w-0 mr-auto">
            <span className="mt-0.5 shrink-0">
              <SeverityBadge severity={f.severity} />
            </span>
            <h3 className="text-base font-semibold text-foreground leading-snug">
              {titleCase(f.title)}
            </h3>
            {marker && (
              <span
                className={`mt-0.5 shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-medium ${marker.cls}`}
                title={f.scanEventReason ?? (f.lastSeenAt ? `Last seen ${new Date(f.lastSeenAt).toUTCString().slice(0, 16)}` : undefined)}
              >
                {marker.label}
              </span>
            )}
          </div>
          <span
            className={`inline-flex items-center gap-2 shrink-0 rounded-full px-3 py-1 text-xs font-semibold ${
              f.severity === 'pattern'
                ? 'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]'
                : f.severity === 'MEDIUM'
                  ? 'bg-[var(--warning-subtle)] text-[var(--warning-subtle-foreground)]'
                  : f.severity === 'LOW'
                    ? 'bg-[var(--muted)] text-[var(--muted-foreground)]'
                    : 'bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]'
            }`}
          >
            {f.breachWindowDays != null && <Clock className="size-3.5" />}
            {pill}
          </span>
          <AskGenieButton
            size="sm"
            question={`Tell me more about the finding "${titleCase(f.title)}"${f.clientsAffected.length ? ` (${f.clientsAffected.join(', ')})` : ''}: ${pill}${hasCredits ? `, ${usd(f.creditsExposedUsd)} in credits at risk` : ''}. What's driving it, and is "${action}" the right fix?`}
            context={`persona=delivery_manager; finding_id=${f.findingId}; finding_title="${f.title}"; clients=${f.clientsAffected.join(' | ') || 'none'}. Call get_finding_detail(finding_id) first and answer from it (MODE D); query_data space=delivery only for a metric it lacks.`}
          />
        </div>

        {/* flow: happening → cost → action */}
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_28px_1fr_28px_1.15fr]">
          {/* 1 — what's happening */}
          <div className="px-4 sm:px-6 py-5 border-b lg:border-b-0 border-border">
            <ColKey>What&apos;s happening</ColKey>
            <p className="text-sm leading-relaxed text-muted-foreground">
              {f.summary}
            </p>
            {f.handoffsPerIncident > 0 && (
              <div className="mt-4 text-xs text-muted-foreground">
                Handoffs per incident
                <DotRow
                  label="Now"
                  value={f.handoffsPerIncident}
                  danger
                />
                <DotRow label="Typical" value={f.cohortNorm} />
              </div>
            )}
          </div>

          <Arrow />

          {/* 2 — what it costs */}
          <div className="px-4 sm:px-6 py-5 border-b lg:border-b-0 border-border">
            <ColKey>What it costs</ColKey>
            <div
              className={`display text-3xl font-semibold leading-none ${hasCredits ? 'text-[var(--severity-danger)]' : 'text-foreground'}`}
            >
              {costBig}
            </div>
            <div className="text-xs text-muted-foreground mt-1.5 mb-3">
              {costSub}
            </div>
            {hasCredits && f.fcrDelta !== 0 && (
              <div className="text-sm text-muted-foreground">
                First-contact resolution{' '}
                <b className="text-[var(--severity-danger)]">
                  {f.fcrDelta > 0 ? '+' : ''}
                  {f.fcrDelta} pts
                </b>
              </div>
            )}
            {f.clientsAffected.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {f.clientsAffected.map((c) => (
                  <span
                    key={c}
                    className="px-2 py-0.5 rounded border border-border text-[11px] text-foreground bg-background"
                  >
                    {c}
                  </span>
                ))}
              </div>
            )}
          </div>

          <Arrow />

          {/* 3 — what to do */}
          <div className="px-4 sm:px-6 py-5 bg-muted/30 lg:border-l border-border">
            <ColKey>What to do this week</ColKey>
            <div className="text-[15px] font-semibold text-foreground leading-snug mb-2">
              {action}
            </div>
            {f.expectedImpact && (
              <div className="text-sm text-[var(--success-subtle-foreground)] leading-relaxed mb-2">
                Expected: {f.expectedImpact}
              </div>
            )}
            {confidence > 0 && (
              <div className="text-xs text-muted-foreground mb-3.5">
                <b className="text-foreground">{confidence}%</b> evidence for the top action
                {rx.benchmark && <> · {rx.benchmark}</>}
              </div>
            )}
            <button
              onClick={() => onOpen(f.findingId)}
              className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-[var(--primary)] text-[var(--primary-foreground)] py-2 font-semibold text-sm hover:opacity-90"
            >
              Review <ArrowRight className="size-4" />
            </button>
          </div>
        </div>
      </div>
    );
  }
}

/** Column eyebrow label used in the finding card's three panels. */
function ColKey({ children }: { children: React.ReactNode }) {
  return (
    <div className="text-[11px] font-semibold uppercase tracking-[0.1em] text-muted-foreground mb-2.5">
      {children}
    </div>
  );
}

/** The → connector between flow columns (hidden when columns stack). */
function Arrow() {
  return (
    <div className="hidden lg:flex items-center justify-center text-muted-foreground/40 text-lg">
      →
    </div>
  );
}

/** A labelled row of squares visualizing a handoff count against a baseline. */
function DotRow({
  label,
  value,
  danger,
}: {
  label: string;
  value: number;
  danger?: boolean;
}) {
  const n = Math.max(0, Math.min(5, Math.round(value)));
  return (
    <div className="flex items-center gap-1.5 mt-1.5">
      <span className="w-14 shrink-0">{label}</span>
      {Array.from({ length: Math.max(n, 1) }).map((_, i) => (
        <span
          key={i}
          className={`size-3 rounded-[3px] inline-block ${
            danger ? 'bg-[var(--severity-danger)]' : 'bg-muted-foreground/50'
          }`}
        />
      ))}
      <b
        className={`ml-1 ${danger ? 'text-[var(--severity-danger)]' : 'text-foreground'}`}
      >
        {value}
      </b>
    </div>
  );
}

/** Severity → sentence-case word for the status pill. */
function sevWord(sev: string): string {
  if (sev === 'HIGH') return 'High';
  if (sev === 'MEDIUM') return 'Medium';
  if (sev === 'LOW') return 'Low';
  return 'Pattern';
}


/** Neutral starters (no presupposed conclusion); the segment name comes from config. */
function starterQuestions(segment: string | null): string[] {
  return [
    segment
      ? `How do ${segment} handoffs per incident compare with the cohort?`
      : 'How do handoffs per incident compare with the cohort?',
    'Which clients differ most from their cohort on FCR?',
    'Which clients have the most open backlog?',
  ];
}

/** Registers the briefing's starters with the docked assistant (page-aware). */
function AskBar() {
  const { segment } = useScanContext();
  usePageAssistant({ label: 'Weekly briefing', starters: starterQuestions(segment) });
  return null;
}

function briefingDate(scanTime: Date | null): string {
  if (!scanTime) return '';
  return scanTime.toLocaleDateString('en-US', {
    timeZone: 'UTC',
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  });
}

