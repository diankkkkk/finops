import React, { useState, useEffect } from 'react'
import { Card, Pill, GlassBox, Loading, ErrorBox } from '../components/ui.jsx'
import { fetchJson, usd } from '../lib/api.js'

// Downstream impact map: which teams/lines an assumption affects (for the notification queue).
const IMPACT = {
  A02: ['Management fees', 'Net interest income', 'Expense ratio'],
  A03: ['Performance fees', 'Total revenue'],
  A05: ['Compensation', 'Operating margin'],
  A06: ['Compensation', 'Technology & data', 'Headcount'],
  A07: ['Technology & data', 'Expense ratio', 'Operating margin'],
  A12: ['Technology & data', 'Expense ratio'],
}

export default function Assumptions({ embedded = false, initialSelect = null }) {
  const [data, setData] = useState(null)
  const [sql, setSql] = useState(null)
  const [error, setError] = useState(null)
  const [sel, setSel] = useState(null)
  const [draft, setDraft] = useState({})
  const [busy, setBusy] = useState(false)
  const [detail, setDetail] = useState(null)
  const rowRefs = React.useRef({})   // assumption_id -> <tr> for scroll-into-view on deep-link

  async function load() {
    try { const r = await fetchJson('/api/assumptions'); setData(r.rows); setSql(r.sql) }
    catch (e) { setError(e.message) }
  }
  useEffect(() => { load() }, [])

  function selectRow(a) {
    setSel(a.assumption_id); setDraft({ value: a.value, comment: a.comment }); setDetail(null)
    fetchJson(`/api/assumptions/${a.assumption_id}/detail`).then((r) => setDetail(r.rows)).catch(() => setDetail([]))
  }

  // Deep-link: when opened from a P&L line's driver card, auto-select that assumption and
  // scroll its row into view. Re-runs whenever the requested id changes (a new line click).
  useEffect(() => {
    if (!initialSelect || !data) return
    const a = data.find((x) => x.assumption_id === initialSelect)
    if (!a) return
    selectRow(a)
    requestAnimationFrame(() => rowRefs.current[initialSelect]?.scrollIntoView({ behavior: 'smooth', block: 'center' }))
  }, [initialSelect, data])

  const cats = ['Revenue', 'Expenses', 'Headcount']
  const selected = data?.find((a) => a.assumption_id === sel)

  async function save() {
    setBusy(true)
    try {
      await fetch(`/api/assumptions/${sel}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ value: Number(draft.value), status: 'approved', comment: draft.comment }),
      })
      await new Promise((r) => setTimeout(r, 1500)); await load(); setSel(null)
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }

  const pending = (data || []).filter((a) => a.status !== 'approved').length

  return (
    <div className={embedded ? 'p-4' : 'space-y-5'}>
      {!embedded && (
        <div>
          <h2 className="text-base font-semibold text-ink">Assumption Workspace — the governed planning hub</h2>
          <p className="text-xs text-ink-500 mt-0.5">Every assumption that drives the plan lives in one place — with an owner, timestamp, approval, and audit trail. The CFO governs the forecast, doesn't assemble it.</p>
        </div>
      )}

      {error && <ErrorBox error={error} />}
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_360px] gap-5">
        <Card title="Planning assumptions" subtitle={`${(data||[]).length} assumptions · ${pending} pending approval`}
              description="The governed inputs that drive the whole forecast — growth rates, fee rates, headcount plans, cost assumptions. Every number in the P&L and scenarios traces back to these. Editing one here changes the forecast everywhere, with an approval trail."
              right={<span className="pill pill-warn">{pending} awaiting CFO sign-off</span>}>
          {!data ? <Loading /> : (
            <div className="space-y-4">
              {/* Column headers — one row, so the value/unit/owner/status columns are labeled. */}
              <table className="w-full text-sm table-fixed">
                <colgroup>
                  <col /><col className="w-[70px]" /><col className="w-[56px]" /><col className="w-[120px]" /><col className="w-[96px]" />
                </colgroup>
                <thead>
                  <tr>
                    <th className="eyebrow text-left py-1">Assumption</th>
                    <th className="eyebrow text-right py-1" colSpan={2}>Current value</th>
                    <th className="eyebrow text-right py-1">Owner</th>
                    <th className="eyebrow text-right py-1">Status</th>
                  </tr>
                </thead>
              </table>
              {cats.map((cat) => (
                <div key={cat}>
                  <div className="eyebrow text-brand-800 mb-1">{cat}</div>
                  <table className="w-full text-sm table-fixed">
                    <colgroup>
                      <col />
                      <col className="w-[70px]" />
                      <col className="w-[56px]" />
                      <col className="w-[120px]" />
                      <col className="w-[96px]" />
                    </colgroup>
                    <tbody>
                      {data.filter((a) => a.category === cat).map((a) => (
                        <tr key={a.assumption_id} ref={(el) => { rowRefs.current[a.assumption_id] = el }}
                            className={`border-t border-hair cursor-pointer hover:bg-canvas transition-colors ${sel === a.assumption_id ? 'bg-brand-50 ring-1 ring-brand/30' : ''}`}
                            onClick={() => selectRow(a)}>
                          <td className="py-1.5 text-ink truncate pr-2">{a.name}</td>
                          <td className="py-1.5 num text-right font-medium text-ink tabular-nums">{Number(a.value).toLocaleString()}</td>
                          <td className="py-1.5 text-ink-400 text-xs pl-1.5">{a.unit}</td>
                          <td className="py-1.5 text-right text-ink-500 text-xs truncate">{a.owner}</td>
                          <td className="py-1.5 text-right"><Pill kind={a.status === 'approved' ? 'pos' : 'warn'}>{a.status}</Pill></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          )}
          <GlassBox sql={sql} note="Versioned in Delta; access + change audit via Unity Catalog." />
        </Card>

        {/* Inline review + approve panel — shows EXACTLY what you're approving */}
        <Card title={selected ? 'Review & approve' : 'Select an assumption'} tipAlign="right"
              subtitle={selected ? `${selected.owner} · ${selected.business_line} · v${selected.version} · ${selected.last_updated}` : 'Click any row to see what it is and govern it'}
              description="Shows exactly what a given assumption means, where its value comes from, and what it affects — then lets an approver change or sign off on it. This is the human-in-the-loop control point before a number flows into the plan.">

          {!selected ? (
            <p className="text-sm text-ink-400 py-8 text-center">Select an assumption to see its definition, the exact components behind it, the quantified P&L impact, and route it for approval.</p>
          ) : (
            <div className="space-y-3">
              <div>
                <div className="text-sm font-semibold text-ink">{selected.name}</div>
                <div className="text-[11px] text-ink-500 mt-0.5">{selected.basis}</div>
              </div>

              {/* From -> To + quantified impact */}
              <div className="rounded-ctl border border-hair p-3 bg-canvas">
                <div className="flex items-center justify-between">
                  <div>
                    <div className="eyebrow">Change</div>
                    <div className="num text-sm">
                      <span className="text-ink-500">{Number(selected.prior_value).toLocaleString()}</span>
                      <span className="text-ink-400"> → </span>
                      <span className="font-bold text-ink">{Number(draft.value).toLocaleString()} {selected.unit}</span>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="eyebrow">Annual P&L impact</div>
                    <div className={`num text-sm font-bold ${Number(selected.impact_usd) > 0 ? 'text-neg' : Number(selected.impact_usd) < 0 ? 'text-pos' : 'text-ink-400'}`}>
                      {Number(selected.impact_usd) === 0 ? 'neutral' : `${Number(selected.impact_usd) > 0 ? '+' : '−'}${usd(Math.abs(selected.impact_usd), { compact: true })}`}
                    </div>
                    {Number(selected.impact_bps) !== 0 && (
                      <div className={`num text-[11px] ${Number(selected.impact_bps) > 0 ? 'text-neg' : 'text-pos'}`}>
                        {Number(selected.impact_bps) > 0 ? '+' : '−'}{Math.abs(Number(selected.impact_bps)).toFixed(1)} bps expense ratio
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {/* Component breakdown — WHAT the change is made of */}
              <div>
                <div className="eyebrow mb-1">What's in this change</div>
                {detail === null ? <div className="text-xs text-ink-400 py-2">Loading components…</div>
                 : detail.length === 0 ? <div className="text-xs text-ink-400 py-1">No sub-components — this is a top-level rate assumption.</div>
                 : (
                  <div className="border border-hair rounded-ctl divide-y divide-hair">
                    {detail.map((d, i) => (
                      <div key={i} className="flex items-start justify-between px-2.5 py-1.5">
                        <div className="pr-2">
                          <div className="text-xs text-ink font-medium">{d.component}</div>
                          <div className="text-[11px] text-ink-400">{d.driver} — {d.note}</div>
                        </div>
                        <div className={`num text-xs font-semibold shrink-0 ${Number(d.delta_usd) > 0 ? 'text-neg' : 'text-pos'}`}>
                          {Number(d.delta_usd) > 0 ? '+' : '−'}{usd(Math.abs(d.delta_usd), { compact: true })}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <label className="eyebrow">Override value ({selected.unit})</label>
                <input type="number" value={draft.value} onChange={(e) => setDraft({ ...draft, value: e.target.value })}
                       className="w-full border border-hair rounded-ctl px-3 py-2 text-sm num mt-1 focus:outline-none focus:border-brand" />
              </div>
              <div>
                <label className="eyebrow">Approval note</label>
                <textarea value={draft.comment} onChange={(e) => setDraft({ ...draft, comment: e.target.value })}
                          rows={2} className="w-full border border-hair rounded-ctl px-3 py-2 text-xs mt-1 focus:outline-none focus:border-brand" />
              </div>
              <div className="border-t border-hair pt-2">
                <div className="eyebrow mb-1">Downstream — recomputed on approve</div>
                <div className="flex flex-wrap gap-1">
                  {(IMPACT[selected.assumption_id] || ['Operating margin']).map((t) => (
                    <span key={t} className="pill pill-warn">{t}</span>
                  ))}
                </div>
              </div>
              <div className="flex gap-2 pt-1">
                <button className="btn-primary flex-1" disabled={busy} onClick={save}>Approve & lock</button>
                <button className="btn-chip" disabled={busy} onClick={() => setSel(null)}>Cancel</button>
              </div>
              <p className="text-[11px] text-ink-400">Writes back to the governed assumption table (version bumps, audit trail); affected teams are notified.</p>
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}
