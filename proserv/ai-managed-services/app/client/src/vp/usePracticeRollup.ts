/**
 * Live practice-grain portfolio data for the Delivery-VP persona.
 *
 * Fetches /api/charts/practice_rollup (gold_practice_rollup + Q1 vs Q3 margin
 * from gold_practice_quarterly) for the table numbers. Headline, subline,
 * So-What, the AI portability judgment and each executive read come from
 * gold_insights (pipeline: SQL flags → ai_query → number guard). The client
 * asserts no conclusions; if copy hasn't loaded, reads are left blank.
 */
import { useMemo } from 'react';
import { useChart } from '@/lib/useChart';
import { useInsights } from '@/lib/useInsights';
import type { PracticeRow } from './vpData';

export type PracticeRollupRow = {
  practice: string;
  accounts: number;
  revenue_usd: number;
  delivered_cost_usd: number;
  blended_margin_pct: number;
  margin_target_pct: number;
  margin_delta_pct: number;
  q1_margin_pct: number;
  q3_margin_pct: number;
  margin_delta_bps_vs_q1: number;
  engagements: number;
  fixed_fee_engagements: number;
  avg_scope_creep_pct: number;
  accounts_at_risk: number;
  arr_at_risk_usd: number;
  practice_arr_usd: number;
  junior: number;
  mid: number;
  senior: number;
  pyramid_ratio: string;
  baseline_quarter: string | null;
  current_quarter: string | null;
};

const m = (n: number) => `$${(n / 1e6).toFixed(1)}M`;
const bps = (b: number) => `${b >= 0 ? '+' : '−'}${Math.abs(Math.round(b))} bps`;

export function usePracticeRollup() {
  const { rows, error, loading } = useChart<PracticeRollupRow>('practice_rollup');
  const ins = useInsights();

  const derived = useMemo(() => {
    if (!rows?.length) return null;
    const practices: PracticeRow[] = [...rows]
      .sort((a, b) => b.blended_margin_pct - a.blended_margin_pct)
      .map((r) => ({
        practice: r.practice,
        clients: r.accounts,
        revenue: m(r.revenue_usd),
        margin: `${r.blended_margin_pct.toFixed(1)}%`,
        deltaQ1: bps(r.margin_delta_bps_vs_q1),
        deltaUp: r.margin_delta_bps_vs_q1 >= 0,
        arrAtRisk: m(r.arr_at_risk_usd),
        pyramid: r.pyramid_ratio || '—',
        read: ins.get('practice_read', r.practice)?.body ?? '',
      }));
    const page = ins.get('practices');
    return {
      practices,
      baselineQuarter: rows[0]?.baseline_quarter ?? null,
      headline: page?.headline ?? (ins.ready ? 'Practice margins vs the portfolio blend' : 'Loading practices…'),
      subline: page?.subline ?? '',
      soWhat: page?.body ?? '',
      aiJudgment: page?.ai_judgment ?? null,
    };
  }, [rows, ins.get, ins.ready]);

  return { rows: rows ?? [], derived, error: error ?? ins.error, loading };
}
