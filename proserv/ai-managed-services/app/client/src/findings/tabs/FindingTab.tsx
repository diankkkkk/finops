/**
 * "Finding" tab — the evidence panel. Summary, the affected-vs-cohort handoff
 * divergence, the key metrics, the root-cause list (gold_finding_root_causes:
 * causes / ruled out / same-tool peer — whatever rows the pipeline
 * produced), and the evidence & lineage caption.
 */
import { useEffect, useState } from 'react';
import { Send } from 'lucide-react';
import { fetchScorecard } from '@/lib/findings';
import { useChart } from '@/lib/useChart';
import { useRules } from '@/lib/useInsights';
import type { ClientScorecard, FindingDetail } from '@/shared/types';

/** Client managers (deduped) owning the clients this finding affects. */
function managersFor(detail: FindingDetail, sc: ClientScorecard[]) {
  const seen = new Map<string, { name: string; email: string }>();
  for (const c of sc) {
    if (!detail.clientsAffected.includes(c.clientName) || !c.managerEmail) continue;
    seen.set(c.managerEmail, { name: c.managerName ?? c.managerEmail, email: c.managerEmail });
  }
  return [...seen.values()];
}

function shareBody(detail: FindingDetail): string {
  const lines = [
    detail.title,
    '',
    detail.summary,
    '',
    `Clients affected: ${detail.clientsAffected.join(', ') || 'Portfolio'}`,
  ];
  if (detail.handoffsPerIncident > 0)
    lines.push(`Handoffs per incident: ${detail.handoffsPerIncident.toFixed(1)} vs ${detail.cohortNorm.toFixed(1)} cohort`);
  if (detail.fcrDelta !== 0)
    lines.push(`First-contact resolution: ${detail.fcrDelta > 0 ? '+' : ''}${detail.fcrDelta.toFixed(1)} pts vs cohort`);
  if (detail.creditsExposedUsd > 0)
    lines.push(`SLA credits exposed: $${Math.round(detail.creditsExposedUsd).toLocaleString()}`);
  if (detail.breachWindowDays != null) lines.push(`SLA breach window: ${detail.breachWindowDays} days`);
  const top = detail.paths[0];
  if (top) {
    lines.push('', `Recommended action: ${top.title}`);
    if (top.expectedImpact) lines.push(`Expected impact: ${top.expectedImpact}`);
    if (top.msaConstraint) lines.push(`MSA/SOW constraint: ${top.msaConstraint}`);
  }
  lines.push('', '— Shared from the Managed Services Intelligence cockpit');
  return lines.join('\n');
}

/** One explanation from gold_finding_root_causes (cause / ruled_out / benchmark). */
type RootCauseRow = {
  finding_id: string;
  kind: 'cause' | 'ruled_out' | 'benchmark';
  rank: number;
  statement: string;
};

const RC_GROUPS: Array<{ kind: RootCauseRow['kind']; label: (pattern: boolean, n: number) => string }> = [
  { kind: 'cause', label: (pattern, n) => (pattern ? 'Why it works' : n === 1 ? 'Likely root cause' : 'Likely root causes') },
  { kind: 'ruled_out', label: () => 'Ruled out' },
  { kind: 'benchmark', label: () => 'Same-tool peer without the problem' },
];

export function FindingTab({ detail }: { detail: FindingDetail }) {
  const [scorecard, setScorecard] = useState<ClientScorecard[]>([]);
  const [shared, setShared] = useState<string | null>(null);
  const rules = useRules();
  const slaPri = rules?.sla_tracked_priority != null ? `P${rules.sla_tracked_priority}` : "tracked-priority";
  useEffect(() => {
    fetchScorecard().then(setScorecard).catch(() => {});
  }, []);
  const managers = managersFor(detail, scorecard);
  const share = () => {
    const to = managers.map((m) => m.email).join(',');
    const subject = detail.title;
    window.location.href = `mailto:${to}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(shareBody(detail))}`;
    setShared(managers.length ? managers.map((m) => m.name).join(', ') : 'your email client');
  };
  const divergent =
    detail.handoffsPerIncident > 0 && detail.cohortNorm > 0;
  const rc = useChart<RootCauseRow>('finding_root_causes');
  const rootCauses = (rc.rows ?? []).filter((r) => r.finding_id === detail.findingId);
  const isPattern = detail.severity?.toLowerCase() === 'pattern';
  return (
    <div className="space-y-6 max-w-2xl">
      <p className="text-sm leading-relaxed text-foreground">{detail.summary}</p>

      {/* Metric row */}
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
        {divergent && (
          <Metric
            label="Handoffs / incident"
            value={detail.handoffsPerIncident.toFixed(1)}
            sub={`vs ${detail.cohortNorm.toFixed(1)} cohort`}
            emphasize
          />
        )}
        {detail.fcrDelta !== 0 && (
          <Metric
            label="First-contact resolution"
            value={`${detail.fcrDelta > 0 ? '+' : ''}${detail.fcrDelta.toFixed(1)} pts`}
            sub="vs cohort median"
          />
        )}
        {detail.creditsExposedUsd > 0 && (
          <Metric
            label="Credits exposed"
            value={
              '$' +
              Number(detail.creditsExposedUsd).toLocaleString(undefined, {
                maximumFractionDigits: 0,
              })
            }
          />
        )}
        {detail.breachWindowDays !== null && (
          <Metric
            label="Breach window"
            value={`${detail.breachWindowDays} days`}
            sub={`${detail.rootCause?.breachClient ? `${detail.rootCause.breachClient} ` : ''}${slaPri} SLA`}
            danger
          />
        )}
        {detail.escalatingWeeks > 0 && (
          <Metric
            label="Escalating"
            value={`${detail.escalatingWeeks} wks`}
          />
        )}
      </div>

      {/* Handoff divergence bar — affected vs cohort */}
      {divergent && (
        <div className="rounded-xl border border-border bg-card p-4 space-y-3">
          <div className="text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground">
            Handoff Divergence
          </div>
          <DivergenceBar
            label="Affected clients"
            value={detail.handoffsPerIncident}
            max={Math.max(detail.handoffsPerIncident, detail.cohortNorm) * 1.1}
            color="var(--accent)"
          />
          <DivergenceBar
            label="Cohort norm"
            value={detail.cohortNorm}
            max={Math.max(detail.handoffsPerIncident, detail.cohortNorm) * 1.1}
            color="color-mix(in oklch, var(--primary) 45%, var(--muted))"
          />
        </div>
      )}

      {/* Root causes — rows from gold_finding_root_causes, grouped by kind.
          The pipeline decides which explanations exist; the UI just renders them. */}
      {RC_GROUPS.map(({ kind, label }) => {
        const rows = rootCauses.filter((r) => r.kind === kind);
        if (!rows.length) return null;
        return (
          <div key={kind} className="space-y-2">
            <div className="text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground">
              {label(isPattern, rows.length)}
            </div>
            <ul
              className={`space-y-1.5 text-sm list-disc pl-5 ${kind === 'cause' ? 'text-foreground' : 'text-muted-foreground'}`}
            >
              {rows.map((r) => (
                <li key={r.rank}>{r.statement}</li>
              ))}
            </ul>
          </div>
        );
      })}

      {/* Evidence & lineage */}
      <div className="rounded-lg border border-border bg-muted/40 px-4 py-3 text-xs text-muted-foreground leading-relaxed">
        <span className="font-semibold text-foreground">Evidence &amp; lineage.</span>{' '}
        Computed from the {detail.domain} gold tables
        {detail.clientsAffected.length > 0
          ? ` across ${detail.clientsAffected.length} client${detail.clientsAffected.length === 1 ? '' : 's'}`
          : ''}
        ; the headline and summary are AI-narrated from those figures only. Every read
        is tenant-scoped through Unity Catalog; cross-client comparison uses
        normalized benchmark views only.
      </div>

      <div className="space-y-2">
        <button
          onClick={share}
          className="inline-flex items-center gap-2 rounded-full px-4 py-2 text-sm font-medium"
          style={{ background: 'var(--primary)', color: 'var(--primary-foreground)' }}
        >
          <Send className="size-4" /> Share with Client Manager
        </button>
        <div className="text-xs text-muted-foreground">
          {shared
            ? `Email drafted to ${shared}.`
            : managers.length
              ? `To: ${managers.map((m) => m.name).join(', ')}`
              : null}
        </div>
      </div>
    </div>
  );
}

function Metric({
  label,
  value,
  sub,
  emphasize,
  danger,
}: {
  label: string;
  value: string;
  sub?: string;
  emphasize?: boolean;
  danger?: boolean;
}) {
  return (
    <div className="rounded-lg border border-border bg-card px-3 py-2.5">
      <div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
        {label}
      </div>
      <div
        className={`display text-xl font-semibold ${
          danger ? 'text-destructive' : emphasize ? 'text-[var(--accent)]' : 'text-foreground'
        }`}
      >
        {value}
      </div>
      {sub && <div className="text-[11px] text-muted-foreground">{sub}</div>}
    </div>
  );
}

function DivergenceBar({
  label,
  value,
  max,
  color,
}: {
  label: string;
  value: number;
  max: number;
  color: string;
}) {
  const pct = Math.min(100, (value / max) * 100);
  return (
    <div className="flex items-center gap-3 text-sm">
      <span className="w-32 shrink-0 text-muted-foreground">{label}</span>
      <div className="flex-1 h-5 rounded-md bg-muted relative overflow-hidden">
        <div
          className="h-full rounded-md transition-all"
          style={{ width: `${pct}%`, background: color }}
        />
      </div>
      <span className="w-10 text-right font-mono tabular-nums">{value.toFixed(1)}</span>
    </div>
  );
}
