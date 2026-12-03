/**
 * Delivery VP — Practices & verticals. The book rolled up by practice, with a
 * "SO WHAT" synthesis bar. Vertical cut: gold_practice_rollup (Δ vs the fiscal-calendar baseline quarter); alternate
 * cuts: portfolio_rollup (Δ vs target). Vertical copy: gold_insights; alternate cuts
 * show facts only, with thresholds from the rules registry (useRules).
 */
import { useMemo, useState } from 'react';
import { usePracticeRollup } from './usePracticeRollup';
import { usePortfolioRollup, type RollupDim } from './usePortfolioRollup';
import { titleCase } from '@/lib/titleCase';

type RollupKey = 'vertical' | RollupDim;
const ALT_ROLLUPS: { key: RollupKey; label: string; col: string; headline?: string }[] = [
  { key: 'vertical', label: 'Vertical', col: 'Vertical' },
  { key: 'region', label: 'Geography', col: 'Geography', headline: 'by geography' },
  { key: 'service_line', label: 'Service Line', col: 'Service line', headline: 'by service line' },
  { key: 'account_tier', label: 'Account Tier', col: 'Account tier', headline: 'by account tier' },
];

export function PracticesView() {
  const { derived } = usePracticeRollup();
  const { rollup, error: rollupError, retry } = usePortfolioRollup();
  const [dim, setDim] = useState<RollupKey>('vertical');
  const active = ALT_ROLLUPS.find((r) => r.key === dim)!;
  const alt = useMemo(() => (dim !== 'vertical' && rollup ? rollup(dim) : null), [dim, rollup]);
  const practices = alt ?? derived?.practices ?? [];
  const headline = alt && alt.length > 1
    ? titleCase(`${alt[0].practice} leads ${active.headline}; ${alt[alt.length - 1].practice} trails`)
    : titleCase(derived?.headline ?? 'Loading practices…');
  // Alternate cuts: facts only (no causal claims); tests use the rules registry.
  const subline = alt && alt.length > 1
    ? `${alt[0].practice} runs at ${alt[0].margin} blended margin vs ${alt[alt.length - 1].margin} for ${alt[alt.length - 1].practice}.`
    : derived?.subline ?? null;
  const soWhat = alt && alt.length > 1
    ? (() => {
        const best = alt[0];
        const worst = alt[alt.length - 1];
        const risk = [...alt].sort((a, b) => b.arrAtRiskUsd - a.arrAtRiskUsd)[0];
        return `${best.practice} has the highest margin in this cut at ${best.margin} (${best.deltaQ1} vs target); ${worst.practice} is lowest at ${worst.margin} (${worst.deltaQ1}).${risk.arrAtRiskUsd > 0 ? ` ${risk.practice} carries the most ARR at renewal risk (${risk.arrAtRisk}).` : ''}`;
      })()
    : derived?.soWhat ?? '';
  const aiJudgment = alt ? null : derived?.aiJudgment ?? null;
  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10">
        <div className="mb-5">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--severity-danger)] mb-1">
            Practices &amp; verticals
          </div>
          <h1 className="display text-4xl font-semibold tracking-tight text-foreground">
            {headline}
          </h1>
          <p className="text-muted-foreground max-w-2xl mt-2">
            {subline}
          </p>
        </div>

        <div className="mb-3 flex items-center gap-2 flex-wrap">
          <span className="text-[10px] font-mono uppercase tracking-[0.14em] text-muted-foreground mr-1">
            Alternate Roll-Ups
          </span>
          {ALT_ROLLUPS.map((r) => (
            <button
              key={r.key}
              onClick={() => setDim(r.key)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors disabled:opacity-50 ${dim === r.key ? 'bg-foreground text-background' : 'border border-border text-muted-foreground hover:text-foreground hover:border-foreground/40'}`}
            >
              {r.label}
            </button>
          ))}
          {dim !== 'vertical' && !rollup && (
            <span className="text-[11px] text-muted-foreground">
              {rollupError ? (
                <>
                  Couldn&apos;t load roll-up data — retrying…{' '}
                  <button onClick={retry} className="underline hover:text-foreground">Retry now</button>
                </>
              ) : (
                'Loading roll-up…'
              )}
            </span>
          )}
        </div>
        <div className="rounded-xl border border-border bg-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-[var(--severity-danger)] text-white text-[11px] uppercase tracking-[0.1em]">
                  <th className="text-left font-semibold px-4 py-2.5">{active.col}</th>
                  <th className="text-right font-semibold px-4 py-2.5">Revenue</th>
                  <th className="text-right font-semibold px-4 py-2.5">Margin</th>
                  <th className="text-right font-semibold px-4 py-2.5">{alt ? 'Δ vs target' : `Δ vs ${derived?.baselineQuarter ?? 'baseline'}`}</th>
                  <th className="text-right font-semibold px-4 py-2.5">ARR at risk</th>
                  <th className="text-center font-semibold px-4 py-2.5">Pyramid</th>
                  <th className="text-left font-semibold px-4 py-2.5">Executive read</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {practices.map((p) => (
                  <tr key={p.practice} className="hover:bg-muted/40">
                    <td className="px-4 py-3.5">
                      <div className="font-medium text-foreground">{p.practice}</div>
                      <div className="text-[11px] text-muted-foreground">{p.clients} clients</div>
                    </td>
                    <td className="px-4 py-3.5 text-right tabular-nums">{p.revenue}</td>
                    <td className="px-4 py-3.5 text-right tabular-nums">{p.margin}</td>
                    <td className={`px-4 py-3.5 text-right tabular-nums font-medium ${p.deltaUp ? 'text-[var(--success-subtle-foreground)]' : 'text-[var(--severity-danger)]'}`}>
                      {p.deltaQ1}
                    </td>
                    <td className="px-4 py-3.5 text-right tabular-nums">{p.arrAtRisk}</td>
                    <td className="px-4 py-3.5 text-center tabular-nums text-muted-foreground">{p.pyramid}</td>
                    <td className="px-4 py-3.5 text-muted-foreground">{p.read}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="mt-4 rounded-xl bg-[var(--db-ink-deep,#0B2026)] text-white p-4 flex gap-3 items-start"
             style={{ background: '#1b2127' }}>
          <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-white/60 mt-0.5 shrink-0">
            So What
          </span>
          <div className="space-y-2">
            <p className="text-sm leading-relaxed">{soWhat}</p>
            {aiJudgment && (
              <p className="text-sm leading-relaxed text-white/80">
                <span className="mr-2 inline-block rounded border border-white/30 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-white/70 align-middle">
                  AI judgment
                </span>
                {aiJudgment}
              </p>
            )}
          </div>
        </div>

      </div>
    </div>
  );
}
