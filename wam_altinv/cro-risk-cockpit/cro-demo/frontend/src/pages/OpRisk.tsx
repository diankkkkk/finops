import { useEffect, useState } from 'react'
import { fetchApi, postApi } from '@/lib/api'
import { formatCurrency } from '@/lib/formatters'
import { LoadingPill, SkelCardGrid } from '@/components/Skeleton'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Cell, Legend } from 'recharts'
import { Sparkles, Loader2 } from 'lucide-react'

type LossResp    = { events: any[] }
type SummaryResp = { by_type: any[]; by_business_line: any[]; heatmap: any[] }
type KRIResp     = { kris: any[] }
type CapResp     = { by_business_line: any[] }
type ClassifyResp = { classification: any; similar_events: any[]; models_used: any; error?: string }

const STATUS_COLOR: Record<string, string> = {
  RED:   'text-red-400',
  AMBER: 'text-amber-400',
  GREEN: 'text-emerald-400',
}
const STATUS_BG: Record<string, string> = {
  RED:   'bg-red-500/10   border-red-500/40',
  AMBER: 'bg-amber-500/10 border-amber-500/40',
  GREEN: 'bg-emerald-500/10 border-emerald-500/40',
}

export default function OpRisk() {
  const [loss, setLoss]       = useState<LossResp>({ events: [] })
  const [summary, setSummary] = useState<SummaryResp>({ by_type: [], by_business_line: [], heatmap: [] })
  const [kris, setKris]       = useState<KRIResp>({ kris: [] })
  const [cap, setCap]         = useState<CapResp>({ by_business_line: [] })
  // AI triage state
  const [incidentText, setIncidentText] = useState<string>('')
  const [triage, setTriage] = useState<ClassifyResp | null>(null)
  const [triaging, setTriaging] = useState<boolean>(false)
  const [loading, setLoading] = useState(true)

  const SAMPLE_INCIDENT = `On 2026-05-12 at approximately 14:30 ET, the equity derivatives desk head identified that one of the junior traders (employed 8 months) had circumvented the pre-trade position-limit check on illiquid OTC structured notes by booking trades through an off-system pricing sheet referenced as "client accommodation pricing." The trader's book showed apparent P&L of +$1.8M, but month-end mark-to-market revealed actual losses of $5.4M against the limits-breach exposure that peaked at $42M notional. Internal audit referral initiated; trader placed on administrative leave pending investigation. No client impact identified. Estimated recovery via insurance: 30-40%.`

  async function runTriage() {
    if (!incidentText.trim() || triaging) return
    setTriaging(true)
    setTriage(null)
    try {
      const res = await postApi<ClassifyResp>('/api/op-risk/classify-incident', { description: incidentText })
      setTriage(res)
    } catch (e) {
      setTriage({ classification: {}, similar_events: [], models_used: {}, error: String(e) })
    } finally {
      setTriaging(false)
    }
  }

  useEffect(() => {
    Promise.all([
      fetchApi<LossResp>('/api/op-risk/loss-events?days=730'),
      fetchApi<SummaryResp>('/api/op-risk/loss-summary'),
      fetchApi<KRIResp>('/api/op-risk/kris'),
      fetchApi<CapResp>('/api/op-risk/capital'),
    ])
      .then(([l, s, k, c]) => { setLoss(l); setSummary(s); setKris(k); setCap(c) })
      .finally(() => setLoading(false))
  }, [])

  const totalLossYTD = loss.events
    .filter(e => new Date(String(e.event_date)) >= new Date(new Date().getFullYear(), 0, 1))
    .reduce((acc, e) => acc + Number(e.net_loss_usd), 0)
  const totalLoss24m = summary.by_type.reduce((a, t) => a + Number(t.net), 0)
  const eventCount24m = summary.by_type.reduce((a, t) => a + Number(t.n_events), 0)
  const redKris = kris.kris.filter(k => k.status === 'RED').length
  const amberKris = kris.kris.filter(k => k.status === 'AMBER').length
  const totalSMA = cap.by_business_line.reduce((a, b) => a + Number(b.sma_capital_usd), 0)
  const totalBIA = cap.by_business_line.reduce((a, b) => a + Number(b.bia_capital_usd), 0)

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Operational Risk</h1>
          <p className="text-sm text-slate-400 mt-0.5">
            <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-widest text-purple-300 bg-purple-500/10 border border-purple-500/40 px-2 py-0.5 rounded mr-2">Enterprise · Operational</span>
            Basel 7 Loss Events · KRIs · BIA & SMA Capital
          </p>
        </div>
        {loading && <LoadingPill />}
      </div>

      {/* KPI cards */}
      {loading ? <SkelCardGrid cols={4} count={4} /> : (
        <div className="grid grid-cols-4 gap-3">
          <KPICard label="Net Losses YTD" value={formatCurrency(totalLossYTD, true)} sub={`${loss.events.filter(e => new Date(String(e.event_date)) >= new Date(new Date().getFullYear(), 0, 1)).length} events`} color="text-amber-400" />
          <KPICard label="Loss Events (24m)" value={String(eventCount24m)} sub={`$${(totalLoss24m / 1e6).toFixed(1)}M total net`} color="text-white" />
          <KPICard label="KRI Status" value={`${redKris} 🔴  ${amberKris} 🟠`} sub={`of ${kris.kris.length} tracked KRIs`} color={redKris > 0 ? 'text-red-400' : 'text-amber-400'} />
          <KPICard label="Op Risk Capital (SMA)" value={formatCurrency(totalSMA, true)} sub={`BIA: ${formatCurrency(totalBIA, true)}`} color="text-blue-400" />
        </div>
      )}

      {/* AI Incident Triage — AI Functions + Vector Search */}
      <Panel title="AI Incident Triage · ai_classify + ai_extract + Vector Search">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <Sparkles className="w-3.5 h-3.5 text-databricks-red" />
              <span className="text-[10px] font-bold uppercase tracking-widest text-databricks-red">Paste an incident narrative</span>
            </div>
            <textarea
              data-tour="oprisk-triage-input"
              value={incidentText}
              onChange={(e) => setIncidentText(e.target.value)}
              placeholder="Paste a free-text loss event description — an incident report, an email, a Jira ticket. AI Functions classify it into Basel 7 + severity; Vector Search returns similar historical events."
              className="w-full h-44 px-3 py-2 text-[11px] bg-[#020817] border border-[#1E3A5F] rounded text-slate-200 placeholder:text-slate-600 font-mono resize-none focus:outline-none focus:border-databricks-red/50"
            />
            <div className="flex items-center gap-2 mt-2">
              <button
                data-tour="oprisk-triage-button"
                onClick={runTriage}
                disabled={!incidentText.trim() || triaging}
                className="text-[11px] font-semibold px-3 py-1.5 bg-databricks-red text-white rounded hover:bg-databricks-red/90 transition-colors disabled:opacity-50 disabled:cursor-not-allowed inline-flex items-center gap-1.5"
              >
                {triaging ? <><Loader2 className="w-3 h-3 animate-spin" /> Classifying…</> : <><Sparkles className="w-3 h-3" /> Run AI Triage</>}
              </button>
              <button
                onClick={() => setIncidentText(SAMPLE_INCIDENT)}
                className="text-[11px] text-slate-400 hover:text-slate-200"
              >
                Load sample incident
              </button>
            </div>
            <div className="text-[9px] text-slate-500 mt-3 leading-relaxed">
              <span className="font-bold">Under the hood</span>: 2× <code className="text-databricks-red font-mono">ai_classify()</code> + 1× <code className="text-databricks-red font-mono">ai_extract()</code> + 1× <code className="text-databricks-red font-mono">VECTOR_SEARCH()</code> over <code className="font-mono">op_loss_events_idx</code>. All native DBSQL — no microservice, no separate vector DB, no manual embedding pipeline. Foundation Models Serving + <code className="font-mono">databricks-gte-large-en</code>.
            </div>
          </div>

          <div className="space-y-3">
            {!triage && !triaging && (
              <div className="text-[11px] text-slate-500 italic h-44 flex items-center justify-center border border-dashed border-[#1E3A5F] rounded">
                Triage results will appear here
              </div>
            )}
            {triaging && (
              <div className="text-[11px] text-slate-400 h-44 flex items-center justify-center border border-[#1E3A5F] rounded gap-2">
                <Loader2 className="w-4 h-4 animate-spin text-databricks-red" /> AI Functions classifying + Vector Search retrieving…
              </div>
            )}
            {triage?.error && (
              <div className="text-[11px] text-red-300 p-3 bg-red-500/10 border border-red-500/40 rounded">{triage.error}</div>
            )}
            {triage && !triage.error && (
              <>
                <div className="bg-[#020817] border border-[#1E3A5F] rounded p-3 space-y-1.5">
                  <p className="text-[9px] font-bold uppercase tracking-widest text-databricks-red">Classification</p>
                  <ClassifyRow label="Basel 7 Type" value={triage.classification?.basel_event_type} />
                  <ClassifyRow label="Severity"      value={triage.classification?.severity} />
                  <ClassifyRow label="Status (likely)" value={triage.classification?.status_likely} />
                </div>
                <div className="bg-[#020817] border border-[#1E3A5F] rounded p-3">
                  <p className="text-[9px] font-bold uppercase tracking-widest text-databricks-red mb-1">ai_extract Fields</p>
                  <pre className="text-[10px] text-slate-300 font-mono whitespace-pre-wrap leading-snug">{triage.classification?.extracted ? JSON.stringify(safeParse(triage.classification.extracted), null, 2) : '—'}</pre>
                </div>
              </>
            )}
          </div>
        </div>

        {triage && !triage.error && triage.similar_events && triage.similar_events.length > 0 && (
          <div data-tour="oprisk-similar-events" className="mt-4 pt-4 border-t border-[#1E3A5F]">
            <p className="text-[10px] font-bold uppercase tracking-widest text-databricks-red mb-2 flex items-center gap-2">
              <Sparkles className="w-3 h-3" /> Similar historical events · Vector Search
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-[11px]">
                <thead>
                  <tr className="border-b border-[#1E3A5F] text-left text-slate-400 uppercase text-[9px] tracking-wider">
                    <th className="px-2 py-1.5">Score</th>
                    <th className="px-2 py-1.5">Event ID</th>
                    <th className="px-2 py-1.5">Date</th>
                    <th className="px-2 py-1.5">Business Line</th>
                    <th className="px-2 py-1.5">Basel Type</th>
                    <th className="px-2 py-1.5">Severity</th>
                    <th className="px-2 py-1.5 text-right">Net Loss</th>
                    <th className="px-2 py-1.5">Description</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#143460]">
                  {triage.similar_events.map((e: any) => (
                    <tr key={e.event_id} className="hover:bg-white/[0.02]">
                      <td className="px-2 py-1.5 font-mono text-emerald-400">{Number(e.search_score).toFixed(3)}</td>
                      <td className="px-2 py-1.5 font-mono text-[10px] text-slate-500">{e.event_id}</td>
                      <td className="px-2 py-1.5 text-slate-300 whitespace-nowrap">{String(e.event_date).slice(0, 10)}</td>
                      <td className="px-2 py-1.5 text-slate-200">{e.business_line}</td>
                      <td className="px-2 py-1.5 text-slate-300 text-[10px]">{e.basel_event_type}</td>
                      <td className="px-2 py-1.5 text-slate-300">{e.severity}</td>
                      <td className="px-2 py-1.5 text-right font-mono text-white font-semibold">{formatCurrency(Number(e.net_loss_usd), true)}</td>
                      <td className="px-2 py-1.5 text-slate-300 max-w-[400px] truncate" title={e.description}>{e.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Panel>

      {/* Loss by Basel 7 event type */}
      <Panel title="Loss Severity by Basel 7 Event Type (24-month)">
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={summary.by_type.map((t: any) => ({
            type: t.basel_event_type,
            net_m: Number(t.net) / 1e6,
            count: Number(t.n_events),
          }))} layout="vertical" margin={{ left: 200 }}>
            <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
            <XAxis type="number" tickFormatter={(v) => `$${v.toFixed(0)}M`} tick={{ fill: '#94a3b8', fontSize: 10 }} />
            <YAxis type="category" dataKey="type" tick={{ fill: '#cbd5e1', fontSize: 10 }} width={180} />
            <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any, name: any) => name === 'net_m' ? `$${Number(v).toFixed(2)}M` : v} />
            <Bar dataKey="net_m" name="Net Loss ($M)">
              {summary.by_type.map((_, i) => (
                <Cell key={i} fill={['#EF4444', '#F59E0B', '#8B5CF6', '#3B82F6', '#10B981', '#EC4899', '#64748B'][i % 7]} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </Panel>

      <div className="grid grid-cols-2 gap-4">
        {/* KRI Status */}
        <Panel title="Key Risk Indicators">
          <div className="space-y-2 max-h-[420px] overflow-y-auto">
            {kris.kris.map((k: any) => (
              <div key={k.kri_id} className={`flex items-center justify-between px-3 py-2 border rounded ${STATUS_BG[k.status]}`}>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className={`text-[10px] font-bold uppercase tracking-wider ${STATUS_COLOR[k.status]}`}>{k.status}</span>
                    <span className="text-[11px] text-white font-medium truncate">{k.kri_name}</span>
                  </div>
                  <p className="text-[9px] text-slate-400 mt-0.5">{k.business_line} · {k.kri_category}</p>
                </div>
                <div className="text-right ml-3">
                  <p className={`text-[13px] font-mono font-semibold ${STATUS_COLOR[k.status]}`}>
                    {k.unit === 'USD' ? formatCurrency(Number(k.current_value), true) : `${k.current_value}${k.unit === 'percent' ? '%' : ''}`}
                  </p>
                  <p className="text-[9px] text-slate-500">
                    amber {k.threshold_amber} · red {k.threshold_red}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </Panel>

        {/* Op risk capital */}
        <Panel title="Op Risk Capital by Business Line">
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={cap.by_business_line.map((b: any) => ({
              bl: b.business_line,
              bia: Number(b.bia_capital_usd) / 1e6,
              sma: Number(b.sma_capital_usd) / 1e6,
            }))}>
              <CartesianGrid stroke="#1E3A5F" strokeDasharray="2 4" />
              <XAxis dataKey="bl" tick={{ fill: '#94a3b8', fontSize: 9 }} angle={-20} textAnchor="end" height={70} />
              <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => `$${v.toFixed(0)}M`} />
              <Tooltip contentStyle={{ background: '#0B1220', border: '1px solid #1E3A5F', color: '#fff' }} formatter={(v: any) => `$${Number(v).toFixed(1)}M`} />
              <Legend wrapperStyle={{ fontSize: 10, color: '#94a3b8' }} />
              <Bar dataKey="bia" fill="#3B82F6" name="BIA Capital" />
              <Bar dataKey="sma" fill="#F59E0B" name="SMA Capital" />
            </BarChart>
          </ResponsiveContainer>
          <p className="text-[10px] text-slate-500 mt-1 px-2">BIA = 15% × 3-yr avg Business Indicator. SMA = BIC × ILM (Internal Loss Multiplier).</p>
        </Panel>
      </div>

      {/* Loss event log */}
      <Panel title="Recent Loss Events">
        <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
          <table className="w-full text-[11px]">
            <thead className="sticky top-0 bg-[#0B1220]">
              <tr className="border-b border-[#1E3A5F] text-left text-slate-400 uppercase text-[9px] tracking-wider">
                <th className="px-2 py-2">Date</th>
                <th className="px-2 py-2">Event ID</th>
                <th className="px-2 py-2">Business Line</th>
                <th className="px-2 py-2">Basel Type</th>
                <th className="px-2 py-2">Description</th>
                <th className="px-2 py-2 text-right">Net Loss</th>
                <th className="px-2 py-2">Severity</th>
                <th className="px-2 py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#143460]">
              {loss.events.slice(0, 25).map((e: any) => (
                <tr key={e.event_id} className="hover:bg-white/[0.02]">
                  <td className="px-2 py-1.5 text-slate-300 whitespace-nowrap">{String(e.event_date).slice(0, 10)}</td>
                  <td className="px-2 py-1.5 font-mono text-[10px] text-slate-500">{e.event_id}</td>
                  <td className="px-2 py-1.5 text-slate-200">{e.business_line}</td>
                  <td className="px-2 py-1.5 text-slate-300 text-[10px]">{e.basel_event_type}</td>
                  <td className="px-2 py-1.5 text-slate-200 max-w-[280px] truncate" title={e.description}>{e.description}</td>
                  <td className="px-2 py-1.5 text-right font-mono text-white font-semibold">{formatCurrency(Number(e.net_loss_usd), true)}</td>
                  <td className="px-2 py-1.5">
                    <span className={`text-[9px] font-bold uppercase px-1.5 py-0.5 rounded border ${
                      e.severity === 'Catastrophic' ? 'bg-red-500/10 text-red-300 border-red-500/40' :
                      e.severity === 'Major' ? 'bg-amber-500/10 text-amber-300 border-amber-500/40' :
                      e.severity === 'Significant' ? 'bg-orange-500/10 text-orange-300 border-orange-500/40' :
                      'bg-slate-500/10 text-slate-300 border-slate-500/40'
                    }`}>{e.severity}</span>
                  </td>
                  <td className="px-2 py-1.5 text-[10px] text-slate-300">{e.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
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

function ClassifyRow({ label, value }: { label: string; value: any }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <span className="text-[10px] text-slate-400 uppercase tracking-wider">{label}</span>
      <span className="text-[12px] text-white font-semibold font-mono">{value || '—'}</span>
    </div>
  )
}

function safeParse(s: any): any {
  if (s == null) return null
  if (typeof s === 'object') return s
  try { return JSON.parse(String(s)) } catch { return String(s) }
}
