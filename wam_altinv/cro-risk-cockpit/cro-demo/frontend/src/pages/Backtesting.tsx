import { useState, useEffect } from 'react'
import { useFund } from '@/context/FundContext'
import { fetchApi } from '@/lib/api'
import { formatCurrency } from '@/lib/formatters'
import {
  ComposedChart, Bar, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ReferenceLine, ResponsiveContainer, Scatter,
} from 'recharts'
import { ShieldCheck, ShieldAlert, AlertTriangle } from 'lucide-react'

const ZONE_STYLES: Record<string, { bg: string; text: string; icon: React.ElementType }> = {
  green:  { bg: 'bg-emerald-500/10 border-emerald-500/40',  text: 'text-emerald-300',  icon: ShieldCheck  },
  yellow: { bg: 'bg-amber-500/10 border-amber-500/40',  text: 'text-amber-300',  icon: AlertTriangle },
  red:    { bg: 'bg-red-500/10 border-red-500/40',      text: 'text-red-300',    icon: ShieldAlert   },
}

function Metric({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="flex flex-col">
      <span className="text-[9px] font-bold uppercase tracking-[0.15em] text-slate-400">{label}</span>
      <span className="text-lg font-bold tabular-nums mt-0.5 text-white">{value}</span>
      {sub && <span className="text-[10px] text-slate-400 mt-0.5">{sub}</span>}
    </div>
  )
}

export default function Backtesting() {
  const { selectedFund } = useFund()
  const [data, setData] = useState<any>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!selectedFund) return
    setLoading(true)
    fetchApi<any>(`/api/backtesting/${selectedFund}?days=252`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [selectedFund])

  if (loading || !data) {
    return <div className="flex items-center justify-center h-64 text-[12px] text-slate-400">Loading backtesting data…</div>
  }

  const zone = ZONE_STYLES[data.traffic_light] ?? ZONE_STYLES.green
  const ZoneIcon = zone.icon

  const chartData = (data.series || [])
    .filter((_: any, i: number) => i % 3 === 0)
    .map((d: any) => ({
      date: d.date?.slice(0, 10),
      var_95: Math.abs(d.var_95),
      var_99: Math.abs(d.var_99),
      realized_pnl: d.realized_pnl,
      exception: d.exception_95 ? d.realized_pnl : null,
    }))

  return (
    <div className="space-y-4">
      {/* KPI row */}
      <div className="grid grid-cols-4 gap-3">
        <div className={`rounded-lg p-4 border ${zone.bg}`}>
          <div className="flex items-center gap-2">
            <ZoneIcon className={`w-5 h-5 ${zone.text}`} />
            <span className={`text-[11px] font-bold uppercase tracking-wide ${zone.text}`}>Basel III Traffic Light</span>
          </div>
          <p className={`text-base font-semibold mt-1 ${zone.text}`}>{data.zone_description}</p>
        </div>
        <div className="bg-[#0B1220] rounded-lg p-4  border border-[#1E3A5F]">
          <Metric label="Observation Days" value={String(data.observation_days)} sub="252-day window" />
        </div>
        <div className="bg-[#0B1220] rounded-lg p-4  border border-[#1E3A5F]">
          <Metric label="Exceptions @ 95%" value={String(data.exceptions_95)} sub={`${data.exception_rate_95}% exception rate`} />
        </div>
        <div className="bg-[#0B1220] rounded-lg p-4  border border-[#1E3A5F]">
          <Metric label="Exceptions @ 99%" value={String(data.exceptions_99)} sub="Expected ≤2.5/yr" />
        </div>
      </div>

      {/* Chart */}
      <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F] p-5">
        <h2 className="text-[12px] font-bold uppercase tracking-widest text-slate-500 mb-4">
          Realized P&L vs VaR Limits — 252 Days
        </h2>
        <ResponsiveContainer width="100%" height={340}>
          <ComposedChart data={chartData} margin={{ top: 4, right: 16, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
            <XAxis dataKey="date" tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={v => v?.slice(5)} />
            <YAxis tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={v => `$${(v/1000).toFixed(0)}K`} />
            <Tooltip
              contentStyle={{ fontSize: 11, borderRadius: 6 }}
              formatter={(v: any, name: string) => [formatCurrency(v, true), name]}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <ReferenceLine y={0} stroke="#94a3b8" strokeWidth={1} />
            <Bar dataKey="realized_pnl" name="Realized P&L" fill="#93c5fd" opacity={0.7} radius={[2, 2, 0, 0]} />
            <Line dataKey="var_95" name="–VaR 95%" stroke="#ef4444" strokeWidth={1.5} dot={false} />
            <Line dataKey="var_99" name="–VaR 99%" stroke="#7c3aed" strokeWidth={1.5} dot={false} strokeDasharray="4 2" />
            <Scatter dataKey="exception" name="95% Exception" fill="#ef4444" />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Exception table */}
      {data.series?.filter((d: any) => d.exception_95).length > 0 && (
        <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F]">
          <div className="p-4 border-b border-[#1E3A5F]">
            <h2 className="text-[12px] font-bold uppercase tracking-widest text-slate-500">Exception Log</h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#1E3A5F] bg-white/[0.02]">
                  {['Date', 'Realized P&L', 'VaR 95%', 'VaR 99%', 'Exc 95%', 'Exc 99%'].map(h => (
                    <th key={h} className="px-3 py-2.5 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#143460]">
                {data.series.filter((d: any) => d.exception_95).slice(0, 20).map((d: any, i: number) => (
                  <tr key={i} className="hover:bg-white/[0.02]">
                    <td className="px-3 py-2 font-mono text-[11px] text-slate-300">{d.date?.slice(0, 10)}</td>
                    <td className="px-3 py-2 font-mono text-right text-red-600 font-medium">{formatCurrency(d.realized_pnl, true)}</td>
                    <td className="px-3 py-2 font-mono text-right text-slate-300">{formatCurrency(d.var_95, true)}</td>
                    <td className="px-3 py-2 font-mono text-right text-slate-300">{formatCurrency(d.var_99, true)}</td>
                    <td className="px-3 py-2 text-center">{d.exception_95 ? <span className="text-red-600 font-bold">✕</span> : '–'}</td>
                    <td className="px-3 py-2 text-center">{d.exception_99 ? <span className="text-purple-600 font-bold">✕</span> : '–'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
