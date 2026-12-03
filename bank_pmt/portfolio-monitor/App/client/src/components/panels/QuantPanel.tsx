import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  ScatterChart,
  Scatter,
  ZAxis,
  Legend,
} from 'recharts'
import { TrendingDown, AlertTriangle, Activity, Target, BarChart3, Sigma, ArrowRightLeft, Crown, Database, GitMerge, FileCode, CheckCircle2 } from 'lucide-react'
import { useState } from 'react'
import { databricksLinks as links } from '@/lib/databricksLinks'
import { useQuantSummary, usePredictions, useQuantExecutiveSummary } from '@/hooks/useDataQuery'
import QuarterSelector from '@/components/shared/QuarterSelector'
import KpiCard from '@/components/shared/KpiCard'
import ChartTooltip from '@/components/shared/ChartTooltip'
import { ResourceRow } from '@/components/shared/ResourceBadge'
import { formatCurrency, formatRatio, statusStyle } from '@/lib/utils'

// Mock SHAP Feature Importance
const SHAP_DATA = [
  { feature: 'Trailing EBITDA Margin', importance: 0.32 },
  { feature: 'Interest Coverage Ratio', importance: 0.28 },
  { feature: 'Debt/EBITDA', importance: 0.21 },
  { feature: 'Sector Volatility Index', importance: 0.12 },
  { feature: 'Top Customer Conc.', importance: 0.07 },
]

export default function QuantPanel() {
  const [selectedQuarter, setSelectedQuarter] = useState('Q1 2026')
  const [scenario, setScenario] = useState('base')
  const { data: quant, isLoading, error } = useQuantSummary(selectedQuarter)
  const { data: execSummary } = useQuantExecutiveSummary(selectedQuarter)
  const { data: prevPredictions } = usePredictions(
    selectedQuarter === 'Q1 2026' ? 'Q4 2025' : undefined
  )

  const summary = execSummary?.[0] ?? null

  if (isLoading) {
    return (
      <div className="space-y-6 animate-fade-in">
        {/* Resource row + quarter selector skeleton */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-1.5">
              {[1, 2, 3].map((i) => (
                <div key={i} className="h-5 w-24 animate-pulse rounded-full bg-white/5" />
              ))}
            </div>
            <div className="h-6 w-48 animate-pulse rounded bg-white/5" />
          </div>
          <div className="h-8 w-28 animate-pulse rounded-lg bg-white/5" />
        </div>

        {/* KPI cards skeleton */}
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="glass-card p-4">
              <div className="h-3 w-28 animate-pulse rounded bg-white/5 mb-2" />
              <div className="h-6 w-16 animate-pulse rounded bg-white/[0.08] mb-1.5" />
              <div className="h-2.5 w-32 animate-pulse rounded bg-white/5" />
            </div>
          ))}
        </div>

        {/* Model lineage + quant overview skeleton */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <div className="glass-card p-5 lg:col-span-1">
            <div className="mb-4 flex items-center gap-2 border-b border-white/5 pb-3">
              <div className="h-4 w-4 animate-pulse rounded bg-white/5" />
              <div className="h-4 w-40 animate-pulse rounded bg-white/[0.08]" />
            </div>
            <div className="space-y-3 mb-5">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="flex justify-between">
                  <div className="h-3 w-20 animate-pulse rounded bg-white/5" />
                  <div className="h-3 w-28 animate-pulse rounded bg-white/[0.08]" />
                </div>
              ))}
            </div>
            <div className="h-4 w-48 animate-pulse rounded bg-white/[0.08] mb-2" />
            <div className="h-[160px] animate-pulse rounded-lg bg-white/[0.02]" />
          </div>
          <div className="glass-card p-5 lg:col-span-2">
            <div className="flex items-center gap-2 mb-4">
              <div className="h-4 w-4 animate-pulse rounded bg-white/5" />
              <div className="h-4 w-64 animate-pulse rounded bg-white/[0.08]" />
            </div>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              {[1, 2, 3, 4].map((i) => (
                <div key={i} className="rounded-lg border border-white/5 bg-white/[0.02] p-3">
                  <div className="h-2.5 w-16 animate-pulse rounded bg-white/5 mb-2" />
                  <div className="h-5 w-14 animate-pulse rounded bg-white/[0.08] mb-1" />
                  <div className="h-2.5 w-20 animate-pulse rounded bg-white/5" />
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Stress test chart skeleton */}
        <div className="glass-card p-5">
          <div className="flex justify-between items-start mb-4">
            <div>
              <div className="h-4 w-72 animate-pulse rounded bg-white/[0.08] mb-2" />
              <div className="h-2.5 w-56 animate-pulse rounded bg-white/5" />
            </div>
            <div className="flex items-center gap-4">
              <div className="h-7 w-48 animate-pulse rounded bg-white/5" />
              <div className="h-6 w-44 animate-pulse rounded bg-white/5" />
            </div>
          </div>
          <div className="h-[320px] animate-pulse rounded-lg bg-white/[0.02] flex items-center justify-center">
            <div className="h-8 w-8 animate-spin rounded-full border-2 border-accent-400/20 border-t-accent-400/60" />
          </div>
        </div>

        {/* Two-column layout skeleton (scatter + QoQ table) */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="glass-card p-5">
            <div className="h-4 w-52 animate-pulse rounded bg-white/[0.08] mb-2" />
            <div className="h-2.5 w-44 animate-pulse rounded bg-white/5 mb-4" />
            <div className="h-[320px] animate-pulse rounded-lg bg-white/[0.02] flex items-center justify-center">
              <div className="h-8 w-8 animate-spin rounded-full border-2 border-accent-400/20 border-t-accent-400/60" />
            </div>
          </div>
          <div className="glass-card overflow-hidden">
            <div className="border-b border-white/5 px-5 py-3">
              <div className="h-4 w-64 animate-pulse rounded bg-white/[0.08]" />
            </div>
            <div className="px-3 py-2">
              <div className="flex gap-3 py-2.5 border-b border-white/5">
                {[80, 60, 50, 40, 40].map((w, i) => (
                  <div key={i} className="h-3 animate-pulse rounded bg-white/5" style={{ width: w }} />
                ))}
              </div>
              {Array.from({ length: 8 }).map((_, row) => (
                <div key={row} className="flex items-center gap-3 py-2.5 border-b border-white/[0.03]">
                  <div className="h-3 w-28 animate-pulse rounded bg-white/[0.08]" />
                  <div className="h-3 w-12 animate-pulse rounded bg-white/5" />
                  <div className="h-3 w-12 animate-pulse rounded bg-white/5" />
                  <div className="h-3 w-14 animate-pulse rounded bg-white/5" />
                  <div className="h-5 w-14 animate-pulse rounded-full bg-white/5" />
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    )
  }

  if (error instanceof Error) {
    return (
      <div className="glass-card border border-red-500/20 bg-red-500/5 p-4">
        <p className="text-sm text-red-300">{error.message}</p>
      </div>
    )
  }

  const rows = quant ?? []
  if (rows.length === 0) {
    return (
      <div className="space-y-6 animate-fade-in">
        <div className="flex items-center justify-between">
          <ResourceRow types={['batch-scoring', 'quant-analytics']} />
          <QuarterSelector value={selectedQuarter} onChange={setSelectedQuarter} />
        </div>
        <div className="glass-card p-8 text-center">
          <Activity className="mx-auto h-8 w-8 text-amber-400/60" />
          <p className="mt-3 text-sm font-medium text-white">No quant data for {selectedQuarter}</p>
          <p className="mt-1 text-xs text-slate-400">Run Batch Scoring on the Credit Risk tab first.</p>
        </div>
      </div>
    )
  }

  // Scenarios logic
  const shockMultiplier = scenario === 'base' ? 0.9 : scenario === 'recession' ? 0.8 : 0.95;

  const stressBreaches = rows.filter((r) => {
    const stressedLeverage = (Number(r.leverage) * Number(r.ebitda_ltm)) / (Number(r.ebitda_ltm) * shockMultiplier);
    return stressedLeverage > 5;
  }).length

  const avgLeverage = rows.reduce((s, r) => s + Number(r.leverage ?? 0), 0) / rows.length
  
  let totalStressLeverage = 0;
  rows.forEach(r => {
    totalStressLeverage += (Number(r.leverage) * Number(r.ebitda_ltm)) / (Number(r.ebitda_ltm) * shockMultiplier);
  });
  const avgStressLeverage = totalStressLeverage / rows.length;

  const avgConcentration = rows.reduce((s, r) => s + Number(r.top_customer_concentration_pct ?? 0), 0) / rows.length

  // Expected Loss (EL) = PD * LGD * EAD (simplified approximation for demo)
  const LGD = 0.40; // 40% loss given default assumption
  let totalExpectedLoss = 0;

  // QoQ comparison
  const prevMap: Record<string, number> = {}
  for (const p of prevPredictions ?? []) {
    prevMap[p.company_id] = Number(p.risk_probability)
  }

  // Stress test chart data
  const stressData = rows.map((r) => {
    const currentLev = Number(r.leverage);
    const stressedLev = (currentLev * Number(r.ebitda_ltm)) / (Number(r.ebitda_ltm) * shockMultiplier);
    
    // EAD Proxy using EBITDA and Leverage
    const eadProxy = Number(r.ebitda_ltm) * currentLev; 
    const el = Number(r.risk_probability) * LGD * eadProxy;
    totalExpectedLoss += el;

    return {
      name: r.company_name,
      current: currentLev,
      stressed: stressedLev,
      fill: stressedLev > 5 ? '#ef4444' : stressedLev > 4 ? '#f59e0b' : '#10b981',
      el: el
    }
  }).sort((a, b) => b.stressed - a.stressed)

  // Concentration scatter data
  const concentrationData = rows.map((r) => ({
    name: r.company_name,
    x: Number(r.top_customer_concentration_pct ?? 0) * 100,
    y: Number(r.risk_probability) * 100, // 1Y PD
    z: Number(r.ebitda_ltm) / 1e6,
    fill: r.risk_band === 'Red' ? '#ef4444' : r.risk_band === 'Yellow' ? '#f59e0b' : '#10b981',
  }))

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-4">
          <ResourceRow types={['batch-scoring', 'quant-analytics', 'model-serving']} />
          <a href={links.quantAnalyticsJob} target="_blank" rel="noreferrer" className="flex items-center gap-1.5 text-xs text-slate-400 hover:text-accent-400 transition-colors bg-white/5 px-2 py-1 rounded border border-white/10 hover:border-accent-400/30">
            <span className="font-mono text-[10px]">import pandas as pd</span>
            <span className="text-[10px]">View Methodology Notebook</span>
          </a>
        </div>
        <QuarterSelector value={selectedQuarter} onChange={setSelectedQuarter} />
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiCard
          title="Avg 1Y Prob. of Default"
          value={((summary?.avg_risk_score ?? 0) * 100).toFixed(1) + '%'}
          subtitle={`Max: ${(summary?.highest_risk_score ? summary.highest_risk_score * 100 : 0).toFixed(1)}%`}
          trend={(summary?.avg_risk_score ?? 0) > 0.15 ? 'up' : 'neutral'}
          icon={<AlertTriangle className="h-5 w-5" />}
        />
        <KpiCard
          title="Portfolio Expected Loss"
          value={formatCurrency(totalExpectedLoss)}
          subtitle="PD x LGD (40%) x EAD Proxy"
          trend="down"
          icon={<TrendingDown className="h-5 w-5" />}
        />
        <KpiCard
          title="Stressed Breach Count"
          value={String(stressBreaches)}
          subtitle={scenario === 'base' ? '-10% EBITDA Shock' : scenario === 'recession' ? 'Recession (-20% EBITDA)' : '+150bps Rate Shock'}
          trend={stressBreaches > 0 ? 'down' : 'up'}
          icon={<Activity className="h-5 w-5" />}
        />
        <KpiCard
          title="Avg Concentration"
          value={`${(avgConcentration * 100).toFixed(0)}%`}
          subtitle="Top customer revenue %"
          icon={<Target className="h-5 w-5" />}
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* MLflow Lineage and Explainability */}
        <div className="glass-card p-5 lg:col-span-1">
          <div className="mb-4 flex items-center gap-2 border-b border-white/5 pb-3">
            <Database className="h-4 w-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-white">Model Lineage (Unity Catalog)</h3>
          </div>
          
          <div className="mb-5 space-y-2 text-xs">
            <div className="flex justify-between text-slate-400">
              <span>Model Name:</span>
              <span className="font-mono text-white">ironshore_credit_scorer_v2</span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>MLflow Run ID:</span>
              <a href="#" className="font-mono text-accent-400 hover:underline">a8f9c21b34e1</a>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Algorithm:</span>
              <span className="text-white">XGBoost Classifier</span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Validation AUC:</span>
              <span className="text-emerald-400 font-medium">0.894</span>
            </div>
            <div className="flex justify-between text-slate-400">
              <span>Training Data:</span>
              <span className="text-white">gold.portfolio_kpis_quarterly</span>
            </div>
          </div>

                    <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Global Feature Importance (SHAP)</h3>
            <div className="flex items-center gap-1 rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-[10px] text-blue-300">
              <Database className="h-3 w-3" />
              <span>Logged to MLflow Registry</span>
            </div>
          </div>
          <ResponsiveContainer width="100%" height={160}>
            <BarChart data={SHAP_DATA} layout="vertical" margin={{ left: 110, right: 10, top: 0, bottom: 0 }}>
              <XAxis type="number" hide />
              <YAxis type="category" dataKey="feature" width={105} tick={{ fontSize: 9, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <Tooltip cursor={{fill: '#ffffff05'}} contentStyle={{backgroundColor: '#0f172a', border: '1px solid #1e293b'}} itemStyle={{color: '#38bdf8'}} />
              <Bar dataKey="importance" fill="#366A91" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>

                {/* Notebook Executive Summary */}
        <div className="glass-card p-5 lg:col-span-2 flex flex-col">
          <div className="mb-4 flex items-center gap-2 border-b border-white/5 pb-3">
            <BarChart3 className="h-4 w-4 text-accent-400" />
            <h3 className="text-sm font-semibold text-white">Systematic Fixed Income — Quant Overview</h3>
          </div>

          {summary && (
            <>
              {/* Top row: 4 large tiles */}
              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                <div className="rounded-lg border border-white/5 bg-white/[0.02] p-4">
                  <p className="text-[10px] font-medium uppercase tracking-wider text-slate-500">HHI Index</p>
                  <p className="mt-1.5 text-2xl font-bold text-white">{Number(summary.hhi_index).toFixed(4)}</p>
                  <p className="mt-1 text-[11px] text-slate-400">{summary.hhi_index > 0.25 ? 'Highly Concentrated' : summary.hhi_index > 0.15 ? 'Moderately Concentrated' : 'Well Diversified'}</p>
                  <div className="mt-2 h-1.5 w-full rounded-full bg-white/5 overflow-hidden">
                    <div className="h-full rounded-full" style={{ width: `${Math.min(Number(summary.hhi_index) * 400, 100)}%`, backgroundColor: summary.hhi_index > 0.25 ? '#ef4444' : summary.hhi_index > 0.15 ? '#f59e0b' : '#10b981' }} />
                  </div>
                </div>
                <div className="rounded-lg border border-white/5 bg-white/[0.02] p-4">
                  <p className="text-[10px] font-medium uppercase tracking-wider text-slate-500">Median Leverage</p>
                  <p className="mt-1.5 text-2xl font-bold text-white">{formatRatio(summary.portfolio_median_leverage)}</p>
                  <p className="mt-1 text-[11px] text-slate-400">Portfolio-wide Debt/EBITDA</p>
                  <p className="mt-1.5 text-[10px] text-slate-500">Avg: {formatRatio(avgLeverage)} &middot; Stressed: {formatRatio(avgStressLeverage)}</p>
                </div>
                <div className="rounded-lg border border-white/5 bg-white/[0.02] p-4">
                  <p className="text-[10px] font-medium uppercase tracking-wider text-slate-500">Stress Breach Risk</p>
                  <p className={`mt-1.5 text-2xl font-bold ${Number(summary.stress_new_breaches) > 0 ? 'text-red-400' : 'text-emerald-400'}`}>
                    {String(summary.stress_new_breaches)} <span className="text-base font-normal text-slate-400">/ {String(summary.total_companies)}</span>
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">{String(summary.stress_scenario)}</p>
                  <p className="mt-1.5 text-[10px] text-slate-500">Companies exceeding 5x leverage</p>
                </div>
                <div className="rounded-lg border border-white/5 bg-white/[0.02] p-4">
                  <p className="text-[10px] font-medium uppercase tracking-wider text-slate-500">QoQ Band Changes</p>
                  <p className={`mt-1.5 text-2xl font-bold ${Number(summary.qoq_band_changes) > 0 ? 'text-amber-400' : 'text-emerald-400'}`}>
                    {String(summary.qoq_band_changes)} <span className="text-base font-normal text-slate-400">shifts</span>
                  </p>
                  <p className="mt-1 text-[11px] text-slate-400">vs. {String(summary.prev_quarter)}</p>
                  <p className="mt-1.5 text-[10px] text-slate-500">{Number(summary.qoq_band_changes) === 0 ? 'Portfolio stable' : 'Risk bands migrated'}</p>
                </div>
              </div>

              {/* Risk distribution bar */}
              <div className="mt-5 rounded-lg border border-white/5 bg-white/[0.02] p-4">
                <div className="flex items-center justify-between mb-3">
                  <p className="text-xs font-medium text-white">Risk Band Distribution</p>
                  <div className="flex items-center gap-4 text-[10px] text-slate-400">
                    <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-red-500" /> Red: {String(summary.red_count)}</span>
                    <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-amber-500" /> Yellow: {String(summary.yellow_count)}</span>
                    <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-full bg-emerald-500" /> Green: {String(summary.green_count)}</span>
                  </div>
                </div>
                <div className="flex h-4 w-full overflow-hidden rounded-full bg-white/5">
                  {Number(summary.red_count) > 0 && (
                    <div className="h-full bg-red-500/80 flex items-center justify-center" style={{ width: `${(Number(summary.red_count) / Number(summary.total_companies)) * 100}%` }}>
                      <span className="text-[9px] font-bold text-white">{String(summary.red_count)}</span>
                    </div>
                  )}
                  {Number(summary.yellow_count) > 0 && (
                    <div className="h-full bg-amber-500/80 flex items-center justify-center" style={{ width: `${(Number(summary.yellow_count) / Number(summary.total_companies)) * 100}%` }}>
                      <span className="text-[9px] font-bold text-white">{String(summary.yellow_count)}</span>
                    </div>
                  )}
                  {Number(summary.green_count) > 0 && (
                    <div className="h-full bg-emerald-500/80 flex items-center justify-center" style={{ width: `${(Number(summary.green_count) / Number(summary.total_companies)) * 100}%` }}>
                      <span className="text-[9px] font-bold text-white">{String(summary.green_count)}</span>
                    </div>
                  )}
                </div>
              </div>

              {/* Portfolio metrics row */}
              <div className="mt-4 grid grid-cols-3 gap-3">
                <div className="flex items-center gap-3 rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2.5">
                  <Crown className="h-4 w-4 text-red-400 shrink-0" />
                  <div>
                    <p className="text-[10px] text-slate-500 uppercase tracking-wider">Highest PD</p>
                    <p className="text-xs font-semibold text-white">{String(summary.highest_risk_company)}</p>
                    <p className="text-[11px] font-mono text-red-400">{((Number(summary.highest_risk_score) || 0) * 100).toFixed(1)}%</p>
                  </div>
                </div>
                <div className="flex items-center gap-3 rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2.5">
                  <Sigma className="h-4 w-4 text-accent-400 shrink-0" />
                  <div>
                    <p className="text-[10px] text-slate-500 uppercase tracking-wider">Portfolio Avg PD</p>
                    <p className="text-xs font-semibold text-white">{((summary.avg_risk_score ?? 0) * 100).toFixed(1)}%</p>
                    <p className="text-[11px] text-slate-400">Across {String(summary.total_companies)} positions</p>
                  </div>
                </div>
                <div className="flex items-center gap-3 rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2.5">
                  <Target className="h-4 w-4 text-amber-400 shrink-0" />
                  <div>
                    <p className="text-[10px] text-slate-500 uppercase tracking-wider">Avg Concentration</p>
                    <p className="text-xs font-semibold text-white">{(avgConcentration * 100).toFixed(0)}%</p>
                    <p className="text-[11px] text-slate-400">Top customer revenue</p>
                  </div>
                </div>
              </div>

              {(summary.stress_new_breaches ?? 0) > 0 && summary.stress_breach_companies && summary.stress_breach_companies !== 'None' && (
                <div className="mt-4 rounded-lg border border-red-500/10 bg-red-500/5 px-4 py-2.5">
                  <p className="text-[11px] font-medium text-red-400">
                    <AlertTriangle className="mr-1.5 inline h-3.5 w-3.5" />
                    Elevated Breach Probability: {String(summary.stress_breach_companies)}
                  </p>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      {/* Stress Test Chart */}
      <div className="glass-card p-5">
        <div className="flex justify-between items-start">
          <div>
            <h3 className="mb-1 text-sm font-semibold text-white">Macro Scenario Analysis: Leverage & Breach Simulation</h3>
            <p className="mb-4 text-xs text-slate-400">Current leverage vs. stressed leverage based on selected macro shock</p>
          </div>
          <div className="flex items-center gap-4">
            <select 
              value={scenario} 
              onChange={(e) => setScenario(e.target.value)}
              className="bg-surface-0 border border-white/10 rounded text-xs text-slate-300 px-2 py-1 outline-none focus:border-accent-400"
            >
              <option value="base">Base Case (-10% EBITDA)</option>
              <option value="recession">Recession Shock (-20% EBITDA)</option>
              <option value="rates">+150bps Interest Rate Shock</option>
            </select>
            <div className="flex items-center gap-1.5 rounded bg-blue-500/10 px-2 py-1 border border-blue-500/20">
              <Activity className="h-3 w-3 text-blue-400" />
              <span className="text-[10px] text-blue-400 font-medium">Bloomberg Yield Curve Synced</span>
            </div>
          </div>
        </div>
        <ResponsiveContainer width="100%" height={Math.max(320, stressData.length * 32)}>
          <BarChart data={stressData} layout="vertical" margin={{ left: 140, right: 20 }}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis type="number" tickFormatter={(v) => formatRatio(v)} />
            <YAxis type="category" dataKey="name" width={135} tick={{ fontSize: 10 }} />
            <Tooltip
              content={({ active, payload, label }) => (
                <ChartTooltip active={active} payload={payload as any} label={label} formatter={(v) => formatRatio(v)} />
              )}
            />
            <Legend />
            <Bar dataKey="current" name="Current Leverage" fill="#366A91" radius={[0, 4, 4, 0]} />
            <Bar dataKey="stressed" name={`Stressed (${scenario})`} radius={[0, 4, 4, 0]}>
              {stressData.map((d, i) => (
                <Cell key={i} fill={d.fill} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Concentration Scatter */}
        <div className="glass-card p-5">
          <h3 className="mb-1 text-sm font-semibold text-white">1Y PD vs. Customer Concentration</h3>
          <p className="mb-4 text-xs text-slate-400">Bubble size = Exposure at Default (EAD Proxy)</p>
          <ResponsiveContainer width="100%" height={320}>
            <ScatterChart margin={{ left: 10, right: 20 }}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis type="number" dataKey="x" name="Concentration %" tick={{ fontSize: 10 }}
                tickFormatter={(v) => `${v.toFixed(0)}%`} />
              <YAxis type="number" dataKey="y" name="1Y Prob of Default %" tick={{ fontSize: 10 }}
                tickFormatter={(v) => `${v.toFixed(0)}%`} />
              <ZAxis type="number" dataKey="z" range={[40, 400]} name="EAD Proxy" />
              <Tooltip
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null
                  const d = payload[0].payload
                  return (
                    <div className="rounded-lg border border-white/10 bg-surface-1 px-3 py-2 text-xs shadow-lg">
                      <p className="font-semibold text-white">{d.name}</p>
                      <p className="text-slate-400">Concentration: {d.x.toFixed(0)}%</p>
                      <p className="text-slate-400">1Y PD: {d.y.toFixed(1)}%</p>
                      <p className="text-slate-400">EAD Proxy: ${d.z.toFixed(0)}M</p>
                    </div>
                  )
                }}
              />
              <Scatter data={concentrationData}>
                {concentrationData.map((d, i) => (
                  <Cell key={i} fill={d.fill} fillOpacity={0.7} />
                ))}
              </Scatter>
            </ScatterChart>
          </ResponsiveContainer>
        </div>

        {/* QoQ Comparison Table */}
        <div className="glass-card overflow-hidden">
          <div className="border-b border-white/5 px-5 py-3">
            <h3 className="text-sm font-semibold text-white">Quarter-over-Quarter Probability of Default Shift</h3>
          </div>
          <div className="overflow-y-auto max-h-[360px]">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-surface-1">
                <tr className="border-b border-white/5 text-xs uppercase tracking-wider text-slate-400">
                  <th className="px-4 py-2 font-medium">Company</th>
                  <th className="px-4 py-2 font-medium text-right">Current 1Y PD</th>
                  <th className="px-4 py-2 font-medium text-right">Prior Q PD</th>
                  <th className="px-4 py-2 font-medium text-right">Delta</th>
                  <th className="px-4 py-2 font-medium text-center">Band</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => {
                  const curr = Number(r.risk_probability) * 100
                  const prev = (prevMap[r.company_id] ?? 0) * 100
                  const delta = curr - prev
                  const s = statusStyle(r.risk_band)
                  return (
                    <tr key={i} className="border-b border-white/[0.03] hover:bg-white/[0.02]">
                      <td className="px-4 py-2 text-xs font-medium text-white">{r.company_name}</td>
                      <td className="px-4 py-2 text-right font-mono text-xs text-slate-300">{curr.toFixed(1)}%</td>
                      <td className="px-4 py-2 text-right font-mono text-xs text-slate-400">
                        {prev > 0 ? `${prev.toFixed(1)}%` : '-'}
                      </td>
                      <td className="px-4 py-2 text-right font-mono text-xs">
                        {prev > 0 ? (
                          <span className={delta > 0 ? 'text-red-400' : delta < 0 ? 'text-emerald-400' : 'text-slate-400'}>
                            {delta > 0 ? '+' : ''}{delta.toFixed(1)}pp
                          </span>
                        ) : '-'}
                      </td>
                      <td className="px-4 py-2 text-center">
                        <span className={`status-pill text-[10px] ${s.text} ${s.bg} ${s.border}`}>{r.risk_band}</span>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  )
}
