import { useState, useEffect } from 'react'
import { darkTooltipProps } from '@/lib/chartTheme'
import { useFund } from '@/context/FundContext'
import { fetchApi } from '@/lib/api'
import { formatDateTime } from '@/lib/formatters'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Cell, ResponsiveContainer, ReferenceLine } from 'recharts'

const STATUS_PILL: Record<string, string> = {
  Breach:  'bg-red-100 text-red-300',
  Warning: 'bg-amber-100 text-amber-300',
  OK:      'bg-green-100 text-emerald-300',
}

const UTIL_COLOR = (pct: number) => pct >= 100 ? '#ef4444' : pct >= 80 ? '#f59e0b' : '#22c55e'

function KPICard({ label, value, color }: { label: string; value: string | number; color?: string }) {
  return (
    <div className="bg-[#0B1220] rounded-lg p-4  border border-[#1E3A5F]">
      <p className="text-[9px] font-bold uppercase tracking-[0.15em] text-slate-400">{label}</p>
      <p className={`text-2xl font-bold mt-1 tabular-nums ${color ?? 'text-white'}`}>{value}</p>
    </div>
  )
}

export default function Limits() {
  const { selectedFund } = useFund()
  const [status, setStatus] = useState<any>(null)
  const [breaches, setBreaches] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!selectedFund) return
    setLoading(true)
    Promise.all([
      fetchApi<any>(`/api/limits/status?fund_id=${selectedFund}`),
      fetchApi<any>(`/api/limits/breaches?fund_id=${selectedFund}&days=30`),
    ])
      .then(([s, b]) => { setStatus(s); setBreaches(b.breaches || []) })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [selectedFund])

  if (loading || !status) {
    return <div className="flex items-center justify-center h-64 text-[12px] text-slate-400">Loading limit data…</div>
  }

  const limits: any[] = status.limits || []
  const summary = status.summary || {}
  const chartData = limits.map((l: any) => ({
    name: l.limit_name?.replace(/ Limit$/, '').slice(0, 20),
    util: Math.round(l.utilization_pct * 100),
    status: l.status,
  }))

  return (
    <div className="space-y-4">
      {/* KPI row */}
      <div className="grid grid-cols-4 gap-3">
        <KPICard label="Total Limits" value={summary.total ?? 0} />
        <KPICard label="Breached" value={summary.breached ?? 0} color={summary.breached > 0 ? 'text-red-600' : 'text-white'} />
        <KPICard label="Warning" value={summary.warning ?? 0} color={summary.warning > 0 ? 'text-amber-600' : 'text-white'} />
        <KPICard label="OK" value={summary.ok ?? 0} color="text-green-600" />
      </div>

      {/* Utilization bar chart */}
      <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F] p-5">
        <h2 className="text-[12px] font-bold uppercase tracking-widest text-slate-500 mb-4">Limit Utilization %</h2>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={chartData} layout="vertical" margin={{ left: 16, right: 32 }}>
            <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#f1f5f9" />
            <XAxis type="number" domain={[0, 120]} tick={{ fontSize: 10, fill: '#94A3B8' }} tickFormatter={v => `${v}%`} />
            <YAxis type="category" dataKey="name" tick={{ fontSize: 10, fill: '#94A3B8' }} width={140} />
            <Tooltip {...darkTooltipProps} formatter={(v: any) => [`${v}%`, 'Utilization']} />
            <ReferenceLine x={100} stroke="#ef4444" strokeDasharray="4 2" label={{ value: 'Limit', fontSize: 10, fill: '#ef4444' }} />
            <ReferenceLine x={80}  stroke="#f59e0b" strokeDasharray="4 2" label={{ value: '80%', fontSize: 10, fill: '#f59e0b' }} />
            <Bar dataKey="util" radius={[0, 4, 4, 0]}>
              {chartData.map((entry: any, i: number) => (
                <Cell key={i} fill={UTIL_COLOR(entry.util)} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Limits table */}
      <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F]">
        <div className="p-4 border-b border-[#1E3A5F]">
          <h2 className="text-[12px] font-bold uppercase tracking-widest text-slate-500">Risk Limit Details</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[#1E3A5F] bg-white/[0.02]">
                {['Limit Name', 'Type', 'Current', 'Limit', 'Utilization', 'Status'].map(h => (
                  <th key={h} className="px-3 py-2.5 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {limits.map((l: any, i: number) => (
                <tr key={i} className="hover:bg-white/[0.02]">
                  <td className="px-3 py-2.5 font-medium text-white">{l.limit_name}</td>
                  <td className="px-3 py-2.5 text-slate-400">{l.limit_type}</td>
                  <td className="px-3 py-2.5 font-mono text-right text-slate-200">{l.current_value?.toFixed(4)}</td>
                  <td className="px-3 py-2.5 font-mono text-right text-slate-200">{l.limit_value?.toFixed(4)}</td>
                  <td className="px-3 py-2.5">
                    <div className="flex items-center gap-2">
                      <div className="flex-1 bg-[#143460] rounded-full h-1.5">
                        <div
                          className="h-1.5 rounded-full"
                          style={{ width: `${Math.min(l.utilization_pct * 100, 100)}%`, backgroundColor: UTIL_COLOR(l.utilization_pct * 100) }}
                        />
                      </div>
                      <span className="font-mono text-[11px] text-slate-300 w-12 text-right">
                        {(l.utilization_pct * 100).toFixed(1)}%
                      </span>
                    </div>
                  </td>
                  <td className="px-3 py-2.5">
                    <span className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${STATUS_PILL[l.status] ?? 'bg-[#143460] text-slate-300'}`}>
                      {l.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Breach log */}
      {breaches.length > 0 && (
        <div className="bg-[#0B1220] rounded-xl  border border-[#1E3A5F]">
          <div className="p-4 border-b border-[#1E3A5F]">
            <h2 className="text-[12px] font-bold uppercase tracking-widest text-slate-500">
              Breach Log — Last 30 Days ({breaches.length})
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[#1E3A5F] bg-white/[0.02]">
                  {['Time', 'Limit', 'Severity', 'Breach Value', 'Limit Value', 'Excess', 'Ack'].map(h => (
                    <th key={h} className="px-3 py-2.5 text-left text-xs font-semibold text-slate-400 uppercase tracking-wide">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#143460]">
                {breaches.slice(0, 20).map((b: any, i: number) => (
                  <tr key={i} className="hover:bg-white/[0.02]">
                    <td className="px-3 py-2 font-mono text-[11px] text-slate-400">{formatDateTime(b.breach_ts)}</td>
                    <td className="px-3 py-2 text-white">{b.limit_name}</td>
                    <td className="px-3 py-2">
                      <span className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${b.severity === 'Critical' ? 'bg-red-100 text-red-300' : 'bg-amber-100 text-amber-300'}`}>
                        {b.severity}
                      </span>
                    </td>
                    <td className="px-3 py-2 font-mono text-right text-red-600">{b.breach_value?.toFixed(4)}</td>
                    <td className="px-3 py-2 font-mono text-right text-slate-300">{b.limit_value?.toFixed(4)}</td>
                    <td className="px-3 py-2 font-mono text-right text-slate-300">{b.excess_amount?.toFixed(4)}</td>
                    <td className="px-3 py-2 text-center">
                      {b.acknowledged
                        ? <span className="text-green-600 text-xs font-medium">Yes</span>
                        : <span className="text-red-500 text-xs font-medium">No</span>}
                    </td>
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
