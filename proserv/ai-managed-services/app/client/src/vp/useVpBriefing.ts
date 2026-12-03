/**
 * Live VP executive briefing: KPI tiles from gold_vp_kpis and the three
 * ranked findings from gold_vp_findings_facts. Finding title / short /
 * summary come from gold_insights (pipeline ai_query, flag-constrained);
 * the client only formats numeric facts — it asserts no conclusions.
 */
import { useMemo } from 'react';
import { useChart } from '@/lib/useChart';
import { useInsights, type Insight } from '@/lib/useInsights';
import type { VpFinding, VpKpi } from './vpData';

type VpKpiRow = {
  blended_margin_pct: number;
  blended_margin_q1_pct: number;
  margin_delta_bps_vs_q1: number;
  arr_at_renewal_risk_usd: number;
  accounts_at_renewal_risk: number;
  arr_at_risk_change_usd: number | null;
  nrr_pct: number;
  nrr_delta_pts: number;
  nrr_steepest_decline_practice: string;
  senior_utilization_pct: number;
  senior_utilization_delta_pts: number;
  senior_share_on_top3_accounts_pct: number;
  key_person_top_accounts: number | null;
  clients: number;
  practices: number;
  baseline_quarter: string | null;
  current_quarter: string | null;
};

type VpFindingRow = {
  finding_id: string;
  severity: VpFinding['severity'];
  scope: string;
  accounts: string | null;
  accounts_count: number | null;
  metric_usd: number | null;
  metric_pct: number | null;
  effort_growth_pct: number | null;
  renewals_within_2q: number | null;
  impact_bps_low: number | null;
  impact_bps_high: number | null;
  confidence: number;
  named_resource_clauses: number | null;
  pyramid_ratio: string | null;
  evidence_pct: number | null;
  evidence_label: string | null;
};

export const usd = (n: number) => `$${(n / 1e6).toFixed(1)}M`;
const up = (n: number) => (n >= 0 ? '▲' : '▼');
const abs1 = (n: number) => Math.abs(n).toFixed(1);
/** "Healthcare & Life Sciences" → "HLS", "Financial Services" → "FS". */
export const abbrev = (p: string) =>
  p.split(/\s+/).filter((w) => /^[A-Z]/.test(w)).map((w) => w[0]).join('');
const WORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
export const word = (n: number) => WORDS[n] ?? String(n);
const join = (xs: string[]) => (xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`);

function kpisFrom(k: VpKpiRow): VpKpi[] {
  // Comparison labels come from the fiscal calendar in gold (no literal quarter names).
  const base = k.baseline_quarter ?? 'baseline';
  const topN = k.key_person_top_accounts;
  return [
    {
      label: 'Blended margin',
      value: `${k.blended_margin_pct.toFixed(1)}%`,
      delta: `${up(k.margin_delta_bps_vs_q1)} ${Math.abs(k.margin_delta_bps_vs_q1)} bps vs ${base}`,
      context: '',
    },
    {
      label: 'ARR at renewal risk',
      value: usd(k.arr_at_renewal_risk_usd),
      delta: `${k.arr_at_risk_change_usd != null ? `${up(k.arr_at_risk_change_usd)} ${usd(Math.abs(k.arr_at_risk_change_usd))} vs prior-quarter snapshot · ` : 'no prior-quarter snapshot · '}${k.accounts_at_renewal_risk} accounts`,
      context: '',
    },
    {
      label: 'Net revenue retention',
      value: `${k.nrr_pct.toFixed(1)}%`,
      delta: `${up(k.nrr_delta_pts)} ${abs1(k.nrr_delta_pts)} pts · steepest decline in ${abbrev(k.nrr_steepest_decline_practice)}`,
      context: '',
    },
    {
      label: 'Senior-talent utilization',
      value: `${k.senior_utilization_pct.toFixed(1)}%`,
      delta: `${up(k.senior_utilization_delta_pts)} ${abs1(k.senior_utilization_delta_pts)} pts · ${Math.round(k.senior_share_on_top3_accounts_pct)}% on ${topN != null ? `top ${topN}` : 'top'} accounts`,
      context: '',
    },
  ];
}

function findingFrom(r: VpFindingRow, ins: Insight | null): VpFinding | null {
  const n = r.accounts_count ?? 0;
  const conf = Number(r.confidence) || 0;
  const evidencePct = r.evidence_pct != null ? Number(r.evidence_pct) : null;
  const evidenceLabel = r.evidence_label ?? '';
  if (r.finding_id === 'VPF-01') {
    const practices = r.scope.split(/,\s*/);
    const pAbbr = practices.map(abbrev).join(' + ');
    const leak = usd(r.metric_usd ?? 0);
    const ren = r.renewals_within_2q ?? 0;
    const impact = `+${r.impact_bps_low}–${r.impact_bps_high} bps`;
    return {
      id: r.finding_id,
      severity: r.severity,
      tags: ['Commercial structure'],
      title: ins?.headline ?? `Fixed-fee scope creep in ${join(practices)}: ${leak} annualized margin leak`,
      summary: ins?.body ?? `Fixed-fee effort up ${Math.round(r.effort_growth_pct ?? 0)}% on ${n} accounts; ${ren === n ? `all ${n}` : `${ren} of ${n}`} renew within the renewal horizon.`,
      affected: [...practices.map((p) => `${p} practice`), `${n} strategic accounts`],
      ifAddressed: `blended margin +${r.impact_bps_low} to ${r.impact_bps_high} bps (planning estimate)`,
      confidence: conf,
      evidencePct,
      evidenceLabel,
      short: ins?.subline ?? `Scope creep: ${leak} margin leak / yr`,
      scope: `${pAbbr} · ${n} strategic accounts`,
      metric: leak,
      metricLabel: 'margin leaking / yr',
      impact,
      problem: `Fixed-fee effort up ${Math.round(r.effort_growth_pct ?? 0)}% on ${n} accounts${r.metric_pct != null ? (Number(r.metric_pct) === 0 ? '; contract revenue unchanged' : `; revenue moved at most ${Number(r.metric_pct).toFixed(1)}%`) : ''}`,
      fix: `Reprice the ${ren} upcoming renewals`,
      starter: `Which fixed-fee engagements in ${pAbbr} are leaking margin, and when do they renew?`,
    };
  }
  if (r.finding_id === 'VPF-02') {
    const pct = Math.round(r.metric_pct ?? 0);
    const arr = usd(r.metric_usd ?? 0);
    const cl = r.named_resource_clauses ?? 0;
    return {
      id: r.finding_id,
      severity: r.severity,
      tags: ['Talent'],
      title: ins?.headline ?? `${pct}% of senior architects are primary on ${n} accounts carrying ${arr} ARR`,
      summary: ins?.body ?? `${cl} of the ${n} accounts have a named-resource clause.`,
      affected: (r.accounts ?? '').split(/,\s*/).filter(Boolean),
      ifAddressed: `bench cover on the ${cl} named-resource accounts`,
      confidence: conf,
      evidencePct,
      evidenceLabel,
      short: ins?.subline ?? `${pct}% of senior architects on ${n} accounts`,
      scope: `${n} strategic accounts · ${cl} named-resource clauses`,
      metric: arr,
      metricLabel: 'ARR exposed',
      impact: `Bench cover on ${cl} accounts`,
      problem: `${pct}% of senior architects committed to ${n} accounts (${arr} ARR)`,
      fix: `Build bench cover for the ${cl} named-resource accounts`,
      starter: `Which accounts with a named-resource clause depend on our senior architects?`,
    };
  }
  if (r.finding_id === 'VPF-03') {
    const [src, rest = ''] = r.scope.split(/\s*→\s*/);
    const targets = rest.split(/,\s*/).filter(Boolean);
    const tAbbr = targets.map(abbrev).join(' and ');
    const bps = `+${r.impact_bps_high} bps`;
    return {
      id: r.finding_id,
      severity: r.severity,
      tags: ['Operating model'],
      title: ins?.headline ?? `${src} runs a ${r.pyramid_ratio} pyramid at ${(r.metric_pct ?? 0).toFixed(1)}% margin`,
      summary: ins?.body ?? `Moving ${tAbbr} to ${src}'s staffing pyramid is estimated at up to ${usd(r.metric_usd ?? 0)} a year (planning estimate).`,
      affected: [`${src} practice`],
      ifAddressed: `blended margin up to ${bps} (estimate)`,
      confidence: conf,
      evidencePct,
      evidenceLabel,
      short: ins?.subline ?? `${src}'s ${r.pyramid_ratio} pyramid → ${tAbbr}`,
      scope: `${src} practice → ${tAbbr}`,
      metric: bps,
      metricLabel: 'margin ceiling',
      impact: `up to ${bps} (estimate)`,
      problem: `${tAbbr} margin declining; ${src} has the highest margin`,
      fix: `Move ${tAbbr} toward ${src}'s staffing pyramid`,
      starter: `How do ${src}'s margin and staffing pyramid compare with ${tAbbr}?`,
    };
  }
  return null;
}

export function useVpBriefing() {
  const k = useChart<VpKpiRow>('vp_kpis');
  const f = useChart<VpFindingRow>('vp_findings');
  const ins = useInsights();
  return useMemo(() => {
    const kpiRow = k.rows?.[0] ?? null;
    return {
      kpiRow,
      kpis: kpiRow ? kpisFrom(kpiRow) : null,
      // wait for the generated copy so cards don't flash fallback text
      findings: f.rows && (ins.ready || ins.error)
        ? f.rows
            .map((r) => findingFrom(r, ins.get('vp_finding', r.finding_id)))
            .filter((x): x is VpFinding => !!x)
            // ordered by computed evidence strength (impacts are in different units, so not by "impact")
            .sort((a, b) => (b.evidencePct ?? -1) - (a.evidencePct ?? -1))
        : null,
      error: k.error ?? f.error,
    };
  }, [k.rows, f.rows, k.error, f.error, ins.get, ins.ready, ins.error]);
}
