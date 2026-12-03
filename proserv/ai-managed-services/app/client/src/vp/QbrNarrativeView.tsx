/**
 * Delivery VP — Board & QBR narratives. A draft board recommendation built
 * entirely from computed data:
 *   - options = the three VP findings (gold_vp_findings_facts via useVpBriefing):
 *     action, estimated impact, computed evidence strength
 *   - the lead option = the one with the strongest computed evidence (no VP
 *     decision is recorded, so it is labelled "Strongest evidence", not "Chosen")
 *   - evidence table = leaking fixed-fee engagements (gold_scope_creep_engagements)
 * Nothing narrative is scripted; effort/investment are not shown because no
 * source table carries them.
 */
import { useMemo } from 'react';
import { useChart, useScanContext } from '@/lib/useChart';
import { useVpBriefing, usd } from './useVpBriefing';

type LeakRow = {
  client_name: string;
  practice: string;
  effort_growth_pct: number;
  revenue_change_pct: number;
  annual_leak_usd: number;
  renewal_in_days: number;
  renews_within_horizon: boolean | string;
  renewal_risk_horizon_days: number;
};

const usdK = (n: number) => (n >= 1e6 ? usd(n) : `$${Math.round(n / 1e3)}K`);
const truthy = (v: boolean | string) => v === true || v === 'true';

export function QbrNarrativeView() {
  const { findings, error } = useVpBriefing();
  const leaks = useChart<LeakRow>('vp_scope_creep');
  const scan = useScanContext();

  const ranked = useMemo(
    () => [...(findings ?? [])].sort((a, b) => (b.evidencePct ?? -1) - (a.evidencePct ?? -1)),
    [findings],
  );
  const rec = ranked[0] ?? null;
  const leakRows = leaks.rows ?? [];
  const leakTotal = leakRows.reduce((s, r) => s + Number(r.annual_leak_usd || 0), 0);
  const horizon = leakRows[0]?.renewal_risk_horizon_days;

  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10 space-y-5">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--severity-danger)] mb-1">
            QBR narrative · draft{scan.period && ` · ${scan.period}`}
          </div>
          <h1 className="display text-3xl sm:text-4xl font-semibold tracking-tight text-foreground max-w-3xl">
            {rec ? `${rec.fix}: ${rec.ifAddressed}` : error ? 'QBR narrative' : 'Drafting QBR narrative…'}
          </h1>
          {rec && <p className="text-muted-foreground mt-2 max-w-3xl">{rec.problem}.</p>}
          {error && <div className="text-xs text-destructive mt-1">Couldn&apos;t load data: {error}</div>}
        </div>

        <div className="rounded-xl border border-border bg-card overflow-hidden">
          <div className="px-4 py-2.5 border-b border-border">
            <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
              Options Considered
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-[var(--severity-danger)] text-white text-[11px] uppercase tracking-[0.1em]">
                  <th className="text-left font-semibold px-4 py-2.5">Option</th>
                  <th className="text-left font-semibold px-4 py-2.5">Evidence</th>
                  <th className="text-left font-semibold px-4 py-2.5">Impact</th>
                  <th className="text-right font-semibold px-4 py-2.5">Evidence strength</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {ranked.map((o, i) => (
                  <tr key={o.id} className="hover:bg-muted/40 align-top">
                    <td className="px-4 py-3.5">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-medium text-foreground">
                          {String.fromCharCode(65 + i)} · {o.fix}
                        </span>
                        {o === rec && (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]">
                            Strongest evidence
                          </span>
                        )}
                      </div>
                      <div className="text-xs text-muted-foreground mt-0.5">{o.scope}</div>
                    </td>
                    <td className="px-4 py-3.5 text-muted-foreground">{o.problem}</td>
                    <td className="px-4 py-3.5 font-mono text-xs text-foreground">
                      {o.ifAddressed}
                      <div className="text-muted-foreground">{o.metric} {o.metricLabel}</div>
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <div className="tabular-nums">{o.evidencePct != null ? `${Math.round(o.evidencePct)}%` : '—'}</div>
                      {o.evidenceLabel && <div className="text-[11px] text-muted-foreground max-w-[14rem] ml-auto">{o.evidenceLabel}</div>}
                    </td>
                  </tr>
                ))}
                {!ranked.length && !error && (
                  <tr><td colSpan={4} className="px-4 py-6 text-center text-muted-foreground">Loading…</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {leakRows.length > 0 && (
          <div className="rounded-xl border border-border bg-card overflow-hidden">
            <div className="px-4 py-2.5 border-b border-border flex items-center justify-between gap-2 flex-wrap">
              <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                Exhibit · Fixed-fee engagements leaking margin
              </span>
              <span className="text-xs text-muted-foreground">
                {usdK(leakTotal)} / yr across {leakRows.length} engagement{leakRows.length === 1 ? '' : 's'}
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-[11px] uppercase tracking-[0.1em] text-muted-foreground border-b border-border">
                    <th className="text-left font-semibold px-4 py-2">Client</th>
                    <th className="text-left font-semibold px-4 py-2">Practice</th>
                    <th className="text-right font-semibold px-4 py-2">Effort</th>
                    <th className="text-right font-semibold px-4 py-2">Revenue</th>
                    <th className="text-right font-semibold px-4 py-2">Leak / yr</th>
                    <th className="text-right font-semibold px-4 py-2">Renews in</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {leakRows.map((r) => (
                    <tr key={r.client_name + r.practice}>
                      <td className="px-4 py-2.5 font-medium text-foreground">{r.client_name}</td>
                      <td className="px-4 py-2.5 text-muted-foreground">{r.practice}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">+{Math.round(r.effort_growth_pct)}%</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">
                        {r.revenue_change_pct >= 0 ? '+' : ''}{Number(r.revenue_change_pct).toFixed(1)}%
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{usdK(Number(r.annual_leak_usd))}</td>
                      <td
                        className={`px-4 py-2.5 text-right tabular-nums ${truthy(r.renews_within_horizon) ? 'text-[var(--severity-danger)] font-medium' : ''}`}
                      >
                        {r.renewal_in_days} days
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {horizon != null && (
              <div className="px-4 py-2 text-xs text-muted-foreground border-t border-border">
                Red: renews inside the {horizon}-day renewal-risk horizon, so it can be repriced this cycle.
              </div>
            )}
          </div>
        )}

        <p className="text-xs text-muted-foreground">
          All reads go through Unity Catalog under the signed-in user. Margin and leak figures are
          computed from delivered cost vs revenue per engagement, not billed cost.
        </p>
      </div>
    </div>
  );
}
