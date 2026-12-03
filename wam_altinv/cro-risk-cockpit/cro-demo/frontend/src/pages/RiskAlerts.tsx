import { useState } from 'react'
import { useFund } from '@/context/FundContext'
import { useAlerts, useAlertsSummary, acknowledgeAlert } from '@/hooks/useAlerts'
import { formatCurrency, timeAgo } from '@/lib/formatters'
import { AlertTriangle, CheckCircle2 } from 'lucide-react'

const SEV_STYLE: Record<string, string> = {
  Critical: 'bg-red-500/10 text-red-400 border border-red-500/30',
  Warning:  'bg-amber-500/10 text-amber-400 border border-amber-500/30',
  Info:     'bg-blue-500/10 text-databricks-red border border-blue-500/30',
}

export default function RiskAlerts() {
  const { selectedFund } = useFund()
  const [showAcknowledged, setShowAcknowledged] = useState(false)
  const [severityFilter, setSeverityFilter] = useState('')
  const { data: alerts, loading, refresh } = useAlerts(selectedFund, showAcknowledged ? undefined : false)
  const { data: summary } = useAlertsSummary(selectedFund)

  const filtered = severityFilter ? alerts.filter((a: any) => a.severity === severityFilter) : alerts

  const handleAck = async (id: number) => { await acknowledgeAlert(id); refresh() }

  return (
    <div className="space-y-4">
      {/* Summary strip */}
      <div className="grid grid-cols-4 gap-3">
        {[
          { label: 'Active Alerts',  value: summary?.active ?? 0,   color: 'border-l-barra-navy' },
          { label: 'Critical',       value: summary?.critical ?? 0,  color: 'border-l-brand-danger' },
          { label: 'Warning',        value: summary?.warning ?? 0,   color: 'border-l-brand-warning' },
          { label: 'Total (All Time)',value: summary?.total ?? 0,    color: 'border-l-slate-300' },
        ].map((m) => (
          <div key={m.label} className={`bg-[#0B1220] border border-[#1E3A5F] border-l-4 ${m.color} rounded p-4`}>
            <p className="text-[9px] font-bold uppercase tracking-widest text-slate-400">{m.label}</p>
            <p className="text-3xl font-bold tabular-nums text-white mt-1">{m.value}</p>
          </div>
        ))}
      </div>

      {/* Table */}
      <div className="bg-[#0B1220] border border-[#1E3A5F] rounded">
        {/* Toolbar */}
        <div className="flex items-center gap-3 px-4 py-2.5 border-b border-[#1E3A5F]">
          <span className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Filter:</span>
          <select value={severityFilter} onChange={e => setSeverityFilter(e.target.value)}
            className="text-xs border border-[#1E3A5F] rounded px-2 py-1 bg-[#0B1220] text-slate-200 focus:outline-none focus:ring-1 focus:ring-databricks-red cursor-pointer">
            <option value="" className="bg-[#0B1220] text-slate-200">All Severities</option>
            <option className="bg-[#0B1220] text-slate-200">Critical</option>
            <option className="bg-[#0B1220] text-slate-200">Warning</option>
          </select>
          <label className="flex items-center gap-1.5 text-xs text-slate-500 cursor-pointer">
            <input type="checkbox" checked={showAcknowledged} onChange={e => setShowAcknowledged(e.target.checked)}
              className="rounded border-[#1E3A5F] text-databricks-red focus:ring-databricks-red" />
            Show acknowledged
          </label>
          <span className="ml-auto text-[11px] text-slate-400">{filtered.length} alerts</span>
        </div>

        <table className="w-full">
          <thead>
            <tr className="border-b border-[#1E3A5F] bg-white/[0.03]">
              {['Sev.', 'Limit Name', 'Type', 'Breach Value', 'Limit Value', 'Excess', 'Time', 'Notes', 'Action'].map((h) => (
                <th key={h} className={`px-3 py-2 text-[9px] font-bold uppercase tracking-widest text-slate-300 text-left whitespace-nowrap`}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[#143460]">
            {loading ? (
              <tr><td colSpan={9} className="py-8 text-center text-[12px] text-slate-400">Loading…</td></tr>
            ) : filtered.length === 0 ? (
              <tr>
                <td colSpan={9} className="py-8 text-center">
                  <CheckCircle2 className="w-8 h-8 text-emerald-400 mx-auto mb-2" />
                  <p className="text-[12px] text-slate-400">No active alerts</p>
                </td>
              </tr>
            ) : filtered.map((a: any) => (
              <tr key={a.id} className={`hover:bg-white/[0.02] ${a.acknowledged ? 'opacity-60' : ''}`}>
                <td className="px-3 py-2">
                  <span className={`inline-flex items-center gap-1 text-[10px] font-bold px-1.5 py-0.5 rounded ${SEV_STYLE[a.severity] ?? SEV_STYLE.Info}`}>
                    <AlertTriangle className="w-3 h-3" /> {a.severity}
                  </span>
                </td>
                <td className="px-3 py-2 text-[11px] font-medium text-white">{a.limit_name}</td>
                <td className="px-3 py-2 text-[11px] text-slate-500">{a.limit_type}</td>
                <td className="px-3 py-2 text-[11px] tabular-nums font-semibold text-red-400">{a.breach_value.toFixed(3)}</td>
                <td className="px-3 py-2 text-[11px] tabular-nums text-slate-400">{a.limit_value.toFixed(3)}</td>
                <td className="px-3 py-2 text-[11px] tabular-nums text-red-400 font-medium">{formatCurrency(a.excess_amount, true)}</td>
                <td className="px-3 py-2 text-[11px] text-slate-400 whitespace-nowrap">{timeAgo(a.breach_ts)}</td>
                <td className="px-3 py-2 text-[11px] text-slate-500 max-w-[200px] truncate">{a.explanation ?? '—'}</td>
                <td className="px-3 py-2">
                  {!a.acknowledged ? (
                    <button onClick={() => handleAck(a.id)}
                      className="text-[10px] font-semibold px-2 py-1 border border-databricks-red/50 text-databricks-red rounded hover:bg-databricks-red/10 transition-colors">
                      Acknowledge
                    </button>
                  ) : (
                    <div className="text-[10px] text-slate-300 flex flex-col gap-0.5">
                      <span className="flex items-center gap-1">
                        <CheckCircle2 className="w-3 h-3 text-emerald-400" />
                        <span className="font-medium">{a.acknowledged_by || 'Unknown'}</span>
                      </span>
                      {a.acknowledged_at && (
                        <span className="text-slate-500 text-[9px] pl-4">{timeAgo(a.acknowledged_at)}</span>
                      )}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
