import { useState } from 'react'
import { AlertTriangle, AlertCircle, Info, ChevronDown, ChevronRight, Sparkles } from 'lucide-react'
import { useSignals, type RiskSignal } from '@/hooks/useSignals'
import { formatCurrency } from '@/lib/formatters'

const SEVERITY_STYLE: Record<RiskSignal['severity'], { bg: string; border: string; text: string; icon: any }> = {
  critical: { bg: 'bg-red-500/10',     border: 'border-red-300',    text: 'text-red-300',    icon: AlertCircle },
  warning:  { bg: 'bg-amber-500/10',   border: 'border-amber-300',  text: 'text-amber-300',  icon: AlertTriangle },
  info:     { bg: 'bg-blue-500/10',    border: 'border-blue-500/40',   text: 'text-blue-300',   icon: Info },
}

const SEVERITY_LABEL: Record<RiskSignal['severity'], string> = {
  critical: 'Critical',
  warning:  'Warning',
  info:     'Info',
}

function SignalCard({ s }: { s: RiskSignal }) {
  const [open, setOpen] = useState(false)
  const sty = SEVERITY_STYLE[s.severity] ?? SEVERITY_STYLE.info
  const Icon = sty.icon
  const impactColor =
    s.impact_direction === 'loss' ? 'text-red-400'  :
    s.impact_direction === 'gain' ? 'text-emerald-400' :
                                     'text-slate-500'
  return (
    <div className={`border-l-4 ${sty.border} ${sty.bg} rounded-r border border-y border-r border-[#1E3A5F]`}>
      <div className="px-4 py-3">
        <div className="flex items-start gap-3">
          <Icon className={`w-4 h-4 mt-0.5 flex-shrink-0 ${sty.text}`} />
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-2 mb-1">
              <span className={`text-[9px] font-bold uppercase tracking-widest ${sty.text}`}>
                {SEVERITY_LABEL[s.severity]}
              </span>
              <span className="text-[9px] text-slate-400 font-mono">·</span>
              <span className="text-[9px] text-slate-500 uppercase tracking-wide">
                {s.signal_type.replace(/_/g, ' ')}
              </span>
              <span className="text-[9px] text-slate-400 font-mono">·</span>
              <span className="text-[9px] text-slate-500">
                {s.source_kind || 'computed'}
              </span>
            </div>
            <p className="text-[13px] font-semibold text-white leading-snug">
              {s.headline}
            </p>
            {s.source_event && (
              <p className="text-[11px] text-slate-500 mt-1 leading-snug">
                {s.source_event}
              </p>
            )}
            <div className="flex items-center gap-4 mt-2">
              {s.calculated_impact_usd != null && (
                <div>
                  <span className="text-[9px] uppercase tracking-widest text-slate-500 font-bold">Est. impact</span>
                  <p className={`text-[14px] font-bold tabular-nums ${impactColor}`}>
                    {s.calculated_impact_usd >= 0 ? '+' : ''}{formatCurrency(s.calculated_impact_usd, true)}
                  </p>
                </div>
              )}
              {(s.affected_count ?? 0) > 0 && (
                <button
                  onClick={() => setOpen((v) => !v)}
                  className="flex items-center gap-1 text-[11px] font-semibold text-databricks-red hover:text-blue-800 transition-colors"
                >
                  {open ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
                  {s.affected_count} affected position{s.affected_count !== 1 ? 's' : ''}
                </button>
              )}
            </div>
            {open && s.affected_positions && s.affected_positions.length > 0 && (
              <div className="flex flex-wrap gap-1.5 mt-2 pt-2 border-t border-[#1E3A5F]/60">
                {s.affected_positions.map((t) => (
                  <span key={t} className="text-[10px] font-mono font-semibold px-1.5 py-0.5 bg-[#0B1220] border border-[#1E3A5F] rounded text-slate-200">
                    {t}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

export default function RiskSignals({ fundId }: { fundId: string }) {
  const { data: signals, loading } = useSignals(fundId)
  const totalImpact = signals.reduce(
    (s, x) => s + (typeof x.calculated_impact_usd === 'number' ? x.calculated_impact_usd : 0),
    0
  )
  const critical = signals.filter((s) => s.severity === 'critical').length
  const warning  = signals.filter((s) => s.severity === 'warning').length

  return (
    <div className="bg-[#0B1220] border border-[#1E3A5F] rounded">
      <div className="flex items-center justify-between px-4 py-3 border-b border-[#1E3A5F]">
        <div className="flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-databricks-red" />
          <h3 className="text-[13px] font-bold text-white">AI Risk Signals</h3>
          <span className="text-[10px] text-slate-400 font-mono">
            · Real-time · {signals.length} active
          </span>
        </div>
        <div className="flex items-center gap-3 text-[10px]">
          {critical > 0 && (
            <span className="inline-flex items-center gap-1 font-bold text-red-400">
              <span className="w-1.5 h-1.5 rounded-full bg-brand-danger" />
              {critical} critical
            </span>
          )}
          {warning > 0 && (
            <span className="inline-flex items-center gap-1 font-bold text-amber-600">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
              {warning} warning
            </span>
          )}
          {totalImpact !== 0 && (
            <span className="text-slate-500">
              Net est. impact:{' '}
              <span className={`font-bold tabular-nums ${totalImpact < 0 ? 'text-red-400' : 'text-emerald-400'}`}>
                {totalImpact >= 0 ? '+' : ''}{formatCurrency(totalImpact, true)}
              </span>
            </span>
          )}
        </div>
      </div>
      <div className="divide-y divide-[#143460] max-h-[460px] overflow-y-auto">
        {loading ? (
          <div className="px-4 py-8 text-center text-[11px] text-slate-400">Loading signals…</div>
        ) : signals.length === 0 ? (
          <div className="px-4 py-8 text-center text-[11px] text-slate-400">
            No active signals for this fund.
          </div>
        ) : (
          signals.map((s) => <SignalCard key={s.signal_id} s={s} />)
        )}
      </div>
    </div>
  )
}
