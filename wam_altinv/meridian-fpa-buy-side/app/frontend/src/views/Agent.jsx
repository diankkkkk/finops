import React, { useState, useEffect } from 'react'
import { Card, Pill, GlassBox, Loading, ErrorBox } from '../components/ui.jsx'
import { fetchJson, usd, bps } from '../lib/api.js'
import { invalidate } from '../lib/useData.js'

// Where the agent already works across the app — deep-links to the live proof (not a brochure).
const AGENT_MAP = [
  { tab: 'reforecast', title: 'Forecasts itself', body: 'ai_forecast() reforecasts every metric and flags drift — see it live in Forecast & Scenarios.' },
  { tab: 'reforecast', title: 'Stress-tests & drafts the board brief', body: 'Runs Base/Downside/Upside and writes the board narrative — in the Firm Scenarios mode.' },
  { tab: 'pnl', title: 'Explains & proposes on the P&L', body: 'Every P&L line expands to why it moved plus AI levers to improve it — in Financials.' },
  { tab: 'investorday', title: 'Prepares Investor Day', body: 'A supervisor agent assembles the whole board package on governed data — in Investor Day Studio.' },
]

export default function Agent({ onNavigate, user = { name: 'Dana Ruiz' } }) {
  const [actions, setActions] = useState(null)
  const [sql, setSql] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(null)
  const [rationale, setRationale] = useState({})
  const [open, setOpen] = useState(null)
  const [detail, setDetail] = useState({})
  const [log, setLog] = useState(null)

  async function load() {
    try {
      const r = await fetchJson('/api/agent/actions')
      setActions(r.rows); setSql(r.sql)
      fetchJson('/api/agent/decision-log').then((d) => setLog(d.rows)).catch(() => setLog([]))
    } catch (e) { setError(e.message) }
  }
  useEffect(() => { load() }, [])

  function toggleDetail(id) {
    if (open === id) { setOpen(null); return }
    setOpen(id)
    if (!detail[id]) {
      fetchJson(`/api/agent/actions/${id}/detail`).then((r) => setDetail((d) => ({ ...d, [id]: r.rows })))
        .catch(() => setDetail((d) => ({ ...d, [id]: [] })))
    }
  }

  async function decide(id, status) {
    setBusy(id)
    try {
      const res = await fetch(`/api/agent/actions/${id}/decision`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status, reviewer: user.name, rationale: rationale[id] || '' }),
      })
      if (!res.ok) {
        let d; try { d = (await res.json()).detail } catch { d = res.statusText }
        throw new Error(typeof d === 'string' ? d : JSON.stringify(d))
      }
      invalidate()  // write-back changed governed data — drop any stale cached reads
      // small delay so the governed UPDATE is visible to the follow-up SELECT (read-after-write)
      await new Promise((r) => setTimeout(r, 1800))
      await load()
    } catch (e) { setError(e.message) } finally { setBusy(null) }
  }

  const totalApprovedBps = (actions || []).filter((a) => a.status === 'approved')
    .reduce((s, a) => s + Number(a.bps_impact || 0), 0)

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-base font-semibold text-ink">Autonomous Finance</h2>
        <p className="text-xs text-ink-500 mt-0.5">The agent proposes across the office of the CFO; you review and approve. Every decision is a governed, attributable write-back — you stay in command.</p>
      </div>

      {/* Where the agent already works — deep-links to the live proof, not a brochure */}
      <Card title="Where the agent works across the app"
            subtitle="The autonomy you've seen in each tab — one agent, on one governed copy of the data">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
          {AGENT_MAP.map((c) => (
            <button key={c.title} onClick={() => onNavigate?.(c.tab)}
                    className="text-left rounded-ctl border border-hair p-3 hover:border-brand-200 hover:shadow-md transition-all group">
              <div className="text-sm font-semibold text-ink">{c.title}</div>
              <p className="text-[11px] text-ink-500 mt-1 leading-relaxed">{c.body}</p>
              <div className="text-[11px] text-brand-600 font-medium mt-2 opacity-0 group-hover:opacity-100 transition-opacity">Open →</div>
            </button>
          ))}
        </div>
      </Card>

      <div data-tour="agent-queue"><Card title="Agent proposals — review queue"
            subtitle="AI proposes, human decides · approvals write back to a governed Unity Catalog table"
            description="The FP&A agent's queue of proposed cost actions — each with its estimated bps impact and the evidence behind it. Nothing happens automatically: a human approves or rejects with a rationale, and every decision writes back to a governed table with reviewer and timestamp. The agent proposes; the CFO decides."
            right={
              <div className="text-right">
                <div className="eyebrow">Approved impact</div>
                <div className="num text-lg font-bold text-pos">−{totalApprovedBps.toFixed(1)} bps</div>
              </div>
            }>
        {error && <ErrorBox error={error} />}
        {!actions ? <Loading label="Loading agent proposals…" /> : (
          <div className="space-y-3">
            {actions.map((a) => (
              <div key={a.action_id} className={`border rounded-ctl p-3 ${a.status === 'approved' ? 'border-pos/40 bg-pos/5' : a.status === 'rejected' ? 'border-neg/30 bg-neg/5' : 'border-hair'}`}>
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-ink">{a.title}</span>
                      <Pill kind={a.spend_class === 'Capital allocation' ? 'pos' : a.spend_class === 'Vendor contracts' ? 'warn' : 'neg'}>{a.spend_class}</Pill>
                    </div>
                    <p className="text-xs text-ink-600 mt-1 leading-relaxed">{a.description}</p>
                    <div className="flex items-center gap-3 mt-1">
                      <button className="text-[11px] text-brand-800 hover:underline" onClick={() => toggleDetail(a.action_id)}>
                        {open === a.action_id ? '▾ Hide breakdown' : '▸ What exactly am I approving?'}
                      </button>
                      <span className="text-[11px] text-ink-400 num truncate">Evidence: {a.evidence_sql?.slice(0, 70)}…</span>
                    </div>
                    {open === a.action_id && (
                      <div className="mt-2 border border-hair rounded-ctl divide-y divide-hair bg-canvas">
                        {!detail[a.action_id] ? <div className="text-[11px] text-ink-400 px-2.5 py-2">Loading breakdown…</div>
                         : detail[a.action_id].length === 0 ? <div className="text-[11px] text-ink-400 px-2.5 py-2">No line items.</div>
                         : detail[a.action_id].map((d, i) => (
                          <div key={i} className="flex items-start justify-between px-2.5 py-1.5">
                            <div className="pr-2">
                              <div className="text-[11px] text-ink font-medium">{d.item}
                                <span className={`ml-2 pill ${d.kind === 'saving' ? 'pill-pos' : d.kind === 'one_time_cost' ? 'pill-neg' : 'pill-warn'}`}>{d.kind.replace('_',' ')}</span>
                              </div>
                              <div className="text-[10px] text-ink-400">{d.note}</div>
                            </div>
                            <div className={`num text-[11px] font-semibold shrink-0 ${Number(d.amount_usd) >= 0 ? 'text-pos' : 'text-neg'}`}>
                              {Number(d.amount_usd) === 0 ? '—' : `${Number(d.amount_usd) > 0 ? '+' : '−'}${usd(Math.abs(d.amount_usd), { compact: true })}`}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                    {a.status !== 'proposed' && (
                      <p className="text-[11px] mt-1 num text-ink-500">
                        {a.status === 'approved' ? '✓ Approved' : '✕ Rejected'} by {a.reviewer}
                        {a.rationale ? ` — "${a.rationale}"` : ''} {a.decided_at ? `· ${String(a.decided_at).slice(0, 16)}` : ''}
                      </p>
                    )}
                  </div>
                  <div className="text-right shrink-0 w-44">
                    {Number(a.bps_impact) > 0 && <div className="num text-lg font-bold text-pos">−{Number(a.bps_impact).toFixed(1)} bps</div>}
                    {Number(a.annual_savings_usd) > 0 && <div className="num text-[11px] text-ink-500">{usd(a.annual_savings_usd, { compact: true })}/yr</div>}
                    {a.status === 'proposed' ? (
                      <div className="mt-2 space-y-1">
                        <input value={rationale[a.action_id] || ''} onChange={(e) => setRationale({ ...rationale, [a.action_id]: e.target.value })}
                               placeholder="rationale (optional)" className="w-full border border-hair rounded-ctl px-2 py-1 text-[11px]" />
                        <div className="flex gap-1 justify-end">
                          <button className="btn-primary" disabled={busy === a.action_id} onClick={() => decide(a.action_id, 'approved')}>Approve</button>
                          <button className="btn-chip" disabled={busy === a.action_id} onClick={() => decide(a.action_id, 'rejected')}>Reject</button>
                        </div>
                      </div>
                    ) : (
                      <button className="btn-chip mt-2" disabled={busy === a.action_id} onClick={() => decide(a.action_id, 'proposed')}>Undo</button>
                    )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
        <GlassBox sql={sql} note="Approve/Reject issues a governed UPDATE to fact_agent_action — a real human-in-the-loop write-back, auditable in Unity Catalog." />
      </Card></div>

      {/* Governed decision log — the audit trail / segregation-of-duties proof */}
      <Card title="Decision log — governed audit trail"
            subtitle="Every agent proposal a human has decided, with reviewer and timestamp · segregation of duties"
            description="The permanent, governed record of who decided what and when. This is the SOX-audit trust story: the agent can propose but never approve its own recommendation — a person does, and it's logged.">
        {log === null ? <Loading label="Loading decision log…" />
         : log.length === 0 ? (
          <p className="text-sm text-ink-400 py-3">No decisions yet — approve or reject a proposal above and it appears here, attributed to you with a timestamp.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs whitespace-nowrap">
              <thead><tr className="text-left">
                {['Decision', 'Proposal', 'Reviewer', 'Rationale', 'Impact', 'Decided'].map((h) => (
                  <th key={h} className="eyebrow py-2 pr-4">{h}</th>
                ))}
              </tr></thead>
              <tbody>
                {log.map((d, i) => (
                  <tr key={i} className="border-t border-hair">
                    <td className="py-2 pr-4"><Pill kind={d.status === 'approved' ? 'pos' : 'neg'}>{d.status}</Pill></td>
                    <td className="py-2 pr-4 text-ink">{d.title}</td>
                    <td className="py-2 pr-4 text-ink-700">{d.reviewer}</td>
                    <td className="py-2 pr-4 text-ink-500 max-w-[280px] truncate whitespace-normal">{d.rationale || '—'}</td>
                    <td className="py-2 pr-4 num text-pos">{Number(d.bps_impact) > 0 ? `−${Number(d.bps_impact).toFixed(1)} bps` : '—'}</td>
                    <td className="py-2 pr-4 num text-ink-400">{d.decided_at ? String(d.decided_at).slice(0, 16) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
