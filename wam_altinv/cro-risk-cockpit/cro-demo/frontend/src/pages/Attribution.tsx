import { useState, useEffect } from 'react'
import { darkTooltipProps } from '@/lib/chartTheme'
import { useFund, isScotiaFund } from '@/context/FundContext'
import { useAttribution, useBenchmarks } from '@/hooks/useAnalytics'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell, ReferenceLine,
} from 'recharts'

const PERIODS = ['MTD', 'QTD', 'YTD']

function fmt(v: number) { return `${v >= 0 ? '+' : ''}${v.toFixed(2)}%` }
function color(v: number) { return v >= 0 ? 'text-emerald-400' : 'text-red-400' }
function bg(v: number) { return v >= 0 ? 'bg-emerald-500/10 text-emerald-400' : 'bg-red-500/10 text-red-400' }

export default function Attribution() {
  const { selectedFund } = useFund()
  const isFI = isScotiaFund(selectedFund)
  // Fixed-income (Campisi) labels swap in for Scotia rates/credit books
  const ATTR_MODEL = isFI ? 'Campisi Fixed-Income Attribution' : 'Brinson–Hood–Beebower Model'
  const ALLOC_LBL  = isFI ? 'Curve / Country'  : 'Allocation'
  const SEL_LBL    = isFI ? 'Issue Selection'  : 'Selection'
  const INT_LBL    = isFI ? 'Cross Effect'     : 'Interaction'
  const ALLOC_DESC = isFI ? 'Curve / country positioning' : 'Sector over/underweight'
  const SEL_DESC   = isFI ? 'Issue selection within bucket' : 'Stock picking within sector'
  const [period, setPeriod] = useState('MTD')
  const { benchmarks, default_id: defaultBenchmark } = useBenchmarks(selectedFund)
  const [selectedBenchmark, setSelectedBenchmark] = useState<string>('')
  useEffect(() => {
    if (defaultBenchmark) setSelectedBenchmark(defaultBenchmark)
  }, [selectedFund, defaultBenchmark])
  const { data: attr, loading } = useAttribution(selectedFund, period, selectedBenchmark)

  if (loading || !attr) {
    return <div className="flex items-center justify-center h-64 text-[12px] text-slate-400">Loading attribution data…</div>
  }

  const effectData = [
    { name: ALLOC_LBL, value: attr.allocation_effect, fill: '#0066B3' },
    { name: SEL_LBL,   value: attr.selection_effect,  fill: '#15803D' },
    { name: INT_LBL,   value: attr.interaction_effect,fill: '#B45309' },
    { name: 'Active Return', value: attr.active_return, fill: '#0B2545' },
  ]

  const sectorData = (attr.by_sector ?? []).map((s: any) => ({
    name: s.sector,
    allocation: s.allocation,
    selection: s.selection,
    interaction: s.interaction,
    total: s.total_effect,
  }))

  return (
    <div className="space-y-4">
      {/* Period tabs + benchmark selector row */}
      <div className="flex items-center justify-between">
        <div className="flex gap-1 bg-[#0B1220] border border-[#1E3A5F] rounded p-0.5">
          {PERIODS.map((p) => (
            <button
              key={p}
              onClick={() => setPeriod(p)}
              className={`px-4 py-1.5 text-[11px] font-semibold rounded transition-colors ${
                period === p ? 'bg-barra-navy text-white' : 'text-slate-500 hover:text-white'
              }`}
            >
              {p}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2 text-[11px] text-slate-400">
          <span>Benchmark:</span>
          <select
            value={selectedBenchmark}
            onChange={(e) => setSelectedBenchmark(e.target.value)}
            className="text-[11px] font-semibold text-slate-200 border border-[#1E3A5F] rounded px-2 py-1 bg-[#0B1220] focus:outline-none focus:ring-1 focus:ring-databricks-red cursor-pointer"
          >
            {benchmarks.length > 0
              ? benchmarks.map((b) => (
                  <option key={b.id} value={b.id} className="bg-[#0B1220] text-slate-200">{b.label}</option>
                ))
              : <option value="MSCI_WORLD" className="bg-[#0B1220] text-slate-200">MSCI World</option>
            }
          </select>
          <span className="text-slate-300">·</span>
          <span>{ATTR_MODEL}</span>
        </div>
      </div>

      {/* ── Return summary strip ── */}
      <div className="grid grid-cols-6 gap-3">
        {/* Portfolio Return */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-3">
          <p className="text-[9px] font-bold uppercase tracking-widest text-slate-400">Portfolio Return</p>
          <p className={`text-xl font-bold tabular-nums mt-1 ${color(attr.portfolio_return)}`}>
            {fmt(attr.portfolio_return)}
          </p>
        </div>

        {/* Benchmark Return — with embedded dropdown */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-3">
          <div className="flex items-center justify-between gap-1 mb-0.5">
            <p className="text-[9px] font-bold uppercase tracking-widest text-slate-400 leading-tight">Benchmark Return</p>
            <select
              value={selectedBenchmark}
              onChange={(e) => setSelectedBenchmark(e.target.value)}
              className="text-[9px] font-semibold text-slate-300 border border-[#1E3A5F] rounded px-1 py-0.5 bg-white/[0.03] focus:outline-none focus:ring-1 focus:ring-databricks-red cursor-pointer max-w-[90px] truncate"
            >
              {benchmarks.length > 0
                ? benchmarks.map((b) => (
                    <option key={b.id} value={b.id} className="bg-[#0B1220] text-slate-200">{b.label}</option>
                  ))
                : <option value="MSCI_WORLD" className="bg-[#0B1220] text-slate-200">MSCI World</option>
              }
            </select>
          </div>
          <p className="text-xl font-bold tabular-nums text-slate-200">{fmt(attr.benchmark_return)}</p>
          <p className="text-[9px] text-slate-400 mt-0.5">{attr.benchmark}</p>
        </div>

        {/* Active Return */}
        <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-3 border-l-4 border-l-barra-navy">
          <p className="text-[9px] font-bold uppercase tracking-widest text-slate-400">Active Return</p>
          <p className={`text-xl font-bold tabular-nums mt-1 ${color(attr.active_return)}`}>
            {fmt(attr.active_return)}
          </p>
        </div>

        {/* Effects */}
        {[
          { label: `${ALLOC_LBL} Effect`, value: attr.allocation_effect, sub: ALLOC_DESC },
          { label: `${SEL_LBL} Effect`,   value: attr.selection_effect,  sub: SEL_DESC },
          { label: `${INT_LBL} Effect`,   value: attr.interaction_effect,sub: 'Combined weight × return' },
        ].map((m) => (
          <div key={m.label} className="bg-[#0B1220] border border-[#1E3A5F] rounded p-3">
            <p className="text-[9px] font-bold uppercase tracking-widest text-slate-400">{m.label}</p>
            <p className={`text-xl font-bold tabular-nums mt-1 ${color(m.value)}`}>{fmt(m.value)}</p>
            <p className="text-[9px] text-slate-400 mt-0.5 leading-tight">{m.sub}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-5 gap-4">
        {/* Attribution effects chart */}
        <div className="col-span-2 bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-4">Attribution Decomposition</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={effectData} barSize={36}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E3A5F" vertical={false} />
              <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#94A3B8' }} />
              <YAxis tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={(v) => `${v.toFixed(2)}%`} />
              <Tooltip {...darkTooltipProps} formatter={(v: number) => fmt(v)} />
              <ReferenceLine y={0} stroke="#CBD5E1" strokeWidth={1.5} />
              <Bar dataKey="value" name="Effect" radius={[3, 3, 0, 0]}>
                {effectData.map((e, i) => (
                  <Cell key={i} fill={e.value >= 0 ? e.fill : '#B91C1C'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
          <div className="mt-3 p-2 bg-white/[0.03] border border-[#1E3A5F] rounded text-[10px] text-slate-500">
            <strong className="text-slate-200">Active Return</strong> = Allocation + Selection + Interaction<br />
            {fmt(attr.allocation_effect)} + {fmt(attr.selection_effect)} + {fmt(attr.interaction_effect)} = <strong>{fmt(attr.active_return)}</strong>
          </div>
        </div>

        {/* Sector total effects chart */}
        <div className="col-span-3 bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
          <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-4">Attribution by Sector — Total Effect</h3>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={sectorData} layout="vertical" barSize={14} barGap={2}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1E3A5F" horizontal={false} />
              <XAxis type="number" tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={(v) => `${v.toFixed(2)}%`} />
              <YAxis type="category" dataKey="name" tick={{ fontSize: 10, fill: '#94A3B8' }} width={110} />
              <Tooltip {...darkTooltipProps} formatter={(v: number) => fmt(v)} />
              <ReferenceLine x={0} stroke="#CBD5E1" strokeWidth={1.5} />
              <Bar dataKey="allocation" name="Allocation" stackId="a" fill="#0066B3" />
              <Bar dataKey="selection" name="Selection" stackId="a" fill="#15803D" />
              <Bar dataKey="interaction" name="Interaction" stackId="a" fill="#B45309" radius={[0, 2, 2, 0]} />
            </BarChart>
          </ResponsiveContainer>
          <div className="flex gap-4 mt-2 text-[10px] text-slate-500">
            <span className="flex items-center gap-1"><span className="w-3 h-2 rounded-sm inline-block bg-barra-blue" /> Allocation</span>
            <span className="flex items-center gap-1"><span className="w-3 h-2 rounded-sm inline-block bg-brand-success" /> Selection</span>
            <span className="flex items-center gap-1"><span className="w-3 h-2 rounded-sm inline-block bg-brand-warning" /> Interaction</span>
          </div>
        </div>
      </div>

      {/* ── Brinson Attribution table ── */}
      <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
        <h3 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-3">Sector Attribution Detail</h3>
        <table className="w-full">
          <thead>
            <tr className="border-b border-[#1E3A5F]">
              {['Sector', 'Port. Wt.', 'Bench Wt.', 'Active Wt.', 'Port. Ret.', 'Bench Ret.', 'Allocation', 'Selection', 'Interaction', 'Total Effect'].map((h) => (
                <th key={h} className={`pb-2 text-[9px] font-bold uppercase tracking-widest text-slate-400 px-2 first:pl-0 ${h !== 'Sector' ? 'text-right' : ''}`}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[#143460]">
            {(attr.by_sector ?? []).map((s: any) => (
              <tr key={s.sector} className="hover:bg-white/[0.02]">
                <td className="py-1.5 pl-0 px-2 text-[11px] font-medium text-slate-200">{s.sector}</td>
                <td className="py-1.5 px-2 text-right text-[11px] tabular-nums text-slate-300">{s.port_weight.toFixed(1)}%</td>
                <td className="py-1.5 px-2 text-right text-[11px] tabular-nums text-slate-400">{s.bench_weight.toFixed(1)}%</td>
                <td className={`py-1.5 px-2 text-right text-[11px] tabular-nums font-medium ${color(s.active_weight)}`}>
                  {s.active_weight >= 0 ? '+' : ''}{s.active_weight.toFixed(1)}%
                </td>
                <td className="py-1.5 px-2 text-right text-[11px] tabular-nums text-slate-200">{fmt(s.port_return)}</td>
                <td className="py-1.5 px-2 text-right text-[11px] tabular-nums text-slate-400">{fmt(s.bench_return)}</td>
                <td className={`py-1.5 px-2 text-right text-[11px] tabular-nums font-medium ${color(s.allocation)}`}>{fmt(s.allocation)}</td>
                <td className={`py-1.5 px-2 text-right text-[11px] tabular-nums font-medium ${color(s.selection)}`}>{fmt(s.selection)}</td>
                <td className={`py-1.5 px-2 text-right text-[11px] tabular-nums ${color(s.interaction)}`}>{fmt(s.interaction)}</td>
                <td className="py-1.5 px-2">
                  <span className={`inline-block text-[10px] font-bold tabular-nums px-1.5 py-0.5 rounded ${bg(s.total_effect)}`}>
                    {fmt(s.total_effect)}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot className="border-t-2 border-[#1E3A5F]">
            <tr>
              <td colSpan={6} className="py-2 pl-0 px-2 text-[10px] font-bold uppercase tracking-widest text-slate-400">Portfolio Total</td>
              <td className={`py-2 px-2 text-right text-[11px] font-bold tabular-nums ${color(attr.allocation_effect)}`}>{fmt(attr.allocation_effect)}</td>
              <td className={`py-2 px-2 text-right text-[11px] font-bold tabular-nums ${color(attr.selection_effect)}`}>{fmt(attr.selection_effect)}</td>
              <td className={`py-2 px-2 text-right text-[11px] font-bold tabular-nums ${color(attr.interaction_effect)}`}>{fmt(attr.interaction_effect)}</td>
              <td className="py-2 px-2">
                <span className={`inline-block text-[10px] font-bold tabular-nums px-1.5 py-0.5 rounded ${bg(attr.active_return)}`}>
                  {fmt(attr.active_return)}
                </span>
              </td>
            </tr>
          </tfoot>
        </table>
      </div>
    </div>
  )
}
