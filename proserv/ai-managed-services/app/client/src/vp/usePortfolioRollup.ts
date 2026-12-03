/**
 * Alternate VP roll-ups (Geography, Service line, Account tier) computed live
 * from /api/charts/portfolio_rollup (engagement grain + client attributes).
 * Engagement facts (revenue, cost) are summed; client facts (ARR at risk,
 * pyramid, account count) are de-duplicated per client within each group.
 * Reads are factual; thresholds come from gold_detection_rules (no literals).
 */
import { useEffect, useMemo, useState } from 'react';
import type { PracticeRow } from './vpData';
import { useRules } from '@/lib/useInsights';

export type RollupDim = 'region' | 'service_line' | 'account_tier';

type Fact = {
  engagement_id: string;
  client_id: string;
  client_name: string;
  practice: string;
  region: string;
  account_tier: string;
  service_line: string;
  revenue_usd: number;
  delivered_cost_usd: number;
  is_fixed_fee: number;
  effort_growth_pct: number;
  margin_target_pct: number;
  arr_usd: number;
  at_risk: number;
  junior: number;
  mid: number;
  senior: number;
};

const STR = new Set(['engagement_id', 'client_id', 'client_name', 'practice', 'region', 'account_tier', 'service_line']);
const m = (n: number) => `$${(n / 1e6).toFixed(1)}M`;
const bps = (pct: number) => `${pct >= 0 ? '+' : '−'}${Math.abs(Math.round(pct * 100))} bps`;

export type RollupGroup = PracticeRow & {
  marginPct: number;
  deltaPct: number;
  arrAtRiskUsd: number;
  fixedFeeShare: number;
  scopeCreepPct: number;
};

export function usePortfolioRollup() {
  const rules = useRules();
  const [facts, setFacts] = useState<Fact[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    fetch('/api/charts/portfolio_rollup')
      .then(async (r) => {
        const b = await r.json();
        if (!r.ok) throw new Error(b?.error ?? `HTTP ${r.status}`);
        return ((b.data ?? []) as Record<string, unknown>[]).map((row) => {
          const o: Record<string, unknown> = { ...row };
          for (const k of Object.keys(o)) {
            if (STR.has(k)) continue;
            const n = Number(o[k]);
            o[k] = o[k] == null || o[k] === '' || Number.isNaN(n) ? 0 : n;
          }
          return o as Fact;
        });
      })
      .then((d) => {
        if (!alive) return;
        setFacts(d);
        setError(null);
      })
      .catch((e) => {
        if (!alive) return;
        setError(String(e?.message ?? e));
        // Retry with backoff (server may be restarting / warehouse warming up).
        if (attempt < 6) timer = setTimeout(() => setAttempt((a) => a + 1), Math.min(2000 * 2 ** attempt, 15000));
      });
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, [attempt]);

  const rollup = useMemo(() => {
    const build = (dim: RollupDim): RollupGroup[] => {
      const groups = new Map<string, Fact[]>();
      for (const f of facts) {
        const k = String(f[dim] ?? '—');
        if (!groups.has(k)) groups.set(k, []);
        groups.get(k)!.push(f);
      }
      const rows = [...groups.entries()].map(([key, fs]) => {
        const rev = fs.reduce((a, f) => a + f.revenue_usd, 0);
        const cost = fs.reduce((a, f) => a + f.delivered_cost_usd, 0);
        const marginPct = rev ? 100 * (1 - cost / rev) : 0;
        const target = rev ? fs.reduce((a, f) => a + f.margin_target_pct * f.revenue_usd, 0) / rev : 0;
        const byClient = new Map<string, Fact>();
        fs.forEach((f) => byClient.set(f.client_id, f));
        const cl = [...byClient.values()];
        const arrAtRiskUsd = cl.reduce((a, f) => a + (f.at_risk ? f.arr_usd : 0), 0);
        const sr = cl.reduce((a, f) => a + f.senior, 0);
        const md = cl.reduce((a, f) => a + f.mid, 0);
        const jr = cl.reduce((a, f) => a + f.junior, 0);
        const ff = fs.filter((f) => f.is_fixed_fee);
        const fixedFeeShare = fs.length ? ff.length / fs.length : 0;
        const scopeCreepPct = ff.length ? (100 * ff.reduce((a, f) => a + f.effort_growth_pct, 0)) / ff.length : 0;
        const deltaPct = marginPct - target;
        return {
          practice: key,
          clients: cl.length,
          revenue: m(rev),
          margin: `${marginPct.toFixed(1)}%`,
          deltaQ1: bps(deltaPct / 100),
          deltaUp: deltaPct >= 0,
          arrAtRisk: m(arrAtRiskUsd),
          pyramid: sr ? `1:${Math.round(md / sr)}:${Math.round(jr / sr)}` : '—',
          read: '',
          marginPct,
          deltaPct,
          arrAtRiskUsd,
          fixedFeeShare,
          scopeCreepPct,
        } as RollupGroup;
      });
      rows.sort((a, b) => b.marginPct - a.marginPct);
      const best = rows[0];
      const riskiest = [...rows].sort((a, b) => b.arrAtRiskUsd - a.arrAtRiskUsd)[0];
      const creepMin = rules?.repricing_overdue_scope_creep_pct;
      const stablePts = rules?.practice_stable_bps != null ? rules.practice_stable_bps / 100 : null;
      for (const r of rows) {
        const bits: string[] = [];
        if (r === best) bits.push('Highest margin in this cut.');
        else if (stablePts != null && Math.abs(r.deltaPct) <= stablePts) bits.push('At target.');
        else bits.push(`${r.deltaPct < 0 ? 'Below' : 'Above'} target by ${Math.abs(r.deltaPct).toFixed(1)} pts.`);
        if (creepMin != null && r.scopeCreepPct >= creepMin)
          bits.push(`Fixed-fee scope creep ${r.scopeCreepPct.toFixed(0)}% (≥ ${creepMin}% rule).`);
        if (r === riskiest && r.arrAtRiskUsd > 0) bits.push('Largest ARR at renewal risk in this cut.');
        r.read = bits.join(' ');
      }
      return rows;
    };
    return facts.length ? build : null;
  }, [facts, rules]);

  return { rollup, error, loaded: facts.length > 0, retry: () => setAttempt((a) => a + 1) };
}
