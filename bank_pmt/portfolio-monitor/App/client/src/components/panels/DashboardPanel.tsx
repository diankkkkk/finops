import React, { useState, Fragment } from 'react'
import {
  Building2,
  TrendingUp,
  TrendingDown,
  AlertTriangle,
  ShieldCheck,
  DollarSign,
  ChevronRight,
  MessageSquareText,
  ExternalLink,
  Sparkles,
  Layers,
  Activity,
} from 'lucide-react'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  LineChart,
  Line,
  ScatterChart,
  Scatter,
  ZAxis,
  ReferenceLine,
  Treemap,
} from 'recharts'
import { useScorecard, useKpis, useKpiTrends, useFundPerformance, useCommentary } from '@/hooks/useDataQuery'
import QuarterSelector from '@/components/shared/QuarterSelector'
import ChartTooltip from '@/components/shared/ChartTooltip'
import { ResourceRow } from '@/components/shared/ResourceBadge'
import { cn, formatCurrency, formatRatio, statusStyle } from '@/lib/utils'

import { databricksLinks as links } from '@/lib/databricksLinks'
const PIPELINE_URL = links.pipeline
const AI_PIPELINE_URL = links.aiPipeline

const SENTIMENT_STYLE: Record<string, { text: string; bg: string }> = {
  Positive: { text: 'text-emerald-400', bg: 'bg-emerald-400/10' },
  Neutral: { text: 'text-slate-400', bg: 'bg-slate-400/10' },
  Negative: { text: 'text-amber-400', bg: 'bg-amber-400/10' },
  Concerning: { text: 'text-red-400', bg: 'bg-red-400/10' },
}

type ActiveCard = null | 'companies' | 'ebitda' | 'leverage' | 'coverage' | 'breaches' | 'action' | 'ontrack' | 'nav'

// ── Clickable KPI Card ──────────────────────────────────────────────────────

function KpiCard({
  id, title, value, subtitle, icon, trend, active, onClick,
}: {
  id: ActiveCard
  title: string
  value: string
  subtitle?: string
  icon: React.ReactNode
  trend?: 'up' | 'down' | 'neutral'
  active: boolean
  onClick: () => void
}) {
  return (
    <button
      onClick={onClick}
      className={cn(
        'glass-card-hover p-4 text-left transition-all duration-200 w-full',
        active && 'ring-1 ring-accent-400/50 bg-accent-400/5',
      )}
    >
      <div className="flex items-start justify-between">
        <div className="flex-1 min-w-0">
          <p className="text-[10px] font-medium uppercase tracking-wider text-slate-400">{title}</p>
          <p className="mt-1 text-xl font-bold text-white">{value}</p>
          {subtitle && (
            <p className={cn(
              'mt-0.5 text-[10px] font-medium truncate',
              trend === 'up' && 'text-emerald-400',
              trend === 'down' && 'text-red-400',
              (!trend || trend === 'neutral') && 'text-slate-400',
            )}>
              {subtitle}
            </p>
          )}
        </div>
        <div className={cn(
          'flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg transition-colors',
          active ? 'bg-accent-400/20 text-accent-400' : 'bg-accent-400/10 text-accent-400',
        )}>
          {icon}
        </div>
      </div>
    </button>
  )
}

// ── EBITDA Breakdown Panel ──────────────────────────────────────────────────

function EbitdaBreakdown({ kpis, nameMap }: { kpis: any[]; nameMap: Record<string, string> }) {
  const data = kpis
    .filter((k) => k.ebitda != null && Number(k.ebitda) > 0)
    .map((k) => ({
      name: nameMap[k.company_id] ?? k.company_id,
      ebitda: Number(k.ebitda),
      margin: Number(k.ebitda_margin) * 100,
    }))
    .sort((a, b) => b.ebitda - a.ebitda)

  const total = data.reduce((s, d) => s + d.ebitda, 0)

  return (
    <div className="glass-card p-5 animate-in slide-in-from-top-2 duration-200">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h3 className="text-sm font-semibold text-white">Portfolio EBITDA Composition</h3>
          <p className="text-[10px] text-slate-500">LTM EBITDA by company — total {formatCurrency(total, true)}</p>
        </div>
        <a href={links.goldPortfolioKpis} target="_blank" rel="noreferrer"
          className="flex items-center gap-1 text-[10px] text-slate-500 hover:text-accent-400 transition-colors">
          <span className="font-mono">gold.portfolio_kpis_quarterly</span>
          <ExternalLink className="h-2.5 w-2.5" />
        </a>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ResponsiveContainer width="100%" height={Math.max(280, data.length * 24)}>
          <BarChart data={data} layout="vertical" margin={{ left: 130, right: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" horizontal={false} />
            <XAxis type="number" tickFormatter={(v) => formatCurrency(v, true)} tick={{ fontSize: 10, fill: '#94a3b8' }} />
            <YAxis type="category" dataKey="name" width={125} tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
            <Tooltip content={({ active, payload, label }) => (
              <ChartTooltip active={active} payload={payload as any} label={label} formatter={(v) => formatCurrency(v, true)} />
            )} />
            <Bar dataKey="ebitda" name="EBITDA ($M)" fill="#366A91" radius={[0, 4, 4, 0]} />
          </BarChart>
        </ResponsiveContainer>
        <div className="space-y-1.5 overflow-y-auto max-h-[320px]">
          {data.map((d, i) => (
            <div key={i} className="flex items-center gap-3 rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2">
              <div className="flex-1 min-w-0">
                <p className="text-xs font-medium text-white truncate">{d.name}</p>
              </div>
              <div className="text-right flex-shrink-0">
                <p className="text-xs font-mono text-white">{formatCurrency(d.ebitda, true)}</p>
                <p className="text-[10px] text-slate-500">{d.margin.toFixed(1)}% margin</p>
              </div>
              <div className="w-16 flex-shrink-0">
                <div className="h-1.5 rounded-full bg-white/5">
                  <div className="h-1.5 rounded-full bg-accent-400/60" style={{ width: `${(d.ebitda / data[0].ebitda) * 100}%` }} />
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

// ── Leverage Distribution Panel ─────────────────────────────────────────────

function LeverageDistribution({ kpis, nameMap }: { kpis: any[]; nameMap: Record<string, string> }) {
  const buckets = [
    { label: '< 3.0x', min: 0, max: 3, color: '#10b981' },
    { label: '3.0–4.0x', min: 3, max: 4, color: '#10b981' },
    { label: '4.0–4.5x', min: 4, max: 4.5, color: '#f59e0b' },
    { label: '4.5–5.0x', min: 4.5, max: 5, color: '#f59e0b' },
    { label: '5.0–6.0x', min: 5, max: 6, color: '#ef4444' },
    { label: '> 6.0x', min: 6, max: 999, color: '#ef4444' },
  ]

  const companies = kpis.map((k) => ({ name: nameMap[k.company_id] ?? k.company_id, leverage: Number(k.leverage) }))
  const bucketData = buckets.map((b) => ({
    ...b,
    count: companies.filter((c) => c.leverage >= b.min && c.leverage < b.max).length,
    companies: companies.filter((c) => c.leverage >= b.min && c.leverage < b.max).map((c) => c.name),
  }))

  return (
    <div className="glass-card p-5 animate-in slide-in-from-top-2 duration-200">
      <div className="flex items-center justify-between mb-1">
        <h3 className="text-sm font-semibold text-white">Leverage Distribution</h3>
        <a href={links.goldPortfolioKpis} target="_blank" rel="noreferrer"
          className="flex items-center gap-1 text-[10px] text-slate-500 hover:text-accent-400 transition-colors">
          <span className="font-mono">gold.portfolio_kpis_quarterly</span>
          <ExternalLink className="h-2.5 w-2.5" />
        </a>
      </div>
      <p className="text-[10px] text-slate-500 mb-4">Portfolio companies by Debt/EBITDA bucket</p>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={bucketData} margin={{ left: 10, right: 10 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" vertical={false} />
            <XAxis dataKey="label" tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
            <YAxis tick={{ fontSize: 10, fill: '#94a3b8' }} allowDecimals={false} axisLine={false} tickLine={false} />
            <Tooltip contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #334155', borderRadius: '8px', fontSize: '12px' }} />
            <Bar dataKey="count" name="Companies" radius={[4, 4, 0, 0]}>
              {bucketData.map((d, i) => <Cell key={i} fill={d.color} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
        <div className="space-y-2">
          {bucketData.filter((b) => b.count > 0).map((b, i) => (
            <div key={i} className="rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2">
              <div className="flex items-center justify-between mb-1">
                <span className="text-xs font-medium" style={{ color: b.color }}>{b.label}</span>
                <span className="text-xs font-mono text-white">{b.count} {b.count === 1 ? 'company' : 'companies'}</span>
              </div>
              <p className="text-[10px] text-slate-400">{b.companies.join(', ')}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

// ── Coverage Distribution Panel ─────────────────────────────────────────────

function CoverageDistribution({ kpis, nameMap }: { kpis: any[]; nameMap: Record<string, string> }) {
  const companies = kpis
    .map((k) => ({
      name: nameMap[k.company_id] ?? k.company_id,
      coverage: Number(k.interest_coverage),
      fill: Number(k.interest_coverage) < 2.5 ? '#ef4444' : Number(k.interest_coverage) < 3.5 ? '#f59e0b' : '#10b981',
    }))
    .sort((a, b) => a.coverage - b.coverage)

  const dangerCount = companies.filter((c) => c.coverage < 2.5).length
  const cautionCount = companies.filter((c) => c.coverage >= 2.5 && c.coverage < 3.5).length

  return (
    <div className="glass-card p-5 animate-in slide-in-from-top-2 duration-200">
      <div className="flex items-center justify-between mb-1">
        <div className="flex items-center gap-3">
          <h3 className="text-sm font-semibold text-white">Interest Coverage Ranking</h3>
          <div className="flex items-center gap-3 text-[10px]">
            {dangerCount > 0 && <span className="text-red-400">{dangerCount} below 2.5x</span>}
            {cautionCount > 0 && <span className="text-amber-400">{cautionCount} below 3.5x</span>}
          </div>
        </div>
        <a href={links.goldPortfolioKpis} target="_blank" rel="noreferrer"
          className="flex items-center gap-1 text-[10px] text-slate-500 hover:text-accent-400 transition-colors">
          <span className="font-mono">gold.portfolio_kpis_quarterly</span>
          <ExternalLink className="h-2.5 w-2.5" />
        </a>
      </div>
      <p className="text-[10px] text-slate-500 mb-4">EBITDA / Interest Expense — sorted lowest to highest</p>
      <ResponsiveContainer width="100%" height={Math.max(240, companies.length * 24)}>
        <BarChart data={companies} layout="vertical" margin={{ left: 130, right: 20 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" horizontal={false} />
          <XAxis type="number" tickFormatter={(v) => `${v.toFixed(1)}x`} tick={{ fontSize: 10, fill: '#94a3b8' }} />
          <YAxis type="category" dataKey="name" width={125} tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
          <ReferenceLine x={2.5} stroke="#ef4444" strokeDasharray="3 3" strokeOpacity={0.5} label={{ value: '2.5x min', position: 'top', style: { fontSize: 9, fill: '#ef4444' } }} />
          <Tooltip content={({ active, payload, label }) => (
            <ChartTooltip active={active} payload={payload as any} label={label} formatter={(v) => `${Number(v).toFixed(2)}x`} />
          )} />
          <Bar dataKey="coverage" name="Interest Coverage" radius={[0, 4, 4, 0]}>
            {companies.map((d, i) => <Cell key={i} fill={d.fill} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

// ── NAV by Fund Panel ───────────────────────────────────────────────────────

function NavByFund({ funds }: { funds: any[] }) {
  const latestFunds = (() => {
    if (!funds?.length) return []
    const byFund: Record<string, any> = {}
    for (const f of funds) {
      if (!byFund[f.fund_id] || f.quarter > byFund[f.fund_id].quarter) byFund[f.fund_id] = f
    }
    return Object.values(byFund).sort((a, b) => b.nav - a.nav)
  })()

  if (latestFunds.length === 0) return null
  const totalNav = latestFunds.reduce((s, f) => s + (f.nav ?? 0), 0)

  const FUND_COLORS = ['#CE0E2D', '#366A91', '#98BCD6', '#10b981', '#f59e0b']

  return (
    <div className="glass-card p-5 animate-in slide-in-from-top-2 duration-200">
      <div className="flex items-center justify-between mb-1">
        <h3 className="text-sm font-semibold text-white">Fund NAV Composition</h3>
        <a href={links.goldFundPerformance} target="_blank" rel="noreferrer"
          className="flex items-center gap-1 text-[10px] text-slate-500 hover:text-accent-400 transition-colors">
          <span className="font-mono">gold.fund_performance</span>
          <ExternalLink className="h-2.5 w-2.5" />
        </a>
      </div>
      <p className="text-[10px] text-slate-500 mb-4">Total NAV: {formatCurrency(totalNav, true)}</p>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Stacked bar showing fund proportions */}
        <div className="space-y-3">
          {latestFunds.map((f, i) => {
            const pct = totalNav > 0 ? (f.nav / totalNav) * 100 : 0
            return (
              <div key={f.fund_id} className="rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2.5">
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center gap-2">
                    <div className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: FUND_COLORS[i % FUND_COLORS.length] }} />
                    <span className="text-xs font-medium text-white">{f.fund_name ?? f.fund_id}</span>
                  </div>
                  <span className="text-xs font-mono text-white">{formatCurrency(f.nav, true)}</span>
                </div>
                <div className="flex items-center gap-2">
                  <div className="flex-1 h-1.5 rounded-full bg-white/5">
                    <div className="h-1.5 rounded-full transition-all duration-500" style={{ width: `${pct}%`, backgroundColor: FUND_COLORS[i % FUND_COLORS.length] }} />
                  </div>
                  <span className="text-[10px] text-slate-400 w-10 text-right">{pct.toFixed(0)}%</span>
                </div>
                <div className="mt-1.5 flex gap-4 text-[10px] text-slate-500">
                  {f.moic != null && <span>MOIC: {Number(f.moic).toFixed(2)}x</span>}
                  {f.num_positions != null && <span>{f.num_positions} positions</span>}
                </div>
              </div>
            )
          })}
        </div>
        <ResponsiveContainer width="100%" height={240}>
          <BarChart data={latestFunds} margin={{ left: 10, right: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" vertical={false} />
            <XAxis dataKey="fund_name" tick={{ fontSize: 9, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
            <YAxis tickFormatter={(v) => formatCurrency(v, true)} tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
            <Tooltip content={({ active, payload, label }) => (
              <ChartTooltip active={active} payload={payload as any} label={label} formatter={(v) => formatCurrency(v, true)} />
            )} />
            <Bar dataKey="nav" name="NAV" radius={[4, 4, 0, 0]}>
              {latestFunds.map((_, i) => <Cell key={i} fill={FUND_COLORS[i % FUND_COLORS.length]} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}


// ══════════════════════════════════════════════════════════════════════════════
// Main Dashboard Panel
// ══════════════════════════════════════════════════════════════════════════════

export default function DashboardPanel() {
  const [selectedQuarter, setSelectedQuarter] = useState('Q1 2026')
  const { data: scorecard, isLoading: loadingScore, error: scoreError } = useScorecard(selectedQuarter)
  const { data: kpis, isLoading: loadingKpis } = useKpis(selectedQuarter)
  const { data: funds } = useFundPerformance()
  const { data: commentary } = useCommentary(selectedQuarter)

  const [selectedCompany, setSelectedCompany] = useState<string | null>(null)
  const { data: kpiTrends } = useKpiTrends(selectedCompany ?? undefined)

  const [activeCard, setActiveCard] = useState<ActiveCard>(null)

  const toggleCard = (card: ActiveCard) => setActiveCard((prev) => (prev === card ? null : card))

  const isLoading = loadingScore || loadingKpis

  if (scoreError instanceof Error) {
    return (
      <div className="glass-card border border-red-500/20 bg-red-500/5 p-4">
        <p className="text-sm text-red-300">{scoreError.message}</p>
      </div>
    )
  }

  if (isLoading) {
    return (
      <div className="space-y-5 animate-fade-in">
        {/* Resource row skeleton */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="h-5 w-24 animate-pulse rounded-full bg-white/5" />
            ))}
          </div>
          <div className="h-8 w-28 animate-pulse rounded-lg bg-white/5" />
        </div>

        {/* KPI cards skeleton */}
        <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4 xl:grid-cols-8">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="glass-card p-4">
              <div className="h-3 w-16 animate-pulse rounded bg-white/5 mb-2" />
              <div className="h-6 w-12 animate-pulse rounded bg-white/[0.08] mb-1.5" />
              <div className="h-2.5 w-20 animate-pulse rounded bg-white/5" />
            </div>
          ))}
        </div>

        {/* Table skeleton */}
        <div className="glass-card overflow-hidden">
          <div className="border-b border-white/5 px-5 py-3 flex items-center gap-3">
            <div className="h-4 w-40 animate-pulse rounded bg-white/[0.08]" />
            <div className="h-3 w-28 animate-pulse rounded bg-white/5" />
          </div>
          <div className="px-3 py-2">
            {/* Header row */}
            <div className="flex gap-3 py-2.5 border-b border-white/5">
              {[24, 120, 60, 50, 50, 40, 50, 50, 40, 50, 35, 55].map((w, i) => (
                <div key={i} className="h-3 animate-pulse rounded bg-white/5" style={{ width: w }} />
              ))}
            </div>
            {/* Data rows */}
            {Array.from({ length: 8 }).map((_, row) => (
              <div key={row} className="flex items-center gap-3 py-3 border-b border-white/[0.03]">
                <div className="h-3.5 w-3.5 animate-pulse rounded bg-white/5" />
                <div className="flex-1">
                  <div className="h-3 w-32 animate-pulse rounded bg-white/[0.08] mb-1" />
                  <div className="h-2 w-20 animate-pulse rounded bg-white/5" />
                </div>
                <div className="h-3 w-14 animate-pulse rounded bg-white/5" />
                <div className="h-3 w-12 animate-pulse rounded bg-white/5" />
                <div className="h-3 w-12 animate-pulse rounded bg-white/5" />
                <div className="h-3 w-10 animate-pulse rounded bg-white/5" />
                <div className="h-3 w-10 animate-pulse rounded bg-white/5" />
                <div className="h-3 w-10 animate-pulse rounded bg-white/5" />
                <div className="h-3 w-10 animate-pulse rounded bg-white/5" />
                <div className="h-5 w-14 animate-pulse rounded-full bg-white/5" />
                <div className="h-3 w-8 animate-pulse rounded bg-white/5" />
                <div className="h-5 w-16 animate-pulse rounded-full bg-white/5" />
              </div>
            ))}
          </div>
        </div>

        {/* Charts skeleton */}
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {[1, 2].map((i) => (
            <div key={i} className="glass-card p-5">
              <div className="h-4 w-36 animate-pulse rounded bg-white/[0.08] mb-2" />
              <div className="h-2.5 w-52 animate-pulse rounded bg-white/5 mb-4" />
              <div className="h-[320px] animate-pulse rounded-lg bg-white/[0.02] flex items-center justify-center">
                <div className="h-8 w-8 animate-spin rounded-full border-2 border-accent-400/20 border-t-accent-400/60" />
              </div>
            </div>
          ))}
        </div>

        {/* Commentary skeleton */}
        <div className="glass-card overflow-hidden">
          <div className="border-b border-white/5 px-5 py-3 flex items-center gap-2">
            <div className="h-4 w-4 animate-pulse rounded bg-white/5" />
            <div className="h-4 w-64 animate-pulse rounded bg-white/[0.08]" />
          </div>
          <div className="px-5 py-2">
            {Array.from({ length: 5 }).map((_, row) => (
              <div key={row} className="flex items-center gap-4 py-2.5 border-b border-white/[0.03]">
                <div className="h-3 w-32 animate-pulse rounded bg-white/[0.08]" />
                <div className="h-3 w-28 animate-pulse rounded bg-white/5" />
                <div className="h-5 w-16 animate-pulse rounded-full bg-white/5" />
                <div className="h-3 flex-1 animate-pulse rounded bg-white/5" />
              </div>
            ))}
          </div>
        </div>
      </div>
    )
  }

  const rows = scorecard ?? []
  const kpiRows = kpis ?? []
  const watchCount = rows.filter((r) => r.overall_status === 'Watch').length
  const actionCount = rows.filter((r) => r.overall_status === 'Action Required').length
  const onTrackCount = rows.filter((r) => r.overall_status === 'On Track').length
  const breachCount = rows.filter((r) => r.covenant_status === 'Breach').length

  const totalEbitda = kpiRows.reduce((s, k) => s + Number(k.ebitda ?? 0), 0)
  const avgLeverage = kpiRows.length > 0
    ? kpiRows.reduce((s, k) => s + Number(k.leverage ?? 0), 0) / kpiRows.length : 0
  const avgCoverage = kpiRows.length > 0
    ? kpiRows.reduce((s, k) => s + Number(k.interest_coverage ?? 0), 0) / kpiRows.length : 0

  const latestFunds = (() => {
    if (!funds?.length) return []
    const byFund: Record<string, typeof funds[0]> = {}
    for (const f of funds) {
      if (!byFund[f.fund_id] || f.quarter > byFund[f.fund_id].quarter) byFund[f.fund_id] = f
    }
    return Object.values(byFund)
  })()
  const totalNav = latestFunds.reduce((s, f) => s + (f.nav ?? 0), 0)

  // Name map
  const nameMap: Record<string, string> = {}
  for (const r of rows) nameMap[r.company_id] = r.company_name

  // Filter table rows based on active card
  const filteredRows = (() => {
    switch (activeCard) {
      case 'breaches': return rows.filter((r) => r.covenant_status === 'Breach')
      case 'action': return rows.filter((r) => r.overall_status === 'Action Required')
      case 'ontrack': return rows.filter((r) => r.overall_status === 'On Track')
      default: return rows
    }
  })()

  // Leverage chart data
  const leverageData = kpiRows
    .filter((k) => k.leverage != null)
    .map((k) => ({
      name: nameMap[k.company_id] ?? k.company_id,
      leverage: Number(k.leverage),
      fill: Number(k.leverage) > 5 ? '#ef4444' : Number(k.leverage) > 4 ? '#f59e0b' : '#10b981',
    }))
    .sort((a, b) => b.leverage - a.leverage)

  // Risk quadrant scatter
  const quadrantData = kpiRows.map((k) => {
    const sc = rows.find((r) => r.company_id === k.company_id)
    return {
      name: nameMap[k.company_id] ?? k.company_id,
      x: Number(k.leverage),
      y: Number(k.interest_coverage),
      z: Number(k.ebitda),
      status: sc?.overall_status ?? 'On Track',
      fill: sc?.overall_status === 'Action Required' ? '#ef4444'
        : sc?.overall_status === 'Watch' ? '#f59e0b' : '#10b981',
    }
  })

  // Company detail trend
  const ebitdaTrendData = (() => {
    if (selectedCompany && kpiTrends?.length) {
      return kpiTrends.map((k) => ({
        quarter: k.quarter,
        ebitda: Number(k.ebitda) / 1e6,
        leverage: Number(k.leverage),
        ebitda_margin: Number(k.ebitda_margin) * 100,
        interest_coverage: Number(k.interest_coverage),
        dscr: Number(k.dscr),
      }))
    }
    return null
  })()

  const commentaryRows = commentary ?? []

  // Is an inline detail panel showing?
  const showDetailPanel = activeCard === 'ebitda' || activeCard === 'leverage' || activeCard === 'coverage' || activeCard === 'nav'
  // Is a filter active on the table?
  const isFiltering = activeCard === 'breaches' || activeCard === 'action' || activeCard === 'ontrack'

  return (
    <div className="space-y-5 animate-fade-in">
      {/* Header row */}
      <div className="flex items-center justify-between">
        <ResourceRow types={['sql', 'pipeline', 'ai-pipeline', 'dashboard']} />
        <QuarterSelector value={selectedQuarter} onChange={setSelectedQuarter} />
      </div>

      {/* KPI Summary Strip — clickable cards */}
      <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4 xl:grid-cols-8">
        <KpiCard id="companies" title="Companies" value={String(rows.length)} subtitle={selectedQuarter}
          icon={<Building2 className="h-4 w-4" />} active={activeCard === 'companies'} onClick={() => toggleCard('companies')} />
        <KpiCard id="ebitda" title="Portfolio EBITDA" value={formatCurrency(totalEbitda, true)} subtitle="Click for breakdown"
          icon={<DollarSign className="h-4 w-4" />} active={activeCard === 'ebitda'} onClick={() => toggleCard('ebitda')} />
        <KpiCard id="leverage" title="Avg Leverage" value={formatRatio(avgLeverage)} subtitle="Click for distribution"
          trend={avgLeverage > 4 ? 'down' : 'up'} icon={<Layers className="h-4 w-4" />} active={activeCard === 'leverage'} onClick={() => toggleCard('leverage')} />
        <KpiCard id="coverage" title="Avg Coverage" value={formatRatio(avgCoverage)} subtitle="Click for ranking"
          trend={avgCoverage < 3 ? 'down' : 'up'} icon={<ShieldCheck className="h-4 w-4" />} active={activeCard === 'coverage'} onClick={() => toggleCard('coverage')} />
        <KpiCard id="breaches" title="Cov. Breaches" value={String(breachCount)} subtitle={breachCount > 0 ? 'Click to filter' : 'None'}
          trend={breachCount > 0 ? 'down' : 'up'} icon={<AlertTriangle className="h-4 w-4" />} active={activeCard === 'breaches'} onClick={() => toggleCard('breaches')} />
        <KpiCard id="action" title="Action Req'd" value={String(actionCount)} subtitle={actionCount > 0 ? 'Click to filter' : 'None'}
          trend={actionCount > 0 ? 'down' : 'up'} icon={<TrendingDown className="h-4 w-4" />} active={activeCard === 'action'} onClick={() => toggleCard('action')} />
        <KpiCard id="ontrack" title="On Track" value={String(onTrackCount)} subtitle="Click to filter"
          icon={<TrendingUp className="h-4 w-4" />} active={activeCard === 'ontrack'} onClick={() => toggleCard('ontrack')} />
        <KpiCard id="nav" title="Total NAV" value={formatCurrency(totalNav, true)} subtitle="Click for fund detail"
          icon={<Activity className="h-4 w-4" />} active={activeCard === 'nav'} onClick={() => toggleCard('nav')} />
      </div>

      {/* Expandable detail panels */}
      {activeCard === 'ebitda' && <EbitdaBreakdown kpis={kpiRows} nameMap={nameMap} />}
      {activeCard === 'leverage' && <LeverageDistribution kpis={kpiRows} nameMap={nameMap} />}
      {activeCard === 'coverage' && <CoverageDistribution kpis={kpiRows} nameMap={nameMap} />}
      {activeCard === 'nav' && <NavByFund funds={funds ?? []} />}

      {/* Full-width Portfolio Scorecard Table */}
      <div className="glass-card overflow-hidden">
        <div className="border-b border-white/5 px-5 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <h3 className="text-sm font-semibold text-white">Portfolio Credit Monitor</h3>
            <span className="text-[10px] text-slate-500">
              {filteredRows.length}{isFiltering ? ` of ${rows.length}` : ''} companies · {selectedQuarter}
            </span>
            {isFiltering && (
              <button onClick={() => setActiveCard(null)}
                className="flex items-center gap-1 rounded-full bg-accent-400/10 px-2 py-0.5 text-[10px] text-accent-400 hover:bg-accent-400/20 transition-colors">
                Clear filter ×
              </button>
            )}
          </div>
          <a href={links.goldScorecard} target="_blank" rel="noreferrer"
            className="flex items-center gap-1 text-[10px] text-slate-500 hover:text-accent-400 transition-colors">
            <span className="font-mono">gold.portfolio_health_scorecard</span>
            <ExternalLink className="h-2.5 w-2.5" />
          </a>
        </div>
        <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 bg-surface-1 z-10">
              <tr className="border-b border-white/5 text-[10px] uppercase tracking-wider text-slate-400">
                <th className="w-6 px-3 py-2.5" />
                <th className="px-3 py-2.5 font-medium">Company</th>
                <th className="px-3 py-2.5 font-medium">Fund</th>
                <th className="px-3 py-2.5 font-medium text-right">Revenue</th>
                <th className="px-3 py-2.5 font-medium text-right">EBITDA</th>
                <th className="px-3 py-2.5 font-medium text-right">Margin</th>
                <th className="px-3 py-2.5 font-medium text-right">Leverage</th>
                <th className="px-3 py-2.5 font-medium text-right">Int. Cov.</th>
                <th className="px-3 py-2.5 font-medium text-right">DSCR</th>
                <th className="px-3 py-2.5 font-medium text-center">Covenants</th>
                <th className="px-3 py-2.5 font-medium text-right">Risk</th>
                <th className="px-3 py-2.5 font-medium text-center">Status</th>
              </tr>
            </thead>
            <tbody>
              {filteredRows.map((r) => {
                const s = statusStyle(r.overall_status)
                const cs = statusStyle(r.covenant_status)
                const isSelected = selectedCompany === r.company_id
                return (
                  <Fragment key={r.company_id}>
                    <tr
                      onClick={() => setSelectedCompany(isSelected ? null : r.company_id)}
                      className={`border-b border-white/[0.03] cursor-pointer transition-colors ${isSelected ? 'bg-accent-400/5' : 'hover:bg-white/[0.02]'}`}
                    >
                      <td className="pl-3 pr-1">
                        <ChevronRight className={`h-3.5 w-3.5 text-slate-500 transition-transform duration-200 ${isSelected ? 'rotate-90 text-accent-400' : ''}`} />
                      </td>
                      <td className="px-3 py-2">
                        <div className="font-medium text-white text-xs">{r.company_name}</div>
                        <div className="text-[10px] text-slate-500">{r.sector}</div>
                      </td>
                      <td className="px-3 py-2 text-[10px] text-slate-400">{r.fund_name?.replace('Ironshore Capital Partners ', '')}</td>
                      <td className="px-3 py-2 text-right font-mono text-xs text-slate-300">{formatCurrency(r.revenue_ltm, true)}</td>
                      <td className="px-3 py-2 text-right font-mono text-xs text-slate-300">{formatCurrency(r.ebitda_ltm, true)}</td>
                      <td className="px-3 py-2 text-right font-mono text-xs text-slate-300">{((r.ebitda_margin ?? 0) * 100).toFixed(1)}%</td>
                      <td className={`px-3 py-2 text-right font-mono text-xs ${Number(r.leverage ?? 0) > 5 ? 'text-red-400' : Number(r.leverage ?? 0) > 4 ? 'text-amber-400' : 'text-slate-300'}`}>
                        {formatRatio(r.leverage ?? 0)}
                      </td>
                      <td className={`px-3 py-2 text-right font-mono text-xs ${Number(r.interest_coverage ?? 0) < 2.5 ? 'text-red-400' : Number(r.interest_coverage ?? 0) < 3.5 ? 'text-amber-400' : 'text-slate-300'}`}>
                        {formatRatio(r.interest_coverage ?? 0)}
                      </td>
                      <td className={`px-3 py-2 text-right font-mono text-xs ${Number(r.dscr ?? 0) < 1.0 ? 'text-red-400' : Number(r.dscr ?? 0) < 1.2 ? 'text-amber-400' : 'text-slate-300'}`}>
                        {formatRatio(r.dscr ?? 0)}
                      </td>
                      <td className="px-3 py-2 text-center">
                        <span className={`status-pill text-[9px] ${cs.text} ${cs.bg} ${cs.border}`}>{r.covenant_status}</span>
                      </td>
                      <td className="px-3 py-2 text-right font-mono text-xs text-slate-300">{r.risk_score?.toFixed(0) ?? '-'}</td>
                      <td className="px-3 py-2 text-center">
                        <span className={`status-pill text-[9px] ${s.text} ${s.bg} ${s.border}`}>{r.overall_status}</span>
                      </td>
                    </tr>

                    {isSelected && ebitdaTrendData && ebitdaTrendData.length > 0 && (
                      <tr className="bg-surface-1/50 border-b border-white/[0.03]">
                        <td colSpan={12} className="p-0">
                          <div className="overflow-hidden animate-in slide-in-from-top-2 duration-200">
                            <div className="p-5 grid grid-cols-1 gap-6 lg:grid-cols-5 border-l-2 border-accent-400/50 ml-3 my-3 bg-surface-2/30 rounded-r-xl">
                              {[
                                { key: 'ebitda', label: 'EBITDA ($M)', color: '#366A91', fmt: (v: number) => `$${v.toFixed(0)}M` },
                                { key: 'leverage', label: 'Leverage', color: '#CE0E2D', fmt: (v: number) => `${v.toFixed(1)}x` },
                                { key: 'interest_coverage', label: 'Int. Coverage', color: '#98BCD6', fmt: (v: number) => `${v.toFixed(1)}x` },
                                { key: 'dscr', label: 'DSCR', color: '#f59e0b', fmt: (v: number) => `${v.toFixed(2)}x` },
                                { key: 'ebitda_margin', label: 'EBITDA Margin', color: '#10b981', fmt: (v: number) => `${v.toFixed(0)}%` },
                              ].map(({ key, label, color, fmt }) => (
                                <div key={key}>
                                  <p className="mb-3 text-[10px] font-medium text-slate-400 tracking-wider uppercase">{label}</p>
                                  <ResponsiveContainer width="100%" height={140}>
                                    <LineChart data={ebitdaTrendData} margin={{ left: -20, right: 5, top: 5 }}>
                                      <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" vertical={false} />
                                      <XAxis dataKey="quarter" tick={{ fontSize: 8, fill: '#64748b' }} axisLine={false} tickLine={false} dy={8} interval={3} />
                                      <YAxis tick={{ fontSize: 8, fill: '#64748b' }} tickFormatter={fmt} axisLine={false} tickLine={false} />
                                      <Tooltip
                                        formatter={(v) => [fmt(Number(v)), label]}
                                        contentStyle={{ backgroundColor: '#1e293b', border: '1px solid #334155', borderRadius: '8px', fontSize: '11px' }}
                                      />
                                      <Line type="monotone" dataKey={key} stroke={color} strokeWidth={2} dot={{ r: 2.5, fill: '#0f172a', strokeWidth: 1.5 }} activeDot={{ r: 4, fill: color }} />
                                    </LineChart>
                                  </ResponsiveContainer>
                                </div>
                              ))}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* Risk Quadrant + Leverage Chart */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div className="glass-card p-5">
          <div className="flex items-center justify-between mb-1">
            <h3 className="text-sm font-semibold text-white">Credit Risk Quadrant</h3>
            <a href={links.goldPortfolioKpis} target="_blank" rel="noreferrer"
              className="flex items-center gap-1 text-[10px] text-slate-500 hover:text-accent-400 transition-colors">
              <span className="font-mono">gold.portfolio_kpis_quarterly</span>
              <ExternalLink className="h-2.5 w-2.5" />
            </a>
          </div>
          <p className="mb-4 text-[10px] text-slate-500">Leverage vs Interest Coverage — bubble = EBITDA ($M)</p>
          <ResponsiveContainer width="100%" height={320}>
            <ScatterChart margin={{ left: 10, right: 20, bottom: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" />
              <XAxis type="number" dataKey="x" name="Leverage" tick={{ fontSize: 10, fill: '#94a3b8' }}
                tickFormatter={(v) => `${v.toFixed(1)}x`} label={{ value: 'Leverage (Debt/EBITDA)', position: 'insideBottom', offset: -5, style: { fontSize: 10, fill: '#64748b' } }} />
              <YAxis type="number" dataKey="y" name="Interest Coverage" tick={{ fontSize: 10, fill: '#94a3b8' }}
                tickFormatter={(v) => `${v.toFixed(1)}x`} label={{ value: 'Interest Coverage', angle: -90, position: 'insideLeft', offset: 5, style: { fontSize: 10, fill: '#64748b' } }} />
              <ZAxis type="number" dataKey="z" range={[60, 500]} />
              <ReferenceLine x={4.5} stroke="#f59e0b" strokeDasharray="3 3" strokeOpacity={0.4} />
              <ReferenceLine y={2.5} stroke="#f59e0b" strokeDasharray="3 3" strokeOpacity={0.4} />
              <Tooltip content={({ active, payload }) => {
                if (!active || !payload?.length) return null
                const d = payload[0].payload
                return (
                  <div className="rounded-lg border border-white/10 bg-surface-1 px-3 py-2 text-xs shadow-lg">
                    <p className="font-semibold text-white">{d.name}</p>
                    <p className="text-slate-400">Leverage: {d.x.toFixed(2)}x</p>
                    <p className="text-slate-400">Int. Coverage: {d.y.toFixed(2)}x</p>
                    <p className="text-slate-400">EBITDA: {formatCurrency(d.z, true)}</p>
                    <p className={`font-medium ${d.status === 'Action Required' ? 'text-red-400' : d.status === 'Watch' ? 'text-amber-400' : 'text-emerald-400'}`}>{d.status}</p>
                  </div>
                )
              }} />
              <Scatter data={quadrantData}>
                {quadrantData.map((d, i) => <Cell key={i} fill={d.fill} fillOpacity={0.8} />)}
              </Scatter>
            </ScatterChart>
          </ResponsiveContainer>
          <div className="mt-2 flex items-center justify-center gap-6 text-[9px] text-slate-500">
            <span>Dashed lines: Leverage 4.5x / Coverage 2.5x thresholds</span>
          </div>
        </div>

        {leverageData.length > 0 && (
          <div className="glass-card p-5">
            <div className="flex items-center justify-between mb-1">
              <h3 className="text-sm font-semibold text-white">Portfolio Leverage Stack</h3>
              <a href={PIPELINE_URL} target="_blank" rel="noreferrer"
                className="flex items-center gap-1 text-[10px] text-slate-500 hover:text-accent-400 transition-colors">
                <span className="font-mono">Lakehouse Pipeline</span>
                <ExternalLink className="h-2.5 w-2.5" />
              </a>
            </div>
            <p className="mb-4 text-[10px] text-slate-500">Total Debt / EBITDA by company — sorted by risk</p>
            <ResponsiveContainer width="100%" height={Math.max(320, leverageData.length * 28)}>
              <BarChart data={leverageData} layout="vertical" margin={{ left: 130, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#ffffff08" horizontal={false} />
                <XAxis type="number" tickFormatter={(v) => formatRatio(v)} tick={{ fontSize: 10, fill: '#94a3b8' }} />
                <YAxis type="category" dataKey="name" width={125} tick={{ fontSize: 10, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                <ReferenceLine x={4.5} stroke="#f59e0b" strokeDasharray="3 3" strokeOpacity={0.5} label={{ value: '4.5x', position: 'top', style: { fontSize: 9, fill: '#f59e0b' } }} />
                <Tooltip content={({ active, payload, label }) => (
                  <ChartTooltip active={active} payload={payload as any} label={label} formatter={(v) => formatRatio(v)} />
                )} />
                <Bar dataKey="leverage" name="Leverage" radius={[0, 4, 4, 0]}>
                  {leverageData.map((d, i) => <Cell key={i} fill={d.fill} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* AI Commentary */}
      {commentaryRows.length > 0 && (
        <div className="glass-card overflow-hidden">
          <div className="border-b border-white/5 px-5 py-3 flex items-center gap-2">
            <MessageSquareText className="h-4 w-4 text-accent-400" />
            <h3 className="text-sm font-semibold text-white">AI-Generated Management Commentary — {selectedQuarter}</h3>
            <a href={AI_PIPELINE_URL} target="_blank" rel="noreferrer"
              className="ml-auto flex items-center gap-1.5 rounded-full border border-purple-500/20 bg-purple-500/10 px-2.5 py-0.5 text-[10px] font-medium text-purple-400 hover:bg-purple-500/20 transition-colors">
              <Sparkles className="h-3 w-3" />
              ai_gen() via SDP
              <ExternalLink className="h-2.5 w-2.5" />
            </a>
          </div>
          <div className="overflow-x-auto max-h-[360px] overflow-y-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-surface-1 z-10">
                <tr className="border-b border-white/5 text-[10px] uppercase tracking-wider text-slate-400">
                  <th className="px-5 py-2.5 font-medium">Company</th>
                  <th className="px-5 py-2.5 font-medium">Theme</th>
                  <th className="px-5 py-2.5 font-medium text-center">Sentiment</th>
                  <th className="px-5 py-2.5 font-medium">AI Summary</th>
                </tr>
              </thead>
              <tbody>
                {commentaryRows.map((c, i) => {
                  const ss = SENTIMENT_STYLE[c.sentiment] ?? SENTIMENT_STYLE['Neutral']
                  return (
                    <tr key={i} className="border-b border-white/[0.03] hover:bg-white/[0.02]">
                      <td className="px-5 py-2">
                        <div className="font-medium text-white text-xs">{c.company_name ?? c.company_id}</div>
                      </td>
                      <td className="px-5 py-2 text-xs text-slate-300">{c.theme}</td>
                      <td className="px-5 py-2 text-center">
                        <span className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-medium ${ss.text} ${ss.bg}`}>
                          {c.sentiment}
                        </span>
                      </td>
                      <td className="px-5 py-2 text-xs text-slate-400 max-w-md">{c.summary}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
