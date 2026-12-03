/**
 * The portfolio client scorecard — one compact CARD per client, laid out in a
 * responsive grid (1 col mobile → 2 → 3 on wide) so the full 31-client book
 * fits without a long scroll. Header controls: Status filter (counts per
 * status) and a Show 3 / 9 / All toggle (default 3). Health pill + handoffs/incident · FCR% · credits
 * $, with a bar width ∝ credits exposed. Click a client → filters findings.
 */
import { useMemo, useState } from 'react';
import { usePulseOnChange } from '@/lib/usePulseOnChange';
import { HealthBadge, TierBadge } from '@/shared/badges';
import type { ClientScorecard, HealthStatus } from '@/shared/types';
import { useRules } from '@/lib/useInsights';
import { AskGenieButton } from '@/chat/AskGenieButton';

const usd = (n: number) =>
  '$' + Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 });

/** Accounts that need attention sort + show first. */
const NEEDS_ATTENTION = new Set(['at_risk', 'watch']);

const STATUS_ORDER: HealthStatus[] = ['at_risk', 'watch', 'healthy', 'benchmark'];
const STATUS_LABEL: Record<HealthStatus, string> = {
  at_risk: 'At risk',
  watch: 'Watch',
  healthy: 'Healthy',
  benchmark: 'Benchmark',
};
type ShowCount = 3 | 9 | 'all';

export function ScorecardPanel({
  rows,
  selected,
  onSelect,
}: {
  rows: ClientScorecard[];
  selected: string | null;
  onSelect: (client: string | null) => void;
}) {
  const [show, setShow] = useState<ShowCount>(3);
  const [status, setStatus] = useState<HealthStatus | 'all'>('all');
  const hw = useRules()?.health_window_days;
  const maxCredits = Math.max(1, ...rows.map((r) => r.creditsExposedUsd));

  // At-risk/watch first (then by credits exposed) so the accounts that need
  // action lead.
  const sorted = useMemo(() => {
    return [...rows].sort((a, b) => {
      const aa = NEEDS_ATTENTION.has(a.healthStatus) ? 0 : 1;
      const bb = NEEDS_ATTENTION.has(b.healthStatus) ? 0 : 1;
      if (aa !== bb) return aa - bb;
      return b.creditsExposedUsd - a.creditsExposedUsd;
    });
  }, [rows]);

  const counts = useMemo(() => {
    const c: Partial<Record<HealthStatus, number>> = {};
    for (const r of rows) c[r.healthStatus] = (c[r.healthStatus] ?? 0) + 1;
    return c;
  }, [rows]);
  const statuses = STATUS_ORDER.filter((st) => (counts[st] ?? 0) > 0);

  const filtered = status === 'all' ? sorted : sorted.filter((r) => r.healthStatus === status);
  // Keep a selected client visible even if it falls past the cut.
  const visible = useMemo(() => {
    if (show === 'all') return filtered;
    const top = filtered.slice(0, show);
    const sel = filtered.find((r) => r.clientName === selected);
    return sel && !top.includes(sel) ? [...top.slice(0, show - 1), sel] : top;
  }, [filtered, show, selected]);
  const attention = rows.filter((r) => NEEDS_ATTENTION.has(r.healthStatus)).length;

  const seg = (active: boolean) =>
    `px-2.5 py-1 rounded-full transition-colors ${
      active ? 'bg-foreground text-background font-semibold' : 'text-muted-foreground hover:text-foreground'
    }`;

  return (
    <section className="space-y-3">
      <div className="flex items-center gap-3">
        <div className="display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground">
          Portfolio Health
        </div>
        {rows.length > 0 && (
          <AskGenieButton
            question={`Portfolio health across ${rows.length} clients${hw != null ? ` (trailing ${hw} days)` : ''}: ${statuses.map((st) => `${counts[st]} ${STATUS_LABEL[st].toLowerCase()}`).join(', ')}. Attention accounts: ${sorted.filter((r) => NEEDS_ATTENTION.has(r.healthStatus)).slice(0, 8).map((r) => `${r.clientName} (${STATUS_LABEL[r.healthStatus]}, ${usd(r.creditsExposedUsd)} exposed)`).join('; ')}. What's driving the at-risk and watch accounts, and which should I act on first?`}
            context={`persona=delivery_manager; genie_space=delivery; health_window_days=${hw ?? 'n/a'}; attention_clients=${sorted
              .filter((r) => NEEDS_ATTENTION.has(r.healthStatus))
              .map((r) => `${r.clientName} [${r.healthStatus}, tier ${r.tier}, ${r.region}, handoffs ${r.handoffsPerIncident}, FCR ${r.fcrPct}%, credits $${Math.round(r.creditsExposedUsd)}${r.breachWindowDays != null ? `, breach in ${r.breachWindowDays}d` : ''}]`)
              .join('; ') || 'none'}. Use query_data space=delivery (client scorecard / SLA position) for per-client detail; prioritise by credits exposed and breach window.`}
          />
        )}
      </div>
      <div className="rounded-xl border border-border bg-card overflow-hidden">
      <div className="px-4 py-2.5 border-b border-border flex items-center gap-3 flex-wrap">
        <label className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
          Status
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value as HealthStatus | 'all')}
            className="rounded-md border border-border bg-background px-2 py-1 text-xs text-foreground outline-none focus:border-foreground/40"
          >
            <option value="all">All ({rows.length})</option>
            {statuses.map((st) => (
              <option key={st} value={st}>
                {STATUS_LABEL[st]} ({counts[st]})
              </option>
            ))}
          </select>
        </label>
        <div className="inline-flex items-center rounded-full border border-border bg-background p-0.5 text-xs" role="group" aria-label="Clients shown">
          {([3, 9, 'all'] as ShowCount[]).map((n) => (
            <button key={String(n)} onClick={() => setShow(n)} className={seg(show === n)}>
              {n === 'all' ? 'Show all' : `Show ${n}`}
            </button>
          ))}
        </div>
        <span className="ml-auto text-[10px] font-semibold uppercase tracking-[0.15em] text-muted-foreground">
          {visible.length} of {filtered.length} shown · {attention} need attention
          {hw != null ? ` · trailing ${hw}d` : ''}
        </span>
      </div>
      {rows.length === 0 ? (
        <div className="px-4 py-6 text-sm text-muted-foreground text-center">
          No client data yet.
        </div>
      ) : filtered.length === 0 ? (
        <div className="px-4 py-6 text-sm text-muted-foreground text-center">
          No clients with this status.
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-px bg-border">
          {visible.map((r) => (
            <ScorecardCard
              key={r.clientName}
              row={r}
              max={maxCredits}
              isSelected={selected === r.clientName}
              onSelect={() =>
                onSelect(selected === r.clientName ? null : r.clientName)
              }
            />
          ))}
        </div>
      )}
      </div>
    </section>
  );
}

function ScorecardCard({
  row: r,
  max,
  isSelected,
  onSelect,
}: {
  row: ClientScorecard;
  max: number;
  isSelected: boolean;
  onSelect: () => void;
}) {
  const pulse = usePulseOnChange(r.creditsExposedUsd);
  const pct = (r.creditsExposedUsd / max) * 100;
  const barColor =
    r.healthStatus === 'at_risk'
      ? 'var(--accent)'
      : r.healthStatus === 'benchmark'
        ? 'var(--success)'
        : 'color-mix(in oklch, var(--primary) 30%, var(--muted))';
  return (
    <button
      onClick={onSelect}
      className={`text-left px-3.5 py-3 bg-card hover:bg-muted/40 transition-colors ${
        isSelected ? 'bg-muted/60' : ''
      } ${pulse ? 'animate-pulse-row' : ''}`}
    >
      {/* name + health */}
      <div className="flex items-center gap-2 min-w-0">
        <span className="font-medium text-sm truncate">{r.clientName}</span>
        <span className="ml-auto shrink-0">
          <HealthBadge status={r.healthStatus} />
        </span>
      </div>
      {/* tier · region · breach flag */}
      <div className="mt-1 flex items-center gap-2 flex-wrap">
        <TierBadge tier={r.tier} />
        <span className="text-[11px] text-muted-foreground">{r.region}</span>
        {r.breachWindowDays !== null && (
          <span className="text-[11px] font-medium text-destructive">
            breaches in {r.breachWindowDays}d
          </span>
        )}
      </div>
      {/* metrics */}
      <div className="mt-2 text-[11px] text-muted-foreground tabular-nums">
        {r.handoffsPerIncident.toFixed(1)} handoffs · {r.fcrPct.toFixed(0)}% FCR
        <br />
        <span className="font-mono text-foreground">{usd(r.creditsExposedUsd)}</span>{' '}
        exposed
      </div>
      <div className="mt-2 h-1.5 rounded-full bg-muted overflow-hidden">
        <div
          className="h-full rounded-full transition-all"
          style={{ width: `${Math.max(2, pct)}%`, background: barColor }}
        />
      </div>
    </button>
  );
}
