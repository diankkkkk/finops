import { useState, useEffect } from 'react'
import { darkTooltipProps } from '@/lib/chartTheme'
import { useFund, isScotiaFund } from '@/context/FundContext'
import { usePortfolioSummary, useAssetBreakdown } from '@/hooks/usePortfolio'
import { useVarHistory, useRiskLimits } from '@/hooks/useRiskMetrics'
import { useAlertsSummary } from '@/hooks/useAlerts'
import { useFactorRisk, useBenchmarks } from '@/hooks/useAnalytics'
import { formatCurrency, tf } from '@/lib/formatters'
import RiskSignals from '@/components/RiskSignals'
import YieldCurveSnapshot from '@/components/YieldCurveSnapshot'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, BarChart, Bar, Cell, ReferenceLine,
} from 'recharts'
import { AlertTriangle, TrendingDown, TrendingUp } from 'lucide-react'

function Metric({ label, value, sub, color }: { label: string; value: string; sub?: string; color?: string }) {
  return (
    <div className="flex flex-col">
      <span className="text-[9px] font-bold uppercase tracking-[0.15em] text-slate-400">{label}</span>
      <span className={`text-lg font-bold tabular-nums mt-0.5 ${color ?? 'text-white'}`}>{value}</span>
      {sub && <span className="text-[10px] text-slate-400 mt-0.5">{sub}</span>}
    </div>
  )
}

const FACTOR_COLORS: Record<string, string> = {
  Market: '#003C71', Style: '#0066B3', Sector: '#4A90D9',
  Country: '#6BA8E5', Currency: '#8EC4F0', Specific: '#94A3B8',
}

const LIMIT_STATUS: Record<string, string> = {
  Breach: 'text-red-400 bg-red-500/10',
  Warning: 'text-amber-400 bg-amber-500/10',
  OK: 'text-emerald-400 bg-emerald-500/10',
}

export default function Overview() {
  const { selectedFund } = useFund()
  const { benchmarks, default_id: defaultBenchmark } = useBenchmarks(selectedFund)
  const [selectedBenchmark, setSelectedBenchmark] = useState<string>('')
  // When the fund changes (or benchmarks load), reset to the fund's natural default
  useEffect(() => {
    if (defaultBenchmark) setSelectedBenchmark(defaultBenchmark)
  }, [selectedFund, defaultBenchmark])
  const { data: summary, loading } = usePortfolioSummary(selectedFund)
  const { data: assets } = useAssetBreakdown(selectedFund)
  const { data: varHistory } = useVarHistory(selectedFund, 90)
  const { data: limits } = useRiskLimits(selectedFund)
  const { data: alerts } = useAlertsSummary(selectedFund)
  const { data: fr } = useFactorRisk(selectedFund, selectedBenchmark)

  if (loading || !summary) {
    return <div className="flex items-center justify-center h-64 text-[12px] text-slate-400">Loading portfolio data…</div>
  }

  const factorBars = fr?.factor_groups?.map((f: any) => ({
    name: f.group, value: f.contribution_pct, color: FACTOR_COLORS[f.group] ?? '#94A3B8',
  })) ?? []

  const assetBars = assets.map((a: any) => ({
    name: a.asset_class,
    value: Math.abs(a.total_value / 1e6),
    pnl: a.total_pnl,
  }))

  const pnlPos = summary.daily_pnl >= 0

  return (
    <div className="space-y-4">
      {/* ── Metrics strip ── */}
      <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
        <div className="grid grid-cols-8 gap-6 divide-x divide-[#143460]">
          <Metric label="Total NAV" value={formatCurrency(summary.total_nav, true)} />
          <div className="pl-6">
            <Metric
              label="Daily P&L"
              value={formatCurrency(summary.daily_pnl, true)}
              sub={`${(summary.daily_pnl_pct ?? 0) >= 0 ? '+' : ''}${tf(summary.daily_pnl_pct)}%`}
              color={pnlPos ? 'text-emerald-400' : 'text-red-400'}
            />
          </div>
          <div className="pl-6"><Metric label="MTD P&L" value={formatCurrency(summary.mtd_pnl, true)} color={(summary.mtd_pnl ?? 0) >= 0 ? 'text-emerald-400' : 'text-red-400'} /></div>
          <div className="pl-6"><Metric label="VaR 95% 1D" value={formatCurrency(summary.var_95_1d, true)} /></div>
          <div className="pl-6"><Metric label="VaR 99% 1D" value={formatCurrency(summary.var_99_1d, true)} /></div>
          <div className="pl-6"><Metric label="Sharpe Ratio" value={tf(summary.sharpe_ratio)} /></div>
          <div className="pl-6"><Metric label="Max Drawdown" value={summary.max_drawdown == null ? '—' : `${Math.abs(summary.max_drawdown).toFixed(1)}%`} color="text-red-400" /></div>
          <div className="pl-6">
            <Metric
              label="Active Alerts"
              value={String(alerts?.active ?? 0)}
              sub={alerts?.critical ? `${alerts.critical} critical` : 'None critical'}
              color={(alerts?.critical ?? 0) > 0 ? 'text-red-400' : 'text-emerald-400'}
            />
          </div>
        </div>
      </div>

      {/* ── Risk metrics strip ── */}
      {fr && (
        <div className="bg-barra-navy border border-[#143460] rounded p-4">
          <div className="grid grid-cols-6 gap-6 divide-x divide-[#1E3A5F]">
            <div>
              <span className="text-[9px] font-bold uppercase tracking-widest text-ondark-label">Active Risk (TE)</span>
              <p className="text-xl font-bold text-white tabular-nums mt-0.5">{tf(fr.active_risk)}%</p>
              <p className="text-[10px] text-ondark-muted">vs {fr.benchmark}</p>
            </div>
            <div className="pl-6">
              <span className="text-[9px] font-bold uppercase tracking-widest text-ondark-label">Total Risk</span>
              <p className="text-xl font-bold text-white tabular-nums mt-0.5">{tf(fr.total_risk)}%</p>
              <p className="text-[10px] text-ondark-muted">Ann. volatility</p>
            </div>
            <div className="pl-6">
              <span className="text-[9px] font-bold uppercase tracking-widest text-ondark-label">Info Ratio</span>
              <p className={`text-xl font-bold tabular-nums mt-0.5 ${(fr.info_ratio ?? 0) >= 0.5 ? 'text-emerald-400' : 'text-amber-400'}`}>{tf(fr.info_ratio)}</p>
            </div>
            <div className="pl-6">
              <span className="text-[9px] font-bold uppercase tracking-widest text-ondark-label">Sharpe Ratio</span>
              <p className="text-xl font-bold text-white tabular-nums mt-0.5">{tf(fr.sharpe)}</p>
            </div>
            <div className="pl-6">
              <span className="text-[9px] font-bold uppercase tracking-widest text-ondark-label">Portfolio Beta</span>
              <p className="text-xl font-bold text-white tabular-nums mt-0.5">{tf(fr.beta)}</p>
            </div>
            <div className="pl-6">
              <span className="text-[9px] font-bold uppercase tracking-widest text-ondark-label">Benchmark</span>
              <select
                value={selectedBenchmark}
                onChange={(e) => setSelectedBenchmark(e.target.value)}
                className="mt-1 w-full text-[12px] font-semibold bg-white/10 text-blue-100 border border-white/20 rounded px-2 py-1 focus:outline-none focus:ring-1 focus:ring-blue-400/50 cursor-pointer hover:bg-white/15 transition-colors"
              >
                {benchmarks.length > 0
                  ? benchmarks.map((b) => (
                      <option key={b.id} value={b.id} className="bg-[#1B1B2F] text-white">
                        {b.label}
                      </option>
                    ))
                  : (
                    <option value="MSCI_WORLD" className="bg-[#1B1B2F] text-white">MSCI World</option>
                  )
                }
              </select>
            </div>
          </div>
        </div>
      )}

      {/* ── Main content row ── */}
      <div className="grid grid-cols-3 gap-4">
        {/* Factor Risk Contribution */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-3">Factor Risk Contribution</h3>
          {factorBars.length > 0 ? (
            <div className="space-y-2.5">
              {factorBars.map((f: any) => (
                <div key={f.name} className="flex items-center gap-3">
                  <span className="text-[11px] text-slate-300 w-20 flex-shrink-0">{f.name}</span>
                  <div className="flex-1 bg-[#143460] rounded-sm h-5 overflow-hidden">
                    <div
                      className="h-full rounded-sm flex items-center justify-end pr-2 transition-all"
                      style={{ width: `${f.value}%`, backgroundColor: f.color }}
                    >
                      <span className="text-[10px] font-bold text-white">{f.value.toFixed(1)}%</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-[11px] text-slate-400">Loading factor data…</div>
          )}
          <p className="mt-3 text-[10px] text-slate-400">% of total active risk by factor group</p>
        </div>

        {/* VaR Trend */}
        <div className="col-span-2 bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-3">Value at Risk — 90 Day Trend</h3>
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={varHistory}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E3A5F" />
              <XAxis dataKey="calc_date" tick={{ fontSize: 10, fill: '#94A3B8' }}
                tickFormatter={(v) => new Date(v).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })} interval={20} />
              <YAxis tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={(v) => `$${(v / 1e6).toFixed(0)}M`} width={48} />
              <Tooltip {...darkTooltipProps} formatter={(v: number) => formatCurrency(v, true)} labelFormatter={(v) => new Date(v).toLocaleDateString()} />
              <Line type="monotone" dataKey="var_95_1d" stroke="#0066B3" strokeWidth={1.5} dot={false} name="VaR 95%" />
              <Line type="monotone" dataKey="var_99_1d" stroke="#B91C1C" strokeWidth={1.5} dot={false} name="VaR 99%" strokeDasharray="4 2" />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* ── Bottom row ── */}
      <div className="grid grid-cols-3 gap-4">
        {/* Asset Exposure */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-3">Exposure by Asset Class ($M)</h3>
          <ResponsiveContainer width="100%" height={160}>
            <BarChart data={assetBars} layout="vertical" barSize={14}>
              <XAxis type="number" tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={(v) => `$${v.toFixed(0)}M`} />
              <YAxis type="category" dataKey="name" tick={{ fontSize: 10, fill: '#94A3B8' }} width={80} />
              <Tooltip {...darkTooltipProps} formatter={(v: number) => `$${v.toFixed(0)}M`} />
              <ReferenceLine x={0} stroke="#CBD5E1" />
              <Bar dataKey="value" radius={2}>
                {assetBars.map((_: any, i: number) => (
                  <Cell key={i} fill={Object.values(FACTOR_COLORS)[i % 5]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* AI Risk Signals — pre-calculated alerts tied to position-level dollar impact */}
        <div className="col-span-2">
          <RiskSignals fundId={selectedFund} />
        </div>

        {/* Yield Curve Snapshot — shown for FI books (rates / credit) */}
        {isScotiaFund(selectedFund) && (
          <div className="col-span-2">
            <YieldCurveSnapshot fundId={selectedFund} />
          </div>
        )}

        {/* Risk Limits */}
        <div className="col-span-2 bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-3">Risk Limit Utilization</h3>
          <table className="w-full">
            <thead>
              <tr className="border-b border-[#1E3A5F]">
                {['Limit', 'Type', 'Current', 'Limit', 'Utilization', 'Status'].map((h) => (
                  <th key={h} className="pb-2 text-[9px] font-bold uppercase tracking-widest text-slate-400 text-left px-2 first:pl-0">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {limits.map((l: any) => {
                const pct = l.utilization_pct * 100
                return (
                  <tr key={l.id} className="hover:bg-white/[0.02]">
                    <td className="py-1.5 px-2 pl-0 text-[11px] font-medium text-slate-200">{l.limit_name}</td>
                    <td className="py-1.5 px-2 text-[11px] text-slate-500">{l.limit_type}</td>
                    <td className="py-1.5 px-2 text-[11px] tabular-nums text-slate-200">{l.current_value.toFixed(2)}</td>
                    <td className="py-1.5 px-2 text-[11px] tabular-nums text-slate-500">{l.limit_value.toFixed(2)}</td>
                    <td className="py-1.5 px-2 w-40">
                      <div className="flex items-center gap-2">
                        <div className="flex-1 bg-[#143460] h-1.5 rounded-full overflow-hidden">
                          <div
                            className={`h-full rounded-full ${l.status === 'Breach' ? 'bg-brand-danger' : l.status === 'Warning' ? 'bg-brand-warning' : 'bg-brand-primary'}`}
                            style={{ width: `${Math.min(pct, 100)}%` }}
                          />
                        </div>
                        <span className="text-[10px] tabular-nums text-slate-500 w-9 text-right">{pct.toFixed(0)}%</span>
                      </div>
                    </td>
                    <td className="py-1.5 px-2">
                      <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded ${LIMIT_STATUS[l.status] ?? LIMIT_STATUS.OK}`}>
                        {l.status}
                      </span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          {(alerts?.active ?? 0) > 0 && (
            <div className="mt-3 flex items-center gap-2 p-2 bg-red-500/10 border border-red-500/30 rounded text-[11px] text-red-400">
              {alerts.critical > 0 ? <TrendingDown className="w-3.5 h-3.5" /> : <AlertTriangle className="w-3.5 h-3.5" />}
              {alerts.active} active breach{alerts.active !== 1 ? 'es' : ''} — {alerts.critical} critical, {alerts.warning} warning
            </div>
          )}
          {(alerts?.active ?? 0) === 0 && (
            <div className="mt-3 flex items-center gap-2 p-2 bg-emerald-500/10 border border-emerald-500/30 rounded text-[11px] text-emerald-400">
              <TrendingUp className="w-3.5 h-3.5" /> All limits within tolerance
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
