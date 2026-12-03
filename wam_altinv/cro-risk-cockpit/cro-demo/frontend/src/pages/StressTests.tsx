import { useState, useEffect } from 'react'
import { darkTooltipProps } from '@/lib/chartTheme'
import { useFund, isScotiaFund } from '@/context/FundContext'
import { fetchApi, postApi } from '@/lib/api'
import { formatCurrency, formatPct } from '@/lib/formatters'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  Cell, ReferenceLine,
} from 'recharts'
import { Zap, TrendingDown, Play, Activity, Info, GitBranch } from 'lucide-react'
import LineageModal, { type LineageNode } from '@/components/LineageModal'

// Monte Carlo end-to-end lineage — what to show next to the MLflow panel.
// This is the data + model + serving + result chain a regulator / model-risk
// officer would walk through to verify reproducibility.
const MC_LINEAGE: LineageNode[] = [
  { label: 'positions',                    sub: 'Delta · current book (DV01, CS01, MV per row)',                kind: 'silver'  },
  { label: 'var_history',                  sub: 'Delta · 252 days of fund-level VaR/ES per fund',               kind: 'gold'    },
  { label: 'EWMA covariance · λ=0.94',     sub: 'RiskMetrics calibration computed from var_history returns',    kind: 'gold'    },
  { label: 'MLflow Experiment',            sub: 'monte_carlo_v1 · runs logged with input params + metrics',     kind: 'mlflow'  },
  { label: 'UC Registered Model',          sub: 'serverless_stable_suresh_catalog.global_risk_cockpit.monte_carlo_risk_model v1', kind: 'mlflow' },
  { label: 'Model Serving Endpoint',       sub: 'global-risk-cockpit-mc · serverless · scale-to-zero',          kind: 'serving' },
  { label: 'Stress Tests result',          sub: '10K-path P&L distribution · VaR 95/99 · ES 97.5%',             kind: 'output'  },
]

interface Scenario {
  id: string; name: string; description: string; shocks: Record<string, number>
}

interface MonteCarloResult {
  simulations: number
  mean_impact: number
  mean_impact_pct: number
  var_95: number
  var_95_pct: number
  var_99: number
  var_99_pct: number
  cvar_95: number
  cvar_99: number
  best_case: number
  worst_case: number
  std_dev: number
  distribution: Array<{ bucket_mid: number; count: number; is_loss: boolean }>
  percentiles: Record<string, number>
  mean_impact_by_asset_class: Record<string, number>
  // MLflow provenance
  _source?: string
  _endpoint?: string
  _latency_ms?: number
}

interface StressResult {
  scenario_name: string
  fund_id: string
  current_nav: number
  projected_nav: number
  nav_change: number
  nav_change_pct: number
  impact_by_asset_class: Record<string, number>
  worst_positions: any[]
  monte_carlo: MonteCarloResult
}

function StatCard({ label, value, sub, highlight }: { label: string; value: string; sub?: string; highlight?: 'danger' | 'success' | 'warning' }) {
  const colours = {
    danger: 'text-red-400',
    success: 'text-emerald-400',
    warning: 'text-amber-400',
  }
  return (
    <div className="bg-[#0B1220] rounded-xl p-4  border border-[#1E3A5F]">
      <p className="text-[11px] text-slate-400 font-medium uppercase tracking-wide">{label}</p>
      <p className={`text-base font-bold mt-1 ${highlight ? colours[highlight] : 'text-white'}`}>{value}</p>
      {sub && <p className="text-[11px] text-slate-500 mt-0.5">{sub}</p>}
    </div>
  )
}

export default function StressTests() {
  const { selectedFund } = useFund()
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [lineageOpen, setLineageOpen] = useState(false)
  const [result, setResult] = useState<StressResult | null>(null)
  const [running, setRunning] = useState(false)
  const [tab, setTab] = useState<'summary' | 'montecarlo'>('summary')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetchApi<Scenario[]>('/api/stress-test/scenarios').then(setScenarios).catch(() => {})
  }, [])

  const runScenario = async (scenarioId: string) => {
    setSelected(scenarioId)
    setRunning(true)
    setResult(null)
    setError(null)
    setTab('summary')
    try {
      const res = await postApi<StressResult & { error?: string }>('/api/stress-test/run', {
        scenario_name: scenarioId,
        fund_id: selectedFund,
        simulations: 10000,
      })
      if ((res as any).error) {
        setError((res as any).error)
      } else {
        setResult(res as StressResult)
      }
    } catch (e: any) {
      setError(e?.message ?? 'Stress test failed — please try again.')
    }
    setRunning(false)
  }

  const impactData = result
    ? Object.entries(result.impact_by_asset_class).map(([cls, val]) => ({ name: cls, value: val as number }))
    : []

  const mc = result?.monte_carlo

  // Fund-aware scenario framing — FRTB IMA only applies to bank trading books.
  // Asset-manager and multi-asset funds get appropriate alternative framings.
  const _isScotia = isScotiaFund(selectedFund)
  const _isMultiAsset = ['MULTI_MANAGER', 'MACRO_OPP'].includes(selectedFund)
  const scenarioTitle = _isScotia
    ? 'FRTB IMA-aligned Pre-Canned Scenarios'
    : _isMultiAsset
    ? 'Macro Stress Scenarios'
    : 'Investment-Mandate Stress Scenarios'
  const scenarioSubtitle = _isScotia
    ? 'Bank trading book · Expected Shortfall at 97.5% (FRTB IMA convention) · 10,000-path Monte Carlo'
    : _isMultiAsset
    ? 'Cross-asset macro shocks · VaR 95/99 + ES 97.5% · 10,000-path Monte Carlo'
    : 'Mandate-driven stress scenarios · VaR 95/99 · 10,000-path Monte Carlo'

  return (
    <div className="space-y-6">
      {/* Scenario header */}
      <div className="flex items-baseline justify-between">
        <div>
          <h2 className="text-sm font-bold text-slate-200 uppercase tracking-widest">{scenarioTitle}</h2>
          <p className="text-xs text-slate-400 mt-0.5">{scenarioSubtitle}</p>
        </div>
      </div>

      {/* Scenario Grid */}
      <div className="grid grid-cols-3 gap-4">
        {scenarios.map((s) => (
          <div
            key={s.id}
            onClick={() => runScenario(s.id)}
            className={`bg-[#0B1220] rounded-xl p-5  border cursor-pointer transition-all hover:shadow-md ${
              selected === s.id ? 'border-brand-primary ring-2 ring-brand-primary/20' : 'border-[#1E3A5F]'
            }`}
          >
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-sm font-semibold text-white">{s.name}</h3>
                <p className="text-xs text-slate-400 mt-1">{s.description}</p>
              </div>
              <Zap className="w-5 h-5 text-amber-400 flex-shrink-0" />
            </div>
            <div className="flex flex-wrap gap-1.5 mt-3">
              {Object.entries(s.shocks).map(([cls, pct]) => (
                <span key={cls} className={`text-[10px] font-medium px-1.5 py-0.5 rounded ${
                  pct < 0 ? 'bg-red-500/10 text-red-400' : 'bg-emerald-500/10 text-emerald-400'
                }`}>
                  {cls}: {pct > 0 ? '+' : ''}{(pct * 100).toFixed(0)}%
                </span>
              ))}
            </div>
            <button className="mt-3 flex items-center gap-1 text-xs font-medium text-databricks-red">
              <Play className="w-3 h-3" /> Run Monte Carlo
            </button>
          </div>
        ))}
      </div>

      {/* Loading state */}
      {running && (
        <div className="bg-[#0B1220] rounded-xl p-12 text-center  border border-[#1E3A5F]">
          <Activity className="w-8 h-8 text-databricks-red mx-auto animate-pulse mb-3" />
          <p className="text-sm text-slate-400">Running 10,000 Monte Carlo paths via Databricks Model Serving…</p>
          <p className="text-xs text-slate-500 mt-1">First run may take ~60s to wake the endpoint</p>
        </div>
      )}

      {/* Error state */}
      {error && !running && (
        <div className="bg-red-500/10 border border-red-500/40 rounded-xl p-4 text-sm text-red-400 flex items-start gap-2">
          <TrendingDown className="w-4 h-4 flex-shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold">Simulation failed</p>
            <p className="text-xs mt-0.5 text-red-500">{error}</p>
          </div>
        </div>
      )}

      {/* Results */}
      {result && !running && (
        <div className="space-y-4">
          {/* Tabs */}
          <div className="flex gap-1 bg-[#143460] p-1 rounded-lg w-fit">
            <button
              onClick={() => setTab('summary')}
              className={`px-4 py-1.5 rounded-md text-sm font-medium transition-colors ${
                tab === 'summary' ? 'bg-[#0B1220]  text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Summary
            </button>
            <button
              onClick={() => setTab('montecarlo')}
              className={`px-4 py-1.5 rounded-md text-sm font-medium transition-colors flex items-center gap-1.5 ${
                tab === 'montecarlo' ? 'bg-[#0B1220]  text-white' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              <Activity className="w-3.5 h-3.5" />
              Monte Carlo
            </button>
          </div>

          {/* ─── SUMMARY TAB ─── */}
          {tab === 'summary' && (
            <div className="space-y-4">
              {/* KPI row */}
              <div className="grid grid-cols-4 gap-4">
                <div className="bg-[#0B1220] rounded-xl p-5  border border-[#1E3A5F]">
                  <p className="text-xs text-slate-400 font-medium">Scenario</p>
                  <p className="text-sm font-bold text-white mt-1">{result.scenario_name}</p>
                </div>
                <div className="bg-[#0B1220] rounded-xl p-5  border border-[#1E3A5F]">
                  <p className="text-xs text-slate-400 font-medium">Current NAV</p>
                  <p className="text-lg font-bold text-white mt-1">{formatCurrency(result.current_nav, true)}</p>
                </div>
                <div className="bg-[#0B1220] rounded-xl p-5  border border-[#1E3A5F]">
                  <p className="text-xs text-slate-400 font-medium">Expected NAV</p>
                  <p className="text-lg font-bold text-white mt-1">{formatCurrency(result.projected_nav, true)}</p>
                </div>
                <div className={`bg-[#0B1220] rounded-xl p-5  border-2 ${result.nav_change < 0 ? 'border-brand-danger' : 'border-brand-success'}`}>
                  <p className="text-xs text-slate-400 font-medium">Expected Impact</p>
                  <p className={`text-lg font-bold mt-1 ${result.nav_change < 0 ? 'text-red-400' : 'text-emerald-400'}`}>
                    {formatCurrency(result.nav_change, true)} ({result.nav_change_pct.toFixed(2)}%)
                  </p>
                </div>
              </div>

              {/* Impact by Asset Class */}
              <div className="bg-[#0B1220] rounded-xl p-5  border border-[#1E3A5F]">
                <h3 className="text-sm font-semibold text-slate-200 mb-4 flex items-center gap-2">
                  <TrendingDown className="w-4 h-4 text-red-400" />
                  Expected Impact by Asset Class
                </h3>
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={impactData} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" horizontal={false} />
                    <XAxis type="number" tick={{ fontSize: 11, fill: '#94A3B8' }} tickFormatter={(v) => formatCurrency(v, true)} />
                    <YAxis type="category" dataKey="name" tick={{ fontSize: 12, fill: '#94A3B8' }} width={120} />
                    <Tooltip {...darkTooltipProps} formatter={(v: number) => formatCurrency(v, true)} />
                    <ReferenceLine x={0} stroke="#666" />
                    <Bar dataKey="value" radius={[0, 4, 4, 0]}>
                      {impactData.map((entry, i) => (
                        <Cell key={i} fill={entry.value < 0 ? '#FF3621' : '#00A972'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Worst Hit Positions */}
              <div className="bg-[#0B1220] rounded-xl p-5  border border-[#1E3A5F]">
                <h3 className="text-sm font-semibold text-slate-200 mb-3">Worst Hit Positions (Expected)</h3>
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-[#1E3A5F] bg-white/[0.02]">
                      <th className="px-3 py-2 text-left text-xs font-semibold text-slate-400">Ticker</th>
                      <th className="px-3 py-2 text-left text-xs font-semibold text-slate-400">Name</th>
                      <th className="px-3 py-2 text-left text-xs font-semibold text-slate-400">Class</th>
                      <th className="px-3 py-2 text-right text-xs font-semibold text-slate-400">Market Value</th>
                      <th className="px-3 py-2 text-right text-xs font-semibold text-slate-400">Expected Impact</th>
                      <th className="px-3 py-2 text-right text-xs font-semibold text-slate-400">Shock</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#143460]">
                    {result.worst_positions.slice(0, 10).map((p: any, i: number) => (
                      <tr key={i} className="hover:bg-white/[0.02]">
                        <td className="px-3 py-2 font-medium text-databricks-red">{p.ticker}</td>
                        <td className="px-3 py-2 text-slate-200">{p.asset_name}</td>
                        <td className="px-3 py-2 text-slate-300">{p.asset_class}</td>
                        <td className="px-3 py-2 text-right font-mono font-semibold text-white">{formatCurrency(p.current_value, true)}</td>
                        <td className={`px-3 py-2 text-right font-mono font-medium ${p.impact < 0 ? 'text-red-400' : 'text-emerald-400'}`}>
                          {formatCurrency(p.impact, true)}
                        </td>
                        <td className={`px-3 py-2 text-right font-mono ${p.impact_pct < 0 ? 'text-red-400' : 'text-emerald-400'}`}>
                          {formatPct(p.impact_pct)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ─── MONTE CARLO TAB ─── */}
          {tab === 'montecarlo' && mc && (
            <div className="space-y-4">
              {/* MLflow Provenance Banner */}
              {mc._source === 'mlflow_endpoint' ? (
                <div className="flex items-start gap-3 bg-[#0B2545]/5 border border-[#0066B3]/20 rounded-xl p-3">
                  <div className="flex-shrink-0 mt-0.5">
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                      <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" stroke="#FF3621" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-[11px] font-bold text-[#0066B3] uppercase tracking-wide">Databricks MLflow · Model Serving</span>
                      <span className="bg-green-100 text-emerald-300 text-[10px] font-semibold px-1.5 py-0.5 rounded-full">LIVE ENDPOINT</span>
                      {mc._latency_ms && <span className="text-[10px] text-slate-500">{mc._latency_ms}ms</span>}
                    </div>
                    <div className="mt-1.5 flex flex-wrap gap-x-5 gap-y-1">
                      <span className="text-[10px] text-slate-400">
                        <span className="text-slate-500">Model</span>{' '}
                        <span className="font-mono text-slate-200">monte_carlo_risk_model v1</span>
                      </span>
                      <span className="text-[10px] text-slate-400">
                        <span className="text-slate-500">Endpoint</span>{' '}
                        <span className="font-mono text-slate-200">{mc._endpoint}</span>
                      </span>
                      <span className="text-[10px] text-slate-400">
                        <span className="text-slate-500">Calibration</span>{' '}
                        <span className="font-mono text-slate-200">EWMA λ=0.94 · 252d VaR history</span>
                      </span>
                      <span className="text-[10px] text-slate-400">
                        <span className="text-slate-500">Registered in</span>{' '}
                        <span className="font-mono text-slate-200">Unity Catalog</span>
                      </span>
                    </div>
                  </div>
                  <button
                    onClick={() => setLineageOpen(true)}
                    className="flex-shrink-0 flex items-center gap-1.5 text-xs font-semibold text-[#0066B3] hover:bg-[#0066B3]/10 border border-[#0066B3]/30 px-3 py-1.5 rounded-md transition-colors"
                    title="View end-to-end UC lineage: positions → calibration → MLflow → serving → result"
                  >
                    <GitBranch className="w-3.5 h-3.5" /> View Lineage
                  </button>
                </div>
              ) : (
                <div className="flex items-start gap-2 bg-amber-500/10 border border-amber-500/30 rounded-xl p-3 text-xs text-amber-300">
                  <Info className="w-4 h-4 flex-shrink-0 mt-0.5" />
                  <div className="flex-1">
                    Running <strong>local fallback</strong> simulation — Databricks Model Serving endpoint unavailable.
                    Using EWMA-calibrated volatilities with RiskMetrics λ=0.94 correlation model.
                  </div>
                  <button
                    onClick={() => setLineageOpen(true)}
                    className="flex-shrink-0 flex items-center gap-1.5 text-xs font-semibold text-amber-300 hover:bg-amber-100 border border-amber-300 px-3 py-1 rounded-md transition-colors"
                    title="View end-to-end UC lineage"
                  >
                    <GitBranch className="w-3.5 h-3.5" /> View Lineage
                  </button>
                </div>
              )}

              {/* Info banner */}
              <div className="flex items-start gap-2 bg-blue-500/10 border border-blue-500/30 rounded-xl p-3 text-xs text-blue-300">
                <Info className="w-4 h-4 flex-shrink-0 mt-0.5" />
                <span>
                  <strong>{mc.simulations.toLocaleString()} simulations</strong> run using correlated multivariate normal returns.
                  Each asset class return = scenario shock + stochastic volatility. Results show the full P&L distribution for this fund under the selected scenario.
                </span>
              </div>

              {/* MC KPIs */}
              <div className="grid grid-cols-4 gap-3">
                <StatCard
                  label="Mean Impact"
                  value={formatCurrency(mc.mean_impact, true)}
                  sub={`${mc.mean_impact_pct.toFixed(2)}% of NAV`}
                  highlight={mc.mean_impact < 0 ? 'danger' : 'success'}
                />
                <StatCard
                  label="VaR 95% (1D)"
                  value={formatCurrency(mc.var_95, true)}
                  sub={`${mc.var_95_pct.toFixed(2)}% of NAV`}
                  highlight="danger"
                />
                <StatCard
                  label="VaR 99% (1D)"
                  value={formatCurrency(mc.var_99, true)}
                  sub={`${mc.var_99_pct.toFixed(2)}% of NAV`}
                  highlight="danger"
                />
                <StatCard
                  label="Expected Shortfall (ES, 97.5%)"
                  value={formatCurrency(mc.cvar_95, true)}
                  sub={_isScotia
                    ? 'FRTB IMA regulatory metric — replaces VaR'
                    : 'Avg. loss in worst 2.5% of paths'}
                  highlight="danger"
                />
              </div>

              <div className="grid grid-cols-3 gap-3">
                <StatCard
                  label="Std Deviation"
                  value={formatCurrency(mc.std_dev, true)}
                  sub="Outcome uncertainty"
                />
                <StatCard
                  label="Best Case (97.5%)"
                  value={formatCurrency(mc.best_case, true)}
                  highlight="success"
                />
                <StatCard
                  label="Worst Case (2.5%)"
                  value={formatCurrency(mc.worst_case, true)}
                  highlight="danger"
                />
              </div>

              {/* Distribution histogram */}
              <div className="bg-[#0B1220] rounded-xl p-5  border border-[#1E3A5F]">
                <h3 className="text-sm font-semibold text-slate-200 mb-1 flex items-center gap-2">
                  <Activity className="w-4 h-4 text-databricks-red" />
                  Portfolio P&L Distribution ({mc.simulations.toLocaleString()} paths)
                </h3>
                <p className="text-xs text-slate-500 mb-4">
                  Histogram of simulated P&L outcomes. Red bars = loss, green bars = gain.
                  Vertical lines show VaR 95% and VaR 99% thresholds.
                </p>
                <ResponsiveContainer width="100%" height={320}>
                  <BarChart data={mc.distribution} barCategoryGap={1}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f5f5f5" vertical={false} />
                    <XAxis
                      dataKey="bucket_mid"
                      type="number"
                      domain={['dataMin', 'dataMax']}
                      tickFormatter={(v) => formatCurrency(v, true)}
                      tick={{ fontSize: 10, fill: '#94A3B8' }}
                      tickCount={7}
                    />
                    <YAxis tick={{ fontSize: 10, fill: '#94A3B8' }} />
                    <Tooltip
                      formatter={(v: number) => [v.toLocaleString(), 'Simulations']}
                      labelFormatter={(v: number) => `P&L ≈ ${formatCurrency(v, true)}`}
                    />
                    <ReferenceLine
                      x={mc.var_95}
                      stroke="#FF3621"
                      strokeDasharray="4 2"
                      label={{ value: 'VaR 95%', position: 'insideTopRight', fontSize: 10, fill: '#FF3621' }}
                    />
                    <ReferenceLine
                      x={mc.var_99}
                      stroke="#8B0000"
                      strokeDasharray="4 2"
                      label={{ value: 'VaR 99%', position: 'insideTopLeft', fontSize: 10, fill: '#8B0000' }}
                    />
                    <ReferenceLine x={0} stroke="#555" strokeWidth={1.5} />
                    <Bar dataKey="count" radius={0}>
                      {mc.distribution.map((entry, i) => (
                        <Cell key={i} fill={entry.is_loss ? '#FF3621' : '#00A972'} fillOpacity={0.8} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Percentile table */}
              <div className="bg-[#0B1220] rounded-xl p-5  border border-[#1E3A5F]">
                <h3 className="text-sm font-semibold text-slate-200 mb-3">P&L Percentile Table</h3>
                <div className="grid grid-cols-9 gap-2">
                  {Object.entries(mc.percentiles).map(([k, v]) => (
                    <div key={k} className="text-center">
                      <p className="text-[10px] text-slate-400 font-medium">{k.toUpperCase()}</p>
                      <p className={`text-xs font-bold mt-0.5 ${v < 0 ? 'text-red-400' : 'text-emerald-400'}`}>
                        {formatCurrency(v, true)}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      <LineageModal
        open={lineageOpen}
        onClose={() => setLineageOpen(false)}
        title="Monte Carlo Lineage · Reproducible Run"
        subtitle="monte_carlo_risk_model v1"
        intro="Pulled live from Unity Catalog via /api/2.0/lineage-tracking/table-lineage. Every Delta table that fed the simulation is shown — plus the MLflow-registered pyfunc and the Model Serving endpoint. Every input parameter and output metric is logged in MLflow for model-risk reproducibility."
        flow={MC_LINEAGE}
        endpoint="/api/lineage/monte-carlo"
      />
    </div>
  )
}
