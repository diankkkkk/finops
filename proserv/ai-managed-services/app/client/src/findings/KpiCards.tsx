/**
 * The four portfolio KPI tiles at the top of the Briefing — SLA attainment,
 * open backlog, first-contact resolution, cost to serve. Each shows a headline
 * number + one plain-English comparison line (red when unfavourable, green
 * when favourable, neutral for a fact) + one context line. The label tooltip
 * defines the metric. Values come from /api/findings/summary (computed off the scorecard).
 *
 * They tick live when the agent's commit_remediation fires dataMutated — only
 * the tiles whose value moved pulse.
 */
import { usePulseOnChange } from '@/lib/usePulseOnChange';
import type { FindingsSummary } from '@/shared/types';
import { useRules } from '@/lib/useInsights';

const pct = (n: number) => `${n.toFixed(1)}%`;
const usd2 = (n: number) =>
  '$' +
  n.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

type Tone = 'bad' | 'good' | 'neutral';

/** Backlog trend at the clients named in open findings (latest complete week vs N weeks earlier). */
function backlogLine(s: FindingsSummary | null): { text: string; tone: Tone } {
  if (!s || s.backlogTrendPct == null || !s.backlogTrendWeeks) return { text: '', tone: 'neutral' };
  const p = s.backlogTrendPct;
  const dir = p > 0 ? `Up ${p}%` : p < 0 ? `Down ${Math.abs(p)}%` : 'Flat';
  return {
    text: `${dir} over ${s.backlogTrendWeeks} weeks at clients with open findings`,
    tone: p > 0 ? 'bad' : p < 0 ? 'good' : 'neutral',
  };
}

function fcrLine(s: FindingsSummary | null): { text: string; tone: Tone } {
  if (!s || !s.fcrBenchmarkClient || s.fcrBenchmarkPct == null) return { text: '', tone: 'neutral' };
  const gap = Math.round((s.fcrBenchmarkPct - s.fcrPct) * 10) / 10;
  if (gap <= 0) return { text: `At or above best-in-class ${s.fcrBenchmarkClient} (${pct(s.fcrBenchmarkPct)})`, tone: 'good' };
  return { text: `${gap.toFixed(1)} pts behind best-in-class ${s.fcrBenchmarkClient} (${pct(s.fcrBenchmarkPct)})`, tone: 'bad' };
}

export function KpiCards({ summary }: { summary: FindingsSummary | null }) {
  const s = summary;
  const hw = useRules()?.health_window_days;
  const window = hw != null ? `last ${hw} days` : 'current window';
  const bl = backlogLine(s);
  const fl = fcrLine(s);
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 sm:gap-4">
      <Tile
        label="Open backlog"
        hint="Open incidents across all clients right now"
        value={s ? s.openBacklog.toLocaleString() : '—'}
        pulseKey={s?.openBacklog ?? 0}
        delta={bl.text}
        tone={bl.tone}
        context={s?.backlogWorstClients ? `Largest backlogs: ${s.backlogWorstClients.replace(' + ', ', ')}` : ''}
      />
      <Tile
        label="First-contact resolution"
        hint={`Share of incidents resolved on first contact, average across clients (${window})`}
        value={s ? pct(s.fcrPct) : '—'}
        pulseKey={s?.fcrPct ?? 0}
        delta={fl.text}
        tone={fl.tone}
        context={s ? `Clients with no open findings average ${pct(s.fcrCohortPct)}` : ''}
      />
      <Tile
        label="Cost to serve"
        hint={`Delivery cost per incident, across all clients (${window})`}
        value={s ? usd2(s.costToServePerTicketUsd) : '—'}
        pulseKey={s?.costToServePerTicketUsd ?? 0}
        delta={
          s?.costToServeWorstClient && s.costToServeWorstUsd != null
            ? `Highest: ${s.costToServeWorstClient} at ${usd2(s.costToServeWorstUsd)}`
            : ''
        }
        tone="neutral"
        context={`Per incident · ${window}`}
      />
    </div>
  );
}

function Tile({
  label,
  hint,
  value,
  pulseKey,
  delta,
  tone,
  context,
}: {
  label: string;
  hint: string;
  value: string;
  pulseKey: number;
  delta: string;
  tone: Tone;
  context: string;
}) {
  const toneCls =
    tone === 'bad'
      ? 'text-[var(--severity-danger)]'
      : tone === 'good'
        ? 'text-[var(--success-subtle-foreground)]'
        : 'text-foreground';
  const pulse = usePulseOnChange(pulseKey);
  return (
    <div
      className={`rounded-xl border border-border bg-card p-4 sm:p-5 transition-shadow ${
        pulse ? 'animate-pulse-ring' : ''
      }`}
    >
      <div className="text-[11px] sm:text-xs font-medium text-muted-foreground" title={hint}>
        {label}
      </div>
      <div className="mt-1 display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground">
        {value}
      </div>
      {delta && (
        <div className={`mt-2 text-xs font-medium ${toneCls}`}>
          {delta}
        </div>
      )}
      {context && <div className="text-xs text-muted-foreground">{context}</div>}
    </div>
  );
}
