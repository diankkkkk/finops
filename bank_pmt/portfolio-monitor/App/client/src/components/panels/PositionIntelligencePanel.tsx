import { useState, useMemo } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip,
  ResponsiveContainer, Cell, PieChart, Pie, Legend
} from 'recharts'
import {
  ShieldCheck, AlertTriangle, CheckCircle2,
  XCircle, Search, Database, Activity
} from 'lucide-react'
import { usePositionIntelligence, usePositionIntelligenceSummary } from '@/hooks/useDataQuery'
import KpiCard from '@/components/shared/KpiCard'
import ChartTooltip from '@/components/shared/ChartTooltip'
import { ResourceRow } from '@/components/shared/ResourceBadge'
import { formatCurrency, cn } from '@/lib/utils'

const QUALITY_COLORS = [
  '#ef4444', '#f97316', '#eab308', '#84cc16', '#22c55e',
]

const ANOMALY_COLORS = {
  'Price Mismatch': '#ef4444',
  'Stale Price': '#f97316',
  'Compliance Failure': '#eab308',
  'No Master Match': '#a78bfa',
}

function qualityColor(score: number) {
  if (score >= 80) return QUALITY_COLORS[4]
  if (score >= 60) return QUALITY_COLORS[3]
  if (score >= 40) return QUALITY_COLORS[2]
  if (score >= 20) return QUALITY_COLORS[1]
  return QUALITY_COLORS[0]
}

function qualityLabel(score: number) {
  if (score >= 80) return 'Excellent'
  if (score >= 60) return 'Good'
  if (score >= 40) return 'Fair'
  if (score >= 20) return 'Poor'
  return 'Critical'
}

type AnomalyType = 'All' | 'Price Mismatch' | 'Stale Price' | 'Compliance Failed' | 'No Master Match'

export default function PositionIntelligencePanel() {
  const { data: positions, isLoading: posLoading } = usePositionIntelligence()
  const { data: summary, isLoading: sumLoading } = usePositionIntelligenceSummary()
  const [filterAssetClass, setFilterAssetClass] = useState<string>('All')
  const [anomalyFilter, setAnomalyFilter] = useState<AnomalyType>('All')
  const [search, setSearch] = useState('')

  const assetClasses = useMemo(() => {
    if (!positions) return ['All']
    const uniq = [...new Set(positions.map((p) => p.ASSET_CLASS))].sort()
    return ['All', ...uniq]
  }, [positions])

  const filtered = useMemo(() => {
    if (!positions) return []
    let out = positions
    if (filterAssetClass !== 'All') out = out.filter((p) => p.ASSET_CLASS === filterAssetClass)

    if (anomalyFilter === 'Price Mismatch') {
      out = out.filter((p) => p.price_variance_pct != null && p.price_variance_pct > 0.05)
    } else if (anomalyFilter === 'Stale Price') {
      out = out.filter((p) => p.bbg_price_quality === 'STALE')
    } else if (anomalyFilter === 'Compliance Failed') {
      out = out.filter((p) => p.compliance_failed > 0)
    } else if (anomalyFilter === 'No Master Match') {
      out = out.filter((p) => !p.GS_SECURITY_ID)
    }

    if (search) {
      const s = search.toLowerCase()
      out = out.filter((p) =>
        p.SECURITY_DESC?.toLowerCase().includes(s) ||
        p.TICKER?.toLowerCase().includes(s) ||
        p.CUSIP?.toLowerCase().includes(s) ||
        p.gs_issuer_name?.toLowerCase().includes(s)
      )
    }
    return out
  }, [positions, filterAssetClass, anomalyFilter, search])

  // -- Derived chart data --
  const anomaliesPie = useMemo(() => {
    if (!summary) return []
    return [
      { name: 'Price Mismatch', value: summary.price_mismatch_count, fill: ANOMALY_COLORS['Price Mismatch'] },
      { name: 'Stale Price', value: summary.stale_price_count, fill: ANOMALY_COLORS['Stale Price'] },
      { name: 'Compliance Failure', value: summary.compliance_failures_count, fill: ANOMALY_COLORS['Compliance Failure'] },
      { name: 'No Master Match', value: summary.no_master_match_count, fill: ANOMALY_COLORS['No Master Match'] },
    ].filter((d) => d.value > 0)
  }, [summary])

  const anomaliesByAssetClass = useMemo(() => {
    if (!positions) return []
    const map = new Map<string, any>()
    for (const p of positions) {
      if (!map.has(p.ASSET_CLASS)) {
        map.set(p.ASSET_CLASS, { name: p.ASSET_CLASS, mismatch: 0, stale: 0, compFailed: 0, noMaster: 0 })
      }
      const entry = map.get(p.ASSET_CLASS)
      if (p.price_variance_pct != null && p.price_variance_pct > 0.05) entry.mismatch++
      if (p.bbg_price_quality === 'STALE') entry.stale++
      if (p.compliance_failed > 0) entry.compFailed++
      if (!p.GS_SECURITY_ID) entry.noMaster++
    }
    return Array.from(map.values())
      .filter(e => e.mismatch > 0 || e.stale > 0 || e.compFailed > 0 || e.noMaster > 0)
      .sort((a, b) => (b.mismatch + b.stale + b.compFailed + b.noMaster) - (a.mismatch + a.stale + a.compFailed + a.noMaster))
      .slice(0, 5) // Top 5
  }, [positions])

  const qualityDistribution = useMemo(() => {
    if (!filtered.length) return []
    const buckets = [
      { range: '0-20', min: 0, max: 20, count: 0 },
      { range: '20-40', min: 20, max: 40, count: 0 },
      { range: '40-60', min: 40, max: 60, count: 0 },
      { range: '60-80', min: 60, max: 80, count: 0 },
      { range: '80-100', min: 80, max: 101, count: 0 },
    ]
    for (const p of filtered) {
      const b = buckets.find((bk) => p.data_quality_score >= bk.min && p.data_quality_score < bk.max)
      if (b) b.count++
    }
    return buckets
  }, [filtered])

  const isLoading = posLoading || sumLoading

  if (isLoading) {
    return (
      <div className="flex h-64 items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-ironshore-500 border-t-transparent" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-white">Pricing Feed — Data Quality & Anomalies</h2>
          <p className="mt-1 text-sm text-slate-400">
            Cross-source pricing reconciliation, data quality scoring, and anomaly detection across Charles River, Bloomberg, GoldenSource & Addepar
          </p>
        </div>
        <ResourceRow types={['pipeline', 'sql']} />
      </div>

      {/* KPI Cards */}
      {summary && (
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <KpiCard
            title="Avg Data Quality Score"
            value={`${summary.avg_data_quality}/100`}
            subtitle={qualityLabel(summary.avg_data_quality)}
            icon={<ShieldCheck className="h-5 w-5" />}
            trend={summary.avg_data_quality >= 60 ? 'up' : 'down'}
          />
          <KpiCard
            title="Price Mismatches"
            value={`${summary.price_mismatch_count}`}
            subtitle=">5% variance CR vs BBG"
            icon={<AlertTriangle className="h-5 w-5 text-red-400" />}
            trend="down"
          />
          <KpiCard
            title="Stale Pricing Feeds"
            value={`${summary.stale_price_count}`}
            subtitle=">3 days stale"
            icon={<Activity className="h-5 w-5 text-amber-400" />}
            trend="down"
          />
          <KpiCard
            title="Data Issues"
            value={`${summary.compliance_failures_count + summary.no_master_match_count}`}
            subtitle={`${summary.compliance_failures_count} compliance, ${summary.no_master_match_count} no master`}
            icon={<Database className="h-5 w-5 text-amber-400" />}
            trend="down"
          />
        </div>
      )}

      {/* Charts row */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Anomalies Pie */}
        <div className="glass-card p-5">
          <h3 className="mb-3 text-sm font-semibold text-white">Anomalies by Type</h3>
          <ResponsiveContainer width="100%" height={220}>
            <PieChart>
              <Pie
                data={anomaliesPie}
                dataKey="value"
                nameKey="name"
                cx="50%" cy="50%"
                outerRadius={80}
                innerRadius={40}
                strokeWidth={0}
              >
                {anomaliesPie.map((entry, i) => (
                  <Cell key={i} fill={entry.fill} />
                ))}
              </Pie>
              <RechartsTooltip content={<ChartTooltip formatter={(v) => `${v} positions`} />} />
            </PieChart>
          </ResponsiveContainer>
          <div className="mt-2 flex flex-wrap justify-center gap-3">
            {anomaliesPie.map((d) => (
              <div key={d.name} className="flex items-center gap-1.5 text-[10px] text-slate-400">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: d.fill }} />
                {d.name}
              </div>
            ))}
          </div>
        </div>

        {/* Anomalies by Asset Class */}
        <div className="glass-card p-5">
          <h3 className="mb-3 text-sm font-semibold text-white">Top Anomaly Drivers</h3>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={anomaliesByAssetClass} layout="vertical" margin={{ left: 80, right: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" />
              <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 11 }} />
              <YAxis type="category" dataKey="name" tick={{ fill: '#94a3b8', fontSize: 11 }} />
              <RechartsTooltip content={<ChartTooltip formatter={(v) => `${v} positions`} />} />
              <Legend wrapperStyle={{ fontSize: 10, paddingTop: 10 }} />
              <Bar dataKey="mismatch" name="Mismatch" stackId="a" fill={ANOMALY_COLORS['Price Mismatch']} />
              <Bar dataKey="stale" name="Stale" stackId="a" fill={ANOMALY_COLORS['Stale Price']} />
              <Bar dataKey="compFailed" name="Comp." stackId="a" fill={ANOMALY_COLORS['Compliance Failure']} />
              <Bar dataKey="noMaster" name="No GS" stackId="a" fill={ANOMALY_COLORS['No Master Match']} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Data quality distribution */}
        <div className="glass-card p-5">
          <h3 className="mb-3 text-sm font-semibold text-white">Data Quality Score Distribution</h3>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={qualityDistribution}>
              <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" />
              <XAxis dataKey="range" tick={{ fill: '#94a3b8', fontSize: 11 }} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
              <RechartsTooltip content={<ChartTooltip formatter={(v) => `${v} positions`} />} />
              <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                {qualityDistribution.map((entry, i) => (
                  <Cell key={i} fill={QUALITY_COLORS[i]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Position table */}
      <div className="glass-card overflow-hidden">
        <div className="flex items-center justify-between border-b border-white/5 px-5 py-4">
          <h3 className="text-sm font-semibold text-white">
            Position Detail — {filtered.length} matching positions
          </h3>
          <div className="flex items-center gap-3">
            <div className="relative">
              <Search className="absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
              <input
                type="text"
                placeholder="Search..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="h-8 w-40 rounded-md border border-white/10 bg-surface-0 pl-8 pr-3 text-xs text-white placeholder:text-slate-500 focus:border-ironshore-500/50 focus:outline-none"
              />
            </div>
            <select
              value={anomalyFilter}
              onChange={(e) => setAnomalyFilter(e.target.value as AnomalyType)}
              className="h-8 rounded-md border border-white/10 bg-surface-0 px-3 text-xs text-white focus:border-ironshore-500/50 focus:outline-none"
            >
              <option value="All">All Issues</option>
              <option value="Price Mismatch">Price Mismatch</option>
              <option value="Stale Price">Stale Price</option>
              <option value="Compliance Failed">Compliance Failed</option>
              <option value="No Master Match">No Master Match</option>
            </select>
            <select
              value={filterAssetClass}
              onChange={(e) => setFilterAssetClass(e.target.value)}
              className="h-8 rounded-md border border-white/10 bg-surface-0 px-3 text-xs text-white focus:border-ironshore-500/50 focus:outline-none"
            >
              {assetClasses.map((ac) => (
                <option key={ac} value={ac}>{ac}</option>
              ))}
            </select>
          </div>
        </div>
        <div className="max-h-[480px] overflow-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 z-10 bg-surface-1">
              <tr className="border-b border-white/5 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="px-4 py-3">Security</th>
                <th className="px-4 py-3">Asset Class</th>
                <th className="px-4 py-3 text-right">Market Value</th>
                <th className="px-4 py-3 text-right">% NAV</th>
                <th className="px-4 py-3 text-center">
                  <span title="GoldenSource">GS</span>
                </th>
                <th className="px-4 py-3 text-center">
                  <span title="Bloomberg">BBG</span>
                </th>
                <th className="px-4 py-3 text-center">
                  <span title="Compliance">Comp</span>
                </th>
                <th className="px-4 py-3 text-center">
                  <span title="Addepar">ADP</span>
                </th>
                <th className="px-4 py-3 text-right">CR Price</th>
                <th className="px-4 py-3 text-right">BBG Price</th>
                <th className="px-4 py-3 text-right">Variance</th>
                <th className="px-4 py-3 text-center">Quality</th>
              </tr>
            </thead>
            <tbody>
              {filtered.slice(0, 200).map((p, i) => {
                const isMismatch = p.price_variance_pct != null && p.price_variance_pct > 0.05;
                const isStale = p.bbg_price_quality === 'STALE';
                const compFailed = p.compliance_failed > 0;

                return (
                  <tr
                    key={`${p.CUSIP}-${p.ACCOUNT_CODE}-${i}`}
                    className={cn(
                      "border-b border-white/[0.03] transition-colors hover:bg-white/[0.02]",
                      (isMismatch || isStale || compFailed || !p.GS_SECURITY_ID) ? "bg-red-500/5" : ""
                    )}
                  >
                    <td className="px-4 py-2.5">
                      <div className="flex flex-col">
                        <span className="font-medium text-white">{p.TICKER || p.SECURITY_ID}</span>
                        <span className="text-[10px] text-slate-500 truncate max-w-[200px]">
                          {p.gs_security_name || p.SECURITY_DESC}
                        </span>
                        {isStale && (
                          <span className="text-[9px] font-semibold text-amber-500 mt-0.5">STALE PRICE</span>
                        )}
                        {!p.GS_SECURITY_ID && (
                          <span className="text-[9px] font-semibold text-amber-500 mt-0.5">NO MASTER DATA</span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-2.5 text-slate-300">{p.ASSET_CLASS}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-slate-200">
                      {formatCurrency(p.market_value, true)}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-slate-300">
                      {p.pct_of_nav != null ? `${(p.pct_of_nav * 100).toFixed(1)}%` : '—'}
                    </td>
                    {/* Source flags */}
                    <SourceDot has={p.has_goldensource} />
                    <SourceDot has={p.has_bloomberg} warning={isStale} />
                    <SourceDot has={p.has_compliance} failed={compFailed} />
                    <SourceDot has={p.has_addepar} />
                    {/* Prices */}
                    <td className="px-4 py-2.5 text-right font-mono text-slate-300">
                      {p.cr_price != null ? `$${Number(p.cr_price).toFixed(2)}` : '—'}
                    </td>
                    <td className={cn(
                      "px-4 py-2.5 text-right font-mono",
                      isStale ? "text-amber-400 font-semibold" : "text-slate-300"
                    )}>
                      {p.bb_last_price != null ? `$${Number(p.bb_last_price).toFixed(2)}` : '—'}
                    </td>
                    <td className={cn(
                      'px-4 py-2.5 text-right font-mono',
                      isMismatch
                        ? 'text-red-400 font-semibold'
                        : p.price_variance_pct != null && p.price_variance_pct > 0.02
                          ? 'text-amber-400'
                          : 'text-slate-400'
                    )}>
                      {p.price_variance_pct != null ? `${(p.price_variance_pct * 100).toFixed(1)}%` : '—'}
                    </td>
                    {/* Quality score */}
                    <td className="px-4 py-2.5 text-center">
                      <span
                        className="inline-flex min-w-[40px] items-center justify-center rounded-full px-2 py-0.5 text-[10px] font-bold"
                        style={{
                          color: qualityColor(p.data_quality_score),
                          backgroundColor: `${qualityColor(p.data_quality_score)}15`,
                          border: `1px solid ${qualityColor(p.data_quality_score)}30`,
                        }}
                      >
                        {p.data_quality_score}
                      </span>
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

function SourceDot({ has, failed, warning }: { has: number; failed?: boolean; warning?: boolean }) {
  if (has) {
    return (
      <td className="px-4 py-2.5 text-center">
        {failed ? (
          <XCircle className="mx-auto h-3.5 w-3.5 text-red-400" />
        ) : warning ? (
          <AlertTriangle className="mx-auto h-3.5 w-3.5 text-amber-400" />
        ) : (
          <CheckCircle2 className="mx-auto h-3.5 w-3.5 text-emerald-400" />
        )}
      </td>
    )
  }
  return (
    <td className="px-4 py-2.5 text-center">
      <span className="mx-auto block h-3.5 w-3.5 rounded-full border border-white/10" />
    </td>
  )
}