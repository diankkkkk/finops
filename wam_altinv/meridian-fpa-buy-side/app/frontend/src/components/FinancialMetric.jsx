import React, { useState } from 'react'
import { LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts'
import { Loading, ErrorBox } from './ui.jsx'

// Shared clickable KPI tile + detail modal for the Financials statements (Balance Sheet /
// Cash Flow), matching the P&L hero-tile pattern: accent bar, big value, delta; click opens
// a drawer with a monthly fluctuation chart + an "Ask about this metric" grounded chat.

export function FinancialTile({ tile, onClick }) {
  const badge = tile.deltaKind === 'pos' ? 'text-pos bg-pos/10' : tile.deltaKind === 'neg' ? 'text-neg bg-neg/10' : 'text-ink-500 bg-canvas'
  const arrow = tile.deltaKind === 'pos' ? '▲' : tile.deltaKind === 'neg' ? '▼' : ''
  return (
    <button onClick={onClick}
            className="card p-4 relative overflow-hidden text-left hover:shadow-md hover:border-brand-200 transition-all group">
      <div className="absolute top-0 left-0 h-full w-1" style={{ background: tile.accent }} />
      <div className="flex items-center justify-between">
        <span className="eyebrow">{tile.label}</span>
        <span className="text-ink-300 group-hover:text-brand-500 transition-colors text-xs">↗</span>
      </div>
      <div className="num text-[26px] font-bold text-ink mt-2 leading-none">{tile.value}</div>
      <div className="flex items-center justify-between mt-2">
        <span className="text-[11px] text-ink-400">{tile.sub}</span>
        {tile.deltaText && <span className={`num text-[10px] font-semibold rounded-full px-1.5 py-0.5 ${badge}`}>{arrow} {tile.deltaText}</span>}
      </div>
    </button>
  )
}

export function FinancialModal({ tile, onClose }) {
  const [msgs, setMsgs] = useState([])
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const scrollRef = React.useRef(null)

  React.useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  React.useEffect(() => { scrollRef.current?.scrollTo(0, scrollRef.current.scrollHeight) }, [msgs, busy])

  async function ask(question) {
    const question2 = (question ?? q).trim()
    if (!question2 || busy) return
    setQ(''); setMsgs((m) => [...m, { role: 'user', text: question2 }]); setBusy(true)
    try {
      const res = await fetch('/api/home/metric-chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ metric: tile.label, context: tile.context, question: question2 }),
      })
      if (!res.ok) { let d; try { d = (await res.json()).detail } catch { d = res.statusText }
        throw new Error(typeof d === 'string' ? d : JSON.stringify(d)) }
      const data = await res.json()
      setMsgs((m) => [...m, { role: 'ai', text: data.rows?.[0]?.answer || '(no answer)' }])
    } catch (e) { setMsgs((m) => [...m, { role: 'ai', text: `Sorry — ${e.message}` }]) }
    finally { setBusy(false) }
  }

  const fmtY = (v) => `$${v}M`
  const cols = tile.breakdown?.cols || []

  return (
    <div className="fixed inset-0 z-50 flex items-stretch justify-end bg-ink/30 backdrop-blur-sm" onClick={onClose}>
      <div className="bg-surface w-full max-w-5xl h-full shadow-2xl flex flex-col animate-[slideIn_.2s_ease]" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between px-6 py-4 border-b border-hair shrink-0">
          <div className="flex items-baseline gap-3">
            <h2 className="text-lg font-bold text-ink">{tile.label}</h2>
            <div className="num text-2xl font-bold text-ink">{tile.value}</div>
            {tile.deltaText && (
              <span className={`num text-xs font-semibold ${tile.deltaKind === 'pos' ? 'text-pos' : tile.deltaKind === 'neg' ? 'text-neg' : 'text-ink-400'}`}>
                {tile.deltaKind === 'pos' ? '▲' : tile.deltaKind === 'neg' ? '▼' : ''} {tile.deltaText}
              </span>
            )}
          </div>
          <button onClick={onClose} className="text-ink-400 hover:text-ink text-xl leading-none">✕</button>
        </div>

        <div className="flex-1 grid grid-cols-1 lg:grid-cols-2 min-h-0">
          {/* left: monthly chart + breakdown */}
          <div className="p-6 overflow-y-auto border-r border-hair space-y-5">
            <div>
              <div className="eyebrow mb-2">How it moved · monthly, H1 2026</div>
              <ResponsiveContainer width="100%" height={180}>
                {tile.chartKind === 'bar' ? (
                  <BarChart data={tile.chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#F3F4F6" vertical={false} />
                    <XAxis dataKey="m" tick={{ fontSize: 10, fill: '#9CA3AF' }} />
                    <YAxis tick={{ fontSize: 10, fill: '#9CA3AF' }} width={44} tickFormatter={fmtY} />
                    <Tooltip formatter={(v) => `$${Number(v).toFixed(1)}M`} />
                    <Bar dataKey="v" fill={tile.accent} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                ) : (
                  <LineChart data={tile.chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#F3F4F6" vertical={false} />
                    <XAxis dataKey="m" tick={{ fontSize: 10, fill: '#9CA3AF' }} />
                    <YAxis tick={{ fontSize: 10, fill: '#9CA3AF' }} width={44} domain={['auto', 'auto']} tickFormatter={fmtY} />
                    <Tooltip formatter={(v) => `$${Number(v).toFixed(1)}M`} />
                    <Line type="monotone" dataKey="v" stroke={tile.accent} strokeWidth={2} dot={{ r: 2.5 }} isAnimationActive={false} />
                  </LineChart>
                )}
              </ResponsiveContainer>
            </div>

            {tile.breakdown && (
              <div>
                <div className="eyebrow mb-2">{tile.breakdown.title}</div>
                <div className="border border-hair rounded-ctl overflow-hidden">
                  <table className="w-full text-xs">
                    <thead className="bg-canvas"><tr>
                      {cols.map((c, i) => <th key={c} className={`eyebrow py-1.5 px-2.5 ${i === 0 ? 'text-left' : 'text-right'}`}>{c}</th>)}
                    </tr></thead>
                    <tbody>
                      {tile.breakdown.rows.map((r, i) => (
                        <tr key={i} className="border-t border-hair">
                          {r.map((cell, j) => <td key={j} className={`py-1.5 px-2.5 ${j === 0 ? 'text-ink' : 'text-right num text-ink-700'}`}>{cell}</td>)}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

          {/* right: Ask about this metric */}
          <div className="flex flex-col min-h-0">
            <div className="px-6 py-3 border-b border-hair shrink-0">
              <div className="flex items-center gap-1.5 text-brand-800 font-semibold text-sm">
                <span className="text-brand-500">✦</span> Ask about this metric
              </div>
            </div>
            <div ref={scrollRef} className="flex-1 overflow-y-auto px-6 py-4 space-y-3">
              {msgs.length === 0 && (
                <button onClick={() => ask(tile.suggest)}
                        className="w-full text-left rounded-ctl border border-brand-200 bg-brand-50 px-3 py-2.5 text-sm text-brand-800 hover:bg-brand-100 transition-colors">
                  {tile.suggest}
                </button>
              )}
              {msgs.map((mm, i) => (
                <div key={i} className={`flex ${mm.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                  <div className={`max-w-[85%] rounded-ctl px-3 py-2 text-sm leading-relaxed ${
                    mm.role === 'user' ? 'bg-brand-100 text-brand-900' : 'bg-canvas text-ink-700 border border-hair'}`}>
                    {mm.text}
                  </div>
                </div>
              ))}
              {busy && <div className="flex justify-start"><div className="bg-canvas border border-hair rounded-ctl px-3 py-2 text-sm text-ink-400">Thinking…</div></div>}
            </div>
            <div className="px-6 py-3 border-t border-hair shrink-0 flex gap-2">
              <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && ask()}
                     placeholder="Ask a follow-up…"
                     className="flex-1 border border-hair rounded-ctl px-3 py-2 text-sm focus:outline-none focus:border-brand" />
              <button onClick={() => ask()} disabled={busy} className="btn-primary">Send</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

// Monthly statement table matching the P&L: line items × Jan–Jun + latest, section headers,
// subtotal rows. `rows` are the raw pivot rows; `structure` describes sections/subtotals.
const FIN_MONTHS = [['2026-01', 'Jan'], ['2026-02', 'Feb'], ['2026-03', 'Mar'],
                    ['2026-04', 'Apr'], ['2026-05', 'May'], ['2026-06', 'Jun']]
const fm$ = (v) => (v == null ? '—' : `${Number(v) < 0 ? '−' : ''}$${Math.abs(Number(v)).toFixed(0)}M`)

export function StatementTable({ rows, sections, subtotals = [], lastCol = 'latest', lastLabel = 'Latest' }) {
  // sections: [{ key, label }] filtering rows by row.section; subtotals: [{ after, label, calc }]
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm whitespace-nowrap">
        <thead><tr className="text-left">
          <th className="eyebrow py-2">Line item</th>
          {FIN_MONTHS.map(([, l]) => <th key={l} className="eyebrow py-2 text-right">{l}</th>)}
          <th className="eyebrow py-2 text-right">{lastLabel}</th>
        </tr></thead>
        <tbody>
          {sections.map((sec) => {
            const secRows = rows.filter((r) => r.section === sec.key)
            if (!secRows.length) return null
            const subs = subtotals.filter((s) => s.section === sec.key)
            return (
              <React.Fragment key={sec.key}>
                <tr><td colSpan={8} className="eyebrow pt-3 pb-1 text-brand-800">{sec.label}</td></tr>
                {secRows.map((r) => (
                  <tr key={r.line_item} className="border-t border-hair">
                    <td className="py-1.5 pl-3 text-ink">{r.line_item}</td>
                    {FIN_MONTHS.map(([k]) => <td key={k} className="py-1.5 text-right num text-ink-500">{fm$(r[k])}</td>)}
                    <td className="py-1.5 text-right num font-semibold text-ink">{fm$(r[lastCol])}</td>
                  </tr>
                ))}
                {subs.map((s) => (
                  <tr key={s.label} className="border-t-2 border-ink-200">
                    <td className="py-1.5 font-bold text-ink">{s.label}</td>
                    {FIN_MONTHS.map(([k]) => <td key={k} className="py-1.5 text-right num font-semibold text-ink">{fm$(s.calc(secRows, k))}</td>)}
                    <td className="py-1.5 text-right num font-bold text-ink">{fm$(s.calc(secRows, lastCol))}</td>
                  </tr>
                ))}
              </React.Fragment>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
