import { useEffect, useState } from 'react'
import { fetchApi } from '@/lib/api'
import { formatCurrency } from '@/lib/formatters'
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, Legend, BarChart, Bar } from 'recharts'
import { Download } from 'lucide-react'
import { LoadingPill, SkelCardGrid } from '@/components/Skeleton'

type DailyResp = { latest: any; history: any[] }
type ConcResp  = { counterparties: any[] }
type IntraResp = { observations: any[] }
type StatusResp = { current: any; recent: any[] }

export default function Regulatory() {
  const [daily, setDaily] = useState<DailyResp>({ latest: {}, history: [] })
  const [conc, setConc]   = useState<ConcResp>({ counterparties: [] })
  const [intra, setIntra] = useState<IntraResp>({ observations: [] })
  const [status, setStatus] = useState<StatusResp>({ current: {}, recent: [] })
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      fetchApi<DailyResp>('/api/regulatory/daily?days=30'),
      fetchApi<ConcResp>('/api/regulatory/concentrations'),
      fetchApi<IntraResp>('/api/regulatory/intraday-supp?days=7'),
      fetchApi<StatusResp>('/api/regulatory/submission-status'),
    ])
      .then(([d, c, i, s]) => { setDaily(d); setConc(c); setIntra(i); setStatus(s) })
      .finally(() => setLoading(false))
  }, [])

  const l = daily.latest || {}
  const trend = daily.history.map(h => ({
    date: String(h.report_date).slice(5),
    hqla: Number(h.hqla_total) / 1e9,
    outflows: Number(h.net_outflows_30d) / 1e9,
    lcr: Number(h.lcr),
  }))

  // Intraday: aggregate by payment system × hour for the latest day
  const latestDate = intra.observations.length
    ? String(intra.observations[intra.observations.length - 1].obs_date)
    : ''
  const latestIntra = intra.observations.filter(o => String(o.obs_date) === latestDate)
  const psList = Array.from(new Set(latestIntra.map(o => o.payment_system)))
  const intraChart = Array.from({ length: 24 }, (_, h) => {
    const row: any = { hour: `${h}h` }
    for (const ps of psList) {
      const r = latestIntra.find(o => o.payment_system === ps && Number(o.hour_of_day) === h)
      if (r) row[ps] = Number(r.peak_net_gap) / 1e6
    }
    return row
  })

  return (
    <div className="space-y-6">
      <SubmissionBanner status={status} />
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Regulatory Liquidity Report</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest text-amber-300 bg-amber-500/10 border border-amber-500/40 px-2 py-0.5 rounded mr-2">Bank Treasury · Consolidated</span>
            Fed FR 2052a · OSFI LAR · Daily Submission Schedule
          </p>
        </div>
        <div className="flex items-center gap-3">
          <a
            data-tour="reg-xml-button"
            href={`/api/regulatory/export-xml${l.report_date ? `?as_of_date=${String(l.report_date).slice(0,10)}` : ''}`}
            className="inline-flex items-center gap-2 text-[11px] font-semibold px-3 py-2 bg-databricks-red text-white rounded hover:bg-databricks-red/90 transition-colors"
            download
            title="Download a Fed-schema FR 2052a XML for the current as-of date — ready to upload to IESUB"
          >
            <Download className="w-3.5 h-3.5" />
            Download FR 2052a XML
          </a>
          <div className="flex items-center gap-2 text-[10px] text-slate-500">
            {loading && <LoadingPill />}
            {l.report_date && <>as of {String(l.report_date).slice(0,10)}</>}
          </div>
        </div>
      </div>

      {/* Top KPIs */}
      {loading ? <SkelCardGrid cols={4} count={4} /> : (
        <div className="grid grid-cols-4 gap-3">
          <KPICard label="LCR" value={`${Number(l.lcr ?? 0).toFixed(1)}%`} sub="vs 100% min" color={Number(l.lcr ?? 0) >= 100 ? 'text-emerald-400' : 'text-red-400'} />
          <KPICard label="Total HQLA" value={formatCurrency(Number(l.hqla_total ?? 0), true)} sub="L1+L2A+L2B (weighted)" color="text-white" />
          <KPICard label="Net 30d Outflows" value={formatCurrency(Number(l.net_outflows_30d ?? 0), true)} sub="Outflows − capped inflows" color="text-amber-400" />
          <KPICard label="Inflows / Outflows" value={`${((Number(l.total_inflows_30d ?? 0) / Math.max(Number(l.total_outflows_30d ?? 1), 1)) * 100).toFixed(0)}%`} sub="Capped at 75% per Basel" color="text-blue-400" />
        </div>
      )}

      {/* HQLA breakdown table */}
      <Panel title="HQLA Composition — Line-Item Schedule">
        <div className="grid grid-cols-2 gap-6">
          <div>
            <h4 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-2">Level 1 (No Haircut)</h4>
            <ScheduleRow label="Cash & Balances at Federal Reserve" value={Number(l.cash_fed_reserve ?? 0)} />
            <ScheduleRow label="US Treasury Securities" value={Number(l.ust_securities ?? 0)} />
            <ScheduleRow label="US Agency Securities" value={Number(l.agency_securities ?? 0)} />
            <ScheduleRow label="US Agency MBS (Explicit)" value={Number(l.agency_mbs ?? 0)} />
            <ScheduleRow label="Foreign Sovereign (0% RW)" value={Number(l.foreign_sovereign ?? 0)} />
            <ScheduleRow label="Subtotal Level 1" value={Number(l.hqla_l1_total ?? 0)} bold />
          </div>
          <div>
            <h4 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-2">Levels 2A & 2B</h4>
            <ScheduleRow label="Subtotal Level 2A (15% haircut)" value={Number(l.hqla_l2a_total ?? 0)} bold />
            <ScheduleRow label="Corp IG L2B (50% haircut)" value={Number(l.corp_ig_l2b ?? 0)} />
            <ScheduleRow label="Equities L2B" value={Number(l.equities_l2b ?? 0)} />
            <ScheduleRow label="Subtotal Level 2B" value={Number(l.hqla_l2b_total ?? 0)} bold />
            <ScheduleRow label="TOTAL HQLA (post-haircut)" value={Number(l.hqla_total ?? 0)} bold highlight />
          </div>
        </div>
      </Panel>

      {/* Outflows breakdown */}
      <Panel title="Net 30-Day Outflows — by Counterparty Type">
        <div className="grid grid-cols-2 gap-6">
          <div>
            <h4 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-2">Outflows</h4>
            <ScheduleRow label="Retail" value={Number(l.retail_outflows ?? 0)} />
            <ScheduleRow label="Small / Medium Business" value={Number(l.smb_outflows ?? 0)} />
            <ScheduleRow label="Operational Deposits" value={Number(l.operational_outflows ?? 0)} />
            <ScheduleRow label="Non-Operational Wholesale" value={Number(l.nonop_wholesale_outflows ?? 0)} />
            <ScheduleRow label="Unsecured Wholesale" value={Number(l.unsecured_wholesale_outflows ?? 0)} />
            <ScheduleRow label="Secured / Repo" value={Number(l.secured_outflows ?? 0)} />
            <ScheduleRow label="Other" value={Number(l.other_outflows ?? 0)} />
            <ScheduleRow label="TOTAL OUTFLOWS" value={Number(l.total_outflows_30d ?? 0)} bold highlight />
          </div>
          <div>
            <h4 className="text-[10px] font-bold uppercase tracking-widest text-slate-400 mb-2">Inflows (capped 75%)</h4>
            <ScheduleRow label="Secured Inflows" value={Number(l.inflows_secured ?? 0)} />
            <ScheduleRow label="Unsecured Inflows" value={Number(l.inflows_unsecured ?? 0)} />
            <ScheduleRow label="TOTAL INFLOWS" value={Number(l.total_inflows_30d ?? 0)} bold />
            <div className="mt-4">
              <ScheduleRow label="NET 30-DAY OUTFLOWS" value={Number(l.net_outflows_30d ?? 0)} bold highlight />
            </div>
          </div>
        </div>
      </Panel>

      {/* Trend chart */}
      <Panel title="30-Day Trend (HQLA, Net Outflows, LCR)">
        <ResponsiveContainer width="100%" height={240}>
          <LineChart data={trend}>
            <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
            <XAxis dataKey="date" tick={{ fill: '#94a3b8', fontSize: 10 }} />
            <YAxis yAxisId="left" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `$${v.toFixed(1)}B`} />
            <YAxis yAxisId="right" orientation="right" tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `${v.toFixed(0)}%`} />
            <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} />
            <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
            <Line yAxisId="left"  type="monotone" dataKey="hqla"     stroke="#10B981" dot={false} strokeWidth={2} name="HQLA ($B)" />
            <Line yAxisId="left"  type="monotone" dataKey="outflows" stroke="#EF4444" dot={false} strokeWidth={2} name="Net Outflows ($B)" />
            <Line yAxisId="right" type="monotone" dataKey="lcr"      stroke="#3B82F6" dot={false} strokeWidth={2} name="LCR %" />
          </LineChart>
        </ResponsiveContainer>
      </Panel>

      <div className="grid grid-cols-2 gap-4">
        {/* Concentration table */}
        <Panel title="Top Counterparty Funding Concentrations">
          <div className="overflow-x-auto">
            <table className="w-full text-[11px]">
              <thead>
                <tr className="border-b border-[#1E3A5F] text-left text-slate-400 uppercase text-[9px] tracking-wider">
                  <th className="px-2 py-1.5">Rank</th>
                  <th className="px-2 py-1.5">Counterparty</th>
                  <th className="px-2 py-1.5">Type</th>
                  <th className="px-2 py-1.5 text-right">Unsecured</th>
                  <th className="px-2 py-1.5 text-right">% Tot Unsec</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#143460]">
                {conc.counterparties.slice(0, 12).map((c: any) => (
                  <tr key={c.rank_overall} className="hover:bg-white/[0.02]">
                    <td className="px-2 py-1.5 text-slate-300">#{c.rank_overall}</td>
                    <td className="px-2 py-1.5 text-white font-medium">{c.counterparty_name}</td>
                    <td className="px-2 py-1.5 text-slate-300">{c.counterparty_type}</td>
                    <td className="px-2 py-1.5 text-right font-mono text-white font-semibold">{formatCurrency(Number(c.unsecured_notional), true)}</td>
                    <td className="px-2 py-1.5 text-right font-mono text-slate-200">{Number(c.pct_of_total_unsecured).toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        {/* Intraday by payment system */}
        <Panel title={`Intraday Net Gap by Payment System (${latestDate.slice(5) || 'today'})`}>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={intraChart}>
              <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
              <XAxis dataKey="hour" tick={{ fill: '#94a3b8', fontSize: 9 }} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `$${v.toFixed(0)}M`} />
              <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `$${Number(v).toFixed(1)}M`} />
              <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
              {psList.map((ps, i) => {
                const colors = ['#10B981', '#3B82F6', '#F59E0B', '#8B5CF6']
                return <Bar key={ps} dataKey={ps} fill={colors[i % colors.length]} stackId="ig" />
              })}
            </BarChart>
          </ResponsiveContainer>
        </Panel>
      </div>
    </div>
  )
}

function KPICard({ label, value, sub, color }: { label: string; value: string; sub: string; color: string }) {
  return (
    <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4">
      <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">{label}</p>
      <p className={`text-2xl font-bold mt-1 ${color}`}>{value}</p>
      <p className="text-[10px] text-slate-500 mt-1">{sub}</p>
    </div>
  )
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="bg-[#0B1220] border border-[#1E3A5F] rounded">
      <div className="px-4 py-2.5 border-b border-[#1E3A5F]">
        <h3 className="text-[11px] font-bold uppercase tracking-widest text-slate-300">{title}</h3>
      </div>
      <div className="p-3">{children}</div>
    </div>
  )
}

function ScheduleRow({ label, value, bold, highlight }: { label: string; value: number; bold?: boolean; highlight?: boolean }) {
  return (
    <div className={`flex justify-between py-1 text-[11px] ${highlight ? 'border-t border-[#1E3A5F] pt-2 mt-1' : ''}`}>
      <span className={`${bold ? 'text-white font-semibold' : 'text-slate-300'}`}>{label}</span>
      <span className={`font-mono ${bold ? 'text-white font-semibold' : 'text-slate-200'} ${highlight ? 'text-amber-400' : ''}`}>{formatCurrency(value, true)}</span>
    </div>
  )
}

function SubmissionBanner({ status }: { status: { current: any; recent: any[] } }) {
  const c = status.current || {}
  if (!c.as_of_date) return null

  const statusName = String(c.status || '')
  // Status → visual style
  const visual =
    statusName === 'Filed'                 ? { bg: 'bg-emerald-500/10', border: 'border-emerald-500/40', dot: 'bg-emerald-400', text: 'text-emerald-300', icon: '✓' } :
    statusName === 'Approved - Awaiting Filing' ? { bg: 'bg-blue-500/10',   border: 'border-blue-500/40',   dot: 'bg-blue-400',   text: 'text-blue-300',   icon: '◷' } :
    statusName === 'In Reconciliation'     ? { bg: 'bg-amber-500/10',  border: 'border-amber-500/40',  dot: 'bg-amber-400 animate-pulse', text: 'text-amber-300', icon: '◔' } :
    /* Data Capture */                       { bg: 'bg-slate-500/10',  border: 'border-slate-500/40',  dot: 'bg-slate-400',  text: 'text-slate-300',  icon: '◐' }

  // Compute time-to-deadline in hours
  const deadline = c.filing_deadline ? new Date(c.filing_deadline) : null
  const now = new Date()
  const hoursLeft = deadline ? Math.floor((deadline.getTime() - now.getTime()) / 3600000) : null
  const deadlineLabel = deadline
    ? deadline.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZoneName: 'short' })
    : 'TBD'

  const reconPct = c.line_items_total ? Math.round(100 * Number(c.line_items_reconciled) / Number(c.line_items_total)) : 0
  const filedCount = status.recent.filter(r => r.status === 'Filed').length
  const lateCount  = status.recent.filter(r => r.late_flag).length

  return (
    <div className={`flex items-center justify-between gap-6 px-4 py-3 border ${visual.border} ${visual.bg} rounded`}>
      <div className="flex items-center gap-4">
        <div className="flex items-center gap-2">
          <span className={`w-2.5 h-2.5 rounded-full ${visual.dot}`} />
          <div>
            <p className={`text-[10px] font-bold uppercase tracking-widest ${visual.text}`}>
              {c.regulator} · {c.report_name}
            </p>
            <p className="text-[11px] text-slate-400 mt-0.5">
              {c.filing_category} · {c.cadence} cadence · {c.submission_channel} channel · schema {c.schema_version}
            </p>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-5 text-[11px]">
        <Stat label="As-of"      value={String(c.as_of_date).slice(0,10)} />
        <Stat label="Status"     value={`${visual.icon} ${statusName}`} valueClass={visual.text + ' font-semibold'} />
        <Stat label="Deadline"   value={deadlineLabel} sub={hoursLeft !== null ? (hoursLeft >= 0 ? `${hoursLeft}h left` : `${-hoursLeft}h overdue`) : undefined} subClass={hoursLeft !== null && hoursLeft < 6 ? 'text-red-400' : 'text-slate-400'} />
        <Stat label="Recon"      value={`${reconPct}%`} sub={`${c.line_items_reconciled}/${c.line_items_total}`} subClass={reconPct < 100 ? 'text-amber-400' : 'text-emerald-400'} />
        <Stat label="Validation" value={Number(c.validation_errors) > 0 ? `${c.validation_errors} errors` : 'clean'} valueClass={Number(c.validation_errors) > 0 ? 'text-red-400' : 'text-emerald-400'} />
        <Stat label="10d Track Record" value={`${filedCount}/10 filed`} sub={lateCount > 0 ? `${lateCount} late` : 'no late filings'} subClass={lateCount > 0 ? 'text-amber-400' : 'text-emerald-400'} />
      </div>
    </div>
  )
}

function Stat({ label, value, valueClass, sub, subClass }: { label: string; value: string; valueClass?: string; sub?: string; subClass?: string }) {
  return (
    <div className="flex flex-col">
      <span className="text-[9px] font-bold uppercase tracking-widest text-slate-500">{label}</span>
      <span className={`text-[12px] ${valueClass || 'text-white'}`}>{value}</span>
      {sub && <span className={`text-[9px] mt-0.5 ${subClass || 'text-slate-500'}`}>{sub}</span>}
    </div>
  )
}
