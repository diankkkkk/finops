import { useState, useEffect } from 'react'
import { darkTooltipProps } from '@/lib/chartTheme'
import { useNavigate } from 'react-router-dom'
import { fetchApi } from '@/lib/api'
import { useFund } from '@/context/FundContext'
import { formatCurrency, formatPct } from '@/lib/formatters'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell, ReferenceLine,
} from 'recharts'
import { TrendingUp, TrendingDown, Minus, AlertTriangle, AlertCircle, Info, ChevronRight } from 'lucide-react'

const HEALTH_STYLES: Record<string, { dot: string; row: string }> = {
  green: { dot: 'bg-green-500',  row: '' },
  amber: { dot: 'bg-amber-400',  row: 'bg-amber-500/10' },
  red:   { dot: 'bg-red-500',    row: 'bg-red-500/10' },
}

const FUND_COLORS = ['#003C71','#0066B3','#4A90D9','#6BA8E5','#8EC4F0','#3b82f6','#60a5fa','#1E40AF','#1D4ED8','#2563EB','#3730A3']

// Short labels for chart x-axis — extended for Scotia funds
const SHORT_LABELS: Record<string, string> = {
  GLOBAL_ALPHA:      'Global Alpha',
  MACRO_OPP:         'Macro Opp',
  CREDIT_STRAT:      'Credit Strat',
  GLOBAL_CORE_EQ:    'Core Equity',
  WORLD_QUALITY:     'World Quality',
  FINANCIALS_TILT:   'Financials',
  MULTI_MANAGER:     'Multi-Mgr',
  US_CORE_AGG:       'US Agg',
  GLOBAL_CREDIT_OPP: 'Credit Opp',
  SCOTIA_GBM_RATES:  'GBM Rates',
  SCOTIA_GBM_LATAM:  'GBM LatAm',
}

function KPICard({ label, value, sub, accent }: { label: string; value: string; sub?: string; accent?: string }) {
  return (
    <div className="bg-[#0B1220] rounded-lg p-4  border border-[#1E3A5F]">
      <p className="text-[9px] font-bold uppercase tracking-[0.15em] text-slate-400">{label}</p>
      <p className={`text-2xl font-bold mt-1 tabular-nums ${accent ?? 'text-white'}`}>{value}</p>
      {sub && <p className="text-[11px] text-slate-400 mt-0.5">{sub}</p>}
    </div>
  )
}

function DeltaIcon({ v }: { v: number }) {
  if (v > 0) return <TrendingUp className="w-3.5 h-3.5 text-green-500 inline" />
  if (v < 0) return <TrendingDown className="w-3.5 h-3.5 text-red-500 inline" />
  return <Minus className="w-3.5 h-3.5 text-slate-500 inline" />
}

function fmtAsOf(iso?: string) {
  if (!iso) return ''
  try {
    const d = new Date(iso)
    return d.toLocaleString('en-US', {
      month: 'short', day: 'numeric', year: 'numeric',
      hour: '2-digit', minute: '2-digit', timeZoneName: 'short',
    })
  } catch { return iso }
}

export default function CIOView() {
  const [funds, setFunds] = useState<any[]>([])
  const [summary, setSummary] = useState<any>(null)
  const [concentration, setConcentration] = useState<any[]>([])
  const [signalsRollup, setSignalsRollup] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()
  const { setSelectedFund } = useFund()

  useEffect(() => {
    Promise.all([
      fetchApi<any>('/api/cio/fund-comparison'),
      fetchApi<any>('/api/cio/summary'),
      fetchApi<any>('/api/cio/concentration?top_n=6'),
      fetchApi<any>('/api/cio/signals-rollup'),
    ])
      .then(([fc, s, c, sr]) => {
        setFunds(fc.funds || [])
        setSummary(s)
        setConcentration(c.by_issuer || [])
        setSignalsRollup(sr)
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  if (loading || !summary) {
    return <div className="flex items-center justify-center h-64 text-[12px] text-slate-400">Loading IC dashboard…</div>
  }

  const shortName = (f: any) => SHORT_LABELS[f.fund_id] ?? (f.fund_name ?? f.fund_id ?? '')
  const navData = funds.map(f => ({ name: shortName(f), full: f.fund_name, nav: f.nav }))
  const ytdData = funds.map(f => ({ name: shortName(f), full: f.fund_name, ytd: f.ytd_return_pct }))

  const grossVar = summary.gross_var_95 ?? summary.aggregate_var_95 ?? 0
  const divVar   = summary.diversified_var_95 ?? summary.aggregate_var_95 ?? 0
  const divBenefitPct = summary.diversification_benefit_pct ?? 0

  const handleRowClick = (fund_id: string) => {
    setSelectedFund(fund_id)
    navigate('/')
  }

  return (
    <div className="space-y-4">
      {/* As-of strip */}
      <div className="flex items-baseline justify-between">
        <p className="text-[11px] text-slate-400">
          Cross-fund executive view · all 11 funds · live from Unity Catalog
        </p>
        <p className="text-[10px] font-mono text-slate-400">
          As of {fmtAsOf(summary.as_of)}
        </p>
      </div>

      {/* Cross-fund signals rollup banner */}
      {signalsRollup && signalsRollup.n_total > 0 && (
        <div className="bg-gradient-to-r from-[#0B2545] to-[#143460] rounded-lg p-4 text-white">
          <div className="flex items-center gap-4 flex-wrap">
            <div className="flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-amber-400" />
              <span className="text-[10px] font-bold uppercase tracking-widest text-ondark-body">
                Cross-fund risk signals
              </span>
            </div>
            <div className="text-base">
              <span className="font-bold tabular-nums">{signalsRollup.n_total}</span>
              <span className="text-ondark-body text-[11px] ml-1">active</span>
            </div>
            {signalsRollup.n_critical > 0 && (
              <div className="flex items-center gap-1.5 text-[12px]">
                <AlertCircle className="w-3.5 h-3.5 text-red-400" />
                <span className="font-bold">{signalsRollup.n_critical}</span>
                <span className="text-ondark-body">critical</span>
              </div>
            )}
            {signalsRollup.n_warning > 0 && (
              <div className="flex items-center gap-1.5 text-[12px]">
                <AlertTriangle className="w-3.5 h-3.5 text-amber-400" />
                <span className="font-bold">{signalsRollup.n_warning}</span>
                <span className="text-ondark-body">warning</span>
              </div>
            )}
            {signalsRollup.n_info > 0 && (
              <div className="flex items-center gap-1.5 text-[12px]">
                <Info className="w-3.5 h-3.5 text-blue-300" />
                <span className="font-bold">{signalsRollup.n_info}</span>
                <span className="text-ondark-body">info</span>
              </div>
            )}
            {signalsRollup.net_impact !== 0 && (
              <div className="ml-auto flex items-center gap-2 text-[12px]">
                <span className="text-ondark-body">Net est. impact</span>
                <span className={`font-bold tabular-nums ${signalsRollup.net_impact < 0 ? 'text-red-300' : 'text-emerald-300'}`}>
                  {signalsRollup.net_impact >= 0 ? '+' : ''}{formatCurrency(signalsRollup.net_impact, true)}
                </span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Summary KPIs */}
      <div className="grid grid-cols-5 gap-3">
        <KPICard label="Total AUM" value={formatCurrency(summary.total_aum, true)} sub={`${summary.funds_count} funds`} />
        <KPICard label="Σ Standalone VaR" value={formatCurrency(grossVar, true)} sub="Sum of fund-level VaR 95" />
        <KPICard
          label="Diversified VaR"
          value={formatCurrency(divVar, true)}
          sub={`−${divBenefitPct}% diversification benefit`}
          accent="text-emerald-300"
        />
        <KPICard label="Active Alerts" value={String(summary.total_active_alerts)}
          sub={summary.total_active_alerts > 0 ? 'Requires attention' : 'All clear'} />
        <KPICard label="Funds Monitored" value={String(summary.funds_count)} sub="Across all strategies" />
      </div>

      {/* Cross-fund concentration */}
      {concentration.length > 0 && (
        <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F]">
          <div className="px-5 py-3 border-b border-[#1E3A5F] flex items-center justify-between">
            <h2 className="text-[12px] font-bold uppercase tracking-widest text-slate-500">
              Cross-Fund Concentration · Top Issuers
            </h2>
            <span className="text-[10px] text-slate-400">aggregated across all funds</span>
          </div>
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[#1E3A5F] bg-white/[0.02]">
                {['Issuer', 'Funds', 'Positions', 'Total MV', 'Total CS01', 'Total DV01'].map(h => (
                  <th key={h} className="px-4 py-2 text-left text-[10px] font-bold uppercase tracking-wider text-slate-400">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {concentration.map((c: any) => (
                <tr key={c.issuer} className="hover:bg-white/[0.02]">
                  <td className="px-4 py-2 font-semibold text-white text-[12px]">{c.issuer}</td>
                  <td className="px-4 py-2 text-[12px]">
                    <span className={`font-mono font-bold tabular-nums ${c.n_funds >= 2 ? 'text-amber-300' : 'text-slate-500'}`}>
                      {c.n_funds}
                    </span>
                    {c.n_funds >= 2 && (
                      <span className="ml-2 text-[9px] font-bold uppercase tracking-widest text-amber-300 bg-amber-500/10 border border-amber-500/40 rounded px-1 py-0.5">
                        cross-fund
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-2 text-[12px] font-mono tabular-nums text-slate-500">{c.n_positions}</td>
                  <td className="px-4 py-2 text-[12px] font-mono font-semibold tabular-nums text-white">{formatCurrency(c.total_mv, true)}</td>
                  <td className="px-4 py-2 text-[12px] font-mono tabular-nums text-slate-200">{c.total_cs01 ? `$${(c.total_cs01).toLocaleString()}` : '—'}</td>
                  <td className="px-4 py-2 text-[12px] font-mono tabular-nums text-slate-200">{c.total_dv01 ? `$${(c.total_dv01).toLocaleString()}` : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Charts row */}
      <div className="grid grid-cols-2 gap-4">
        <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F] p-5">
          <h2 className="text-[12px] font-bold uppercase tracking-widest text-slate-500 mb-4">NAV by Fund</h2>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={navData} margin={{ left: 0, right: 8, bottom: 32 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#94A3B8' }} angle={-30} textAnchor="end" interval={0} height={50} />
              <YAxis tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={v => formatCurrency(v, true)} />
              <Tooltip {...darkTooltipProps} formatter={(v: any) => [formatCurrency(v, true), 'NAV']} labelFormatter={(_l, p: any) => p?.[0]?.payload?.full ?? _l} />
              <Bar dataKey="nav" radius={[3, 3, 0, 0]}>
                {navData.map((_, i) => <Cell key={i} fill={FUND_COLORS[i % FUND_COLORS.length]} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F] p-5">
          <h2 className="text-[12px] font-bold uppercase tracking-widest text-slate-500 mb-4">YTD Return %</h2>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={ytdData} margin={{ left: 0, right: 8, bottom: 32 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#94A3B8' }} angle={-30} textAnchor="end" interval={0} height={50} />
              <YAxis tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={v => `${v.toFixed(1)}%`} />
              <Tooltip {...darkTooltipProps} formatter={(v: any) => [`${Number(v).toFixed(2)}%`, 'YTD Return']} labelFormatter={(_l, p: any) => p?.[0]?.payload?.full ?? _l} />
              <ReferenceLine y={0} stroke="#94a3b8" />
              <Bar dataKey="ytd" radius={[3, 3, 0, 0]}>
                {ytdData.map((d: any, i) => <Cell key={i} fill={d.ytd >= 0 ? '#22c55e' : '#ef4444'} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Fund comparison table — click row to drill into the fund */}
      <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F]">
        <div className="p-4 border-b border-[#1E3A5F] flex items-center justify-between">
          <h2 className="text-[12px] font-bold uppercase tracking-widest text-slate-500">Cross-Fund Scorecard</h2>
          <span className="text-[10px] text-slate-400">click a row to drill into that fund</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[#1E3A5F] bg-white/[0.02]">
                {['Fund', 'NAV', 'YTD Return', 'Daily P&L', 'VaR 95% (% NAV)', 'Sharpe', 'Max DD', 'Peak Limit', 'Alerts', 'Health', ''].map(h => (
                  <th key={h} className="px-3 py-2.5 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {funds.map((f: any) => {
                const hs = HEALTH_STYLES[f.health] ?? HEALTH_STYLES.green
                return (
                  <tr
                    key={f.fund_id}
                    onClick={() => handleRowClick(f.fund_id)}
                    className={`cursor-pointer hover:bg-blue-500/10 transition-colors ${hs.row}`}
                  >
                    <td className="px-3 py-2.5 font-medium text-white">{f.fund_name}</td>
                    <td className="px-3 py-2.5 font-mono text-right text-slate-200">{formatCurrency(f.nav, true)}</td>
                    <td className={`px-3 py-2.5 font-mono text-right font-medium ${f.ytd_return_pct >= 0 ? 'text-green-600' : 'text-red-600'}`}>
                      <DeltaIcon v={f.ytd_return_pct} /> {formatPct(f.ytd_return_pct)}
                    </td>
                    <td className={`px-3 py-2.5 font-mono text-right ${f.daily_pnl_pct >= 0 ? 'text-green-600' : 'text-red-600'}`}>
                      {formatPct(f.daily_pnl_pct)}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-right text-slate-300">{formatPct(f.var_95_pct)}</td>
                    <td className="px-3 py-2.5 font-mono text-right text-slate-200">{f.sharpe_ratio?.toFixed(2)}</td>
                    <td className="px-3 py-2.5 font-mono text-right text-slate-300">{formatPct(f.max_drawdown * 100)}</td>
                    <td className="px-3 py-2.5">
                      <div className="flex items-center gap-1.5">
                        <div className="flex-1 bg-[#143460] rounded-full h-1.5">
                          <div
                            className="h-1.5 rounded-full"
                            style={{
                              width: `${Math.min(f.risk_budget_used_pct, 100)}%`,
                              backgroundColor: f.risk_budget_used_pct >= 100 ? '#ef4444' : f.risk_budget_used_pct >= 80 ? '#f59e0b' : '#22c55e',
                            }}
                          />
                        </div>
                        <span className="font-mono text-[10px] text-slate-400 w-10 text-right">{f.risk_budget_used_pct?.toFixed(0)}%</span>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-center">
                      {f.active_alerts > 0
                        ? <span className="text-xs font-bold text-red-600">{f.active_alerts}</span>
                        : <span className="text-xs text-slate-500">—</span>}
                    </td>
                    <td className="px-3 py-2.5">
                      <span className={`inline-block w-2.5 h-2.5 rounded-full ${hs.dot}`} />
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <ChevronRight className="w-3.5 h-3.5 text-slate-300 inline" />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
