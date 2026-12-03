import React, { useState, useEffect } from 'react'
import { Card, Loading, ErrorBox } from '../components/ui.jsx'
import { useData, loadCached } from '../lib/useData.js'
import { fetchJson, bps } from '../lib/api.js'

// The expense-ratio through-cycle target the whole app anchors on.
const TARGET_BPS = 48

// ---- Financial Health Score --------------------------------------------------------------
// A transparent composite (0-100) rolled up from four governed pillars. Each pillar is scored
// 0-100 against a sensible band, then weighted. Nothing is hidden — the pillar bars show
// exactly what drives the grade, and every input is a real number from the P&L.
function scorePillars(m) {
  if (!m) return null
  const clamp = (x) => Math.max(0, Math.min(100, x))
  // Profitability: operating margin vs plan (100 = at/above plan, scaled down as it lags).
  const margin = Number(m.margin_pct), marginPlan = Number(m.margin_plan_pct)
  const profitability = clamp(100 - (marginPlan - margin) * 6)
  // Cost efficiency: expense ratio vs the through-cycle target (48 bps = 100; worse = lower).
  const er = Number(m.er_q2)
  const costEff = clamp(100 - (er - TARGET_BPS) * 4)
  // Growth: annualized organic net flows (>= +5% = 100; 0% ≈ 55; negative penalized).
  const org = Number(m.organic_growth_pct)
  const growth = clamp(55 + org * 9)
  // Forecast discipline: how close revenue is running to plan (at plan = 100).
  const revGapPct = (Number(m.rev_plan_ytd) - Number(m.rev_ytd)) / Number(m.rev_plan_ytd) * 100
  const discipline = clamp(100 - revGapPct * 4)
  const pillars = [
    { key: 'Profitability', score: profitability, weight: 35,
      detail: `Operating margin ${margin.toFixed(1)}% vs plan ${marginPlan.toFixed(1)}%` },
    { key: 'Cost efficiency', score: costEff, weight: 30,
      detail: `Expense ratio ${er.toFixed(1)} bps vs ${TARGET_BPS} bps target` },
    { key: 'Growth', score: growth, weight: 20,
      detail: `Organic net flows ${org >= 0 ? '+' : ''}${org.toFixed(1)}% annualized` },
    { key: 'Forecast discipline', score: discipline, weight: 15,
      detail: `Revenue $${Number(m.rev_ytd).toFixed(0)}M vs plan $${Number(m.rev_plan_ytd).toFixed(0)}M YTD` },
  ]
  const total = Math.round(pillars.reduce((s, p) => s + p.score * p.weight / 100, 0))
  return { pillars, total }
}

const gradeFor = (s) => s >= 90 ? 'A' : s >= 85 ? 'A−' : s >= 80 ? 'B+' : s >= 75 ? 'B'
  : s >= 70 ? 'B−' : s >= 65 ? 'C+' : s >= 60 ? 'C' : s >= 50 ? 'C−' : 'D'
// Health palette (hex so it works in SVG + inline styles).
const HEX = { pos: '#16A34A', warn: '#D97706', neg: '#DC2626' }
const bandHex = (s) => s >= 75 ? HEX.pos : s >= 60 ? HEX.warn : HEX.neg
const labelFor = (s) => s >= 75 ? 'Healthy' : s >= 60 ? 'Watch' : 'Needs attention'

// SVG donut gauge for the composite score.
function ScoreDonut({ score }) {
  const R = 46, C = 2 * Math.PI * R, color = bandHex(score)
  return (
    <div className="relative" style={{ width: 120, height: 120 }}>
      <svg width="120" height="120" viewBox="0 0 120 120" className="-rotate-90">
        <circle cx="60" cy="60" r={R} fill="none" stroke="#EEF0F3" strokeWidth="10" />
        <circle cx="60" cy="60" r={R} fill="none" stroke={color} strokeWidth="10" strokeLinecap="round"
                strokeDasharray={C} strokeDashoffset={C * (1 - score / 100)}
                style={{ transition: 'stroke-dashoffset .8s ease' }} />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <div className="num text-3xl font-bold leading-none" style={{ color }}>{score}</div>
        <div className="num text-sm font-bold leading-none mt-0.5" style={{ color }}>{gradeFor(score)}</div>
      </div>
    </div>
  )
}

// Tone → tile styling for the briefing highlights.
const TONE = {
  pos: { box: 'border-pos/30 bg-pos/5', text: 'text-pos' },
  neg: { box: 'border-neg/30 bg-neg/5', text: 'text-neg' },
  warn: { box: 'border-warn/30 bg-warn/5', text: 'text-warn' },
  neutral: { box: 'border-hair bg-canvas', text: 'text-ink' },
}

// Morning-digest category chips (replaces emoji — clean, on-brand).
const DIGEST_CAT = {
  variance: { tag: 'Variance', cls: 'text-neg bg-neg/10' },
  approval: { tag: 'Sign-off', cls: 'text-warn bg-warn/10' },
  agent: { tag: 'Agent', cls: 'text-brand-700 bg-brand-100' },
  investorday: { tag: 'Report', cls: 'text-tan bg-tan-100' },
}

// A polished KPI tile: accent bar + label + big number + a delta badge (vs plan / QoQ / target).
// Clicking opens the metric detail modal (breakdown + "Ask about this metric").
function KpiTile({ label, value, sub, deltaText, deltaKind, accent, onClick }) {
  const badge = deltaKind === 'pos' ? 'text-pos bg-pos/10' : deltaKind === 'neg' ? 'text-neg bg-neg/10' : 'text-ink-500 bg-canvas'
  const arrow = deltaKind === 'pos' ? '▲' : deltaKind === 'neg' ? '▼' : ''
  return (
    <button onClick={onClick}
            className="card p-4 relative overflow-hidden text-left hover:shadow-md hover:border-brand-200 transition-all group">
      <div className="absolute top-0 left-0 h-full w-1" style={{ background: accent }} />
      <div className="flex items-center justify-between">
        <span className="eyebrow">{label}</span>
        <span className="text-ink-300 group-hover:text-brand-500 transition-colors text-xs">↗</span>
      </div>
      <div className="num text-[26px] font-bold text-ink mt-2 leading-none">{value}</div>
      <div className="flex items-center justify-between mt-2">
        <span className="text-[11px] text-ink-400">{sub}</span>
        {deltaText && <span className={`num text-[10px] font-semibold rounded-full px-1.5 py-0.5 ${badge}`}>{arrow} {deltaText}</span>}
      </div>
    </button>
  )
}

// Build the six morning KPIs from the metrics row. Order = importance for a buy-side CFO:
// AUM (size), organic growth (are assets flowing), revenue, operating income, margin, efficiency.
function kpiTiles(r) {
  const erMove = Number(r.er_q2) - Number(r.er_q1)
  const org = Number(r.organic_growth_pct)
  const margin = Number(r.margin_pct), marginPlan = Number(r.margin_plan_pct)
  const opInc = Number(r.op_income_ytd)
  const opIncPlan = Number(r.rev_plan_ytd) - Number(r.exp_plan_ytd)
  const BRAND = '#7C3AED', TAN = '#8B6F47'
  return [
    { key: 'aum', label: 'Assets under mgmt', accent: TAN,
      value: `$${Number(r.avg_aum_b).toFixed(0)}B`, sub: 'average · Q2',
      blurb: 'Net asset value across all funds',
      context: `Average AUM in Q2 2026 was $${Number(r.avg_aum_b).toFixed(1)}B; organic net flows ran ${org.toFixed(1)}% annualized.`,
      suggest: 'Which funds and asset classes are driving AUM, and where are we losing assets?',
      detail: { title: 'AUM by fund', cols: [['fund_name', 'Fund'], ['strategy', 'Strategy'], ['aum_b', '$B', 1]] } },
    { key: 'organic_growth', label: 'Organic growth', accent: org >= 0 ? HEX.pos : HEX.neg,
      value: `${org >= 0 ? '+' : ''}${org.toFixed(1)}%`, sub: 'net flows · annualized',
      deltaText: org >= 0 ? 'inflows' : 'outflows', deltaKind: org >= 0 ? 'pos' : 'neg',
      blurb: 'Annualized net flows as a % of AUM',
      context: `Organic growth is ${org.toFixed(1)}% annualized (Q2 net flows ÷ AUM).`,
      suggest: 'Which asset classes are seeing outflows, and what would it take to get back to positive organic growth?',
      detail: { title: 'Net flows by asset class ($M, Q2)', cols: [['asset_class', 'Asset class'], ['net_flow_m', 'Net', 1], ['gross_in_m', 'Gross in', 1], ['gross_out_m', 'Gross out', 1]] } },
    { key: 'revenue', label: 'Revenue', accent: BRAND,
      value: `$${Number(r.rev_ytd).toFixed(0)}M`, sub: 'H1 YTD',
      deltaText: `$${Math.abs(Number(r.rev_ytd) - Number(r.rev_plan_ytd)).toFixed(0)}M vs plan`,
      deltaKind: Number(r.rev_ytd) >= Number(r.rev_plan_ytd) ? 'pos' : 'neg',
      blurb: 'Total revenue, H1 actual vs plan',
      context: `Revenue H1 $${Number(r.rev_ytd).toFixed(0)}M vs plan $${Number(r.rev_plan_ytd).toFixed(0)}M.`,
      suggest: 'What is driving the revenue gap to plan, and which line has the most recovery potential?',
      detail: { title: 'P&L — actual vs plan ($M, H1)', cols: [['line_item', 'Line'], ['actual_m', 'Actual', 1], ['plan_m', 'Plan', 1], ['var_m', 'Var', 1]] } },
    { key: 'op_income', label: 'Operating income', accent: BRAND,
      value: `$${opInc.toFixed(0)}M`, sub: 'H1 YTD',
      deltaText: `$${Math.abs(opInc - opIncPlan).toFixed(0)}M vs plan`,
      deltaKind: opInc >= opIncPlan ? 'pos' : 'neg',
      blurb: 'Revenue minus operating expense',
      context: `Operating income H1 $${opInc.toFixed(0)}M vs plan $${opIncPlan.toFixed(0)}M (revenue $${Number(r.rev_ytd).toFixed(0)}M less opex $${Number(r.exp_ytd).toFixed(0)}M).`,
      suggest: 'Is the operating-income miss a revenue problem or a cost problem?',
      detail: { title: 'P&L — actual vs plan ($M, H1)', cols: [['line_item', 'Line'], ['actual_m', 'Actual', 1], ['plan_m', 'Plan', 1], ['var_m', 'Var', 1]] } },
    { key: 'margin', label: 'Operating margin', accent: BRAND,
      value: `${margin.toFixed(1)}%`, sub: `plan ${marginPlan.toFixed(1)}%`,
      deltaText: `${(margin - marginPlan).toFixed(1)} pts`, deltaKind: margin >= marginPlan ? 'pos' : 'neg',
      blurb: 'Operating income as a % of revenue',
      context: `Operating margin H1 ${margin.toFixed(1)}% vs plan ${marginPlan.toFixed(1)}%.`,
      suggest: 'How does our margin compare to peers, and what closes the gap to plan?',
      detail: { title: 'P&L — actual vs plan ($M, H1)', cols: [['line_item', 'Line'], ['actual_m', 'Actual', 1], ['plan_m', 'Plan', 1], ['var_m', 'Var', 1]] } },
    { key: 'expense_ratio', label: 'Expense ratio', accent: TAN,
      value: bps(r.er_q2), sub: 'Q2 · annualized',
      deltaText: `${Math.abs(erMove).toFixed(1)} bps QoQ`, deltaKind: erMove > 0 ? 'neg' : 'pos',
      blurb: 'Annualized operating expense ÷ AUM',
      context: `Expense ratio Q2 ${Number(r.er_q2).toFixed(1)} bps vs Q1 ${Number(r.er_q1).toFixed(1)} bps (${erMove >= 0 ? '+' : ''}${erMove.toFixed(1)} bps QoQ); through-cycle target ${TARGET_BPS} bps; ~30 bps peer median.`,
      suggest: 'Why did the expense ratio move this quarter, and which levers close the gap to the 48 bps target?',
      detail: { title: 'Operating expense by category ($M)', cols: [['cost_category', 'Category'], ['q1_m', 'Q1', 1], ['q2_m', 'Q2', 1]] } },
  ]
}

// Metric detail modal: left = the number + a governed breakdown table; right = a grounded
// "Ask about this metric" chat (ai_query, scoped to this metric's live context).
function MetricModal({ tile, onClose }) {
  const det = useData(`/api/home/metric/${tile.key}`)
  const [msgs, setMsgs] = useState([])   // {role:'user'|'ai', text}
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
    } catch (e) {
      setMsgs((m) => [...m, { role: 'ai', text: `Sorry — ${e.message}` }])
    } finally { setBusy(false) }
  }

  const rows = det.data || []
  const cols = tile.detail.cols

  return (
    <div className="fixed inset-0 z-50 flex items-stretch justify-end bg-ink/30 backdrop-blur-sm" onClick={onClose}>
      <div className="bg-surface w-full max-w-4xl h-full shadow-2xl flex flex-col animate-[slideIn_.2s_ease]" onClick={(e) => e.stopPropagation()}>
        {/* header */}
        <div className="flex items-start justify-between px-6 py-4 border-b border-hair shrink-0">
          <div>
            <h2 className="text-lg font-bold text-ink">{tile.label}</h2>
            <p className="text-xs text-ink-500 mt-0.5">{tile.blurb}</p>
          </div>
          <button onClick={onClose} className="text-ink-400 hover:text-ink text-xl leading-none">✕</button>
        </div>

        <div className="flex-1 grid grid-cols-1 lg:grid-cols-2 min-h-0">
          {/* left: number + breakdown */}
          <div className="p-6 overflow-y-auto border-r border-hair">
            <div className="flex items-baseline gap-3">
              <div className="num text-4xl font-bold text-ink">{tile.value}</div>
              {tile.deltaText && (
                <span className={`num text-xs font-semibold ${tile.deltaKind === 'pos' ? 'text-pos' : tile.deltaKind === 'neg' ? 'text-neg' : 'text-ink-400'}`}>
                  {tile.deltaKind === 'pos' ? '▲' : tile.deltaKind === 'neg' ? '▼' : ''} {tile.deltaText}
                </span>
              )}
            </div>
            <div className="text-xs text-ink-400 mt-1">{tile.sub}</div>

            <div className="eyebrow mt-5 mb-2">{tile.detail.title}</div>
            {det.loading ? <Loading /> : det.error ? <ErrorBox error={det.error} /> : (
              <div className="border border-hair rounded-ctl overflow-hidden">
                <table className="w-full text-xs">
                  <thead className="bg-canvas">
                    <tr>{cols.map(([, lbl], i) => <th key={lbl} className={`eyebrow py-1.5 px-2.5 ${i === 0 ? 'text-left' : 'text-right'}`}>{lbl}</th>)}</tr>
                  </thead>
                  <tbody>
                    {rows.map((rrow, i) => (
                      <tr key={i} className="border-t border-hair">
                        {cols.map(([c, lbl, dp], j) => {
                          const numeric = dp != null
                          const unit = lbl === '$B' ? 'B' : 'M'   // AUM detail is in $B; everything else $M
                          return (
                            <td key={c} className={`py-1.5 px-2.5 ${numeric ? 'text-right num text-ink-600' : 'text-ink'}`}>
                              {numeric ? (rrow[c] == null ? '—' : `$${Number(rrow[c]).toFixed(dp)}${unit}`) : rrow[c]}
                            </td>
                          )
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* right: ask about this metric */}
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

// Financial Health Score detail modal — shows exactly how the composite is computed (the
// transparent pillar math), plus an "Ask about this score" grounded chat.
function ScoreModal({ health, onClose }) {
  const [msgs, setMsgs] = useState([])
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const scrollRef = React.useRef(null)

  // Context handed to the grounded chat: the score, grade, and every pillar's weight/score/detail.
  const context = `Financial Health Score is ${health.total}/100 (grade ${gradeFor(health.total)}, `
    + `status "${labelFor(health.total)}"). It is a weighted composite of four pillars: `
    + health.pillars.map((p) => `${p.key} scored ${Math.round(p.score)}/100 at ${p.weight}% weight (${p.detail})`).join('; ')
    + `. Score = sum of each pillar score times its weight.`
  const suggest = 'What is dragging the score down the most, and what would move it back to healthy?'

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
        body: JSON.stringify({ metric: 'Financial Health Score', context, question: question2 }),
      })
      if (!res.ok) { let d; try { d = (await res.json()).detail } catch { d = res.statusText }
        throw new Error(typeof d === 'string' ? d : JSON.stringify(d)) }
      const data = await res.json()
      setMsgs((m) => [...m, { role: 'ai', text: data.rows?.[0]?.answer || '(no answer)' }])
    } catch (e) { setMsgs((m) => [...m, { role: 'ai', text: `Sorry — ${e.message}` }]) }
    finally { setBusy(false) }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-stretch justify-end bg-ink/30 backdrop-blur-sm" onClick={onClose}>
      <div className="bg-surface w-full max-w-4xl h-full shadow-2xl flex flex-col animate-[slideIn_.2s_ease]" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between px-6 py-4 border-b border-hair shrink-0">
          <div>
            <h2 className="text-lg font-bold text-ink">Financial Health Score</h2>
            <p className="text-xs text-ink-500 mt-0.5">How the composite is calculated — every input is a governed number</p>
          </div>
          <button onClick={onClose} className="text-ink-400 hover:text-ink text-xl leading-none">✕</button>
        </div>

        <div className="flex-1 grid grid-cols-1 lg:grid-cols-2 min-h-0">
          {/* left: the math */}
          <div className="p-6 overflow-y-auto border-r border-hair">
            <div className="flex items-center gap-4">
              <ScoreDonut score={health.total} />
              <div>
                <div className="text-base font-bold" style={{ color: bandHex(health.total) }}>{labelFor(health.total)}</div>
                <div className="text-xs text-ink-500 mt-0.5">Grade {gradeFor(health.total)} · {health.total}/100</div>
              </div>
            </div>

            <div className="eyebrow mt-5 mb-2">Pillar contributions</div>
            <div className="border border-hair rounded-ctl overflow-hidden">
              <table className="w-full text-xs">
                <thead className="bg-canvas">
                  <tr>
                    <th className="eyebrow py-1.5 px-2.5 text-left">Pillar</th>
                    <th className="eyebrow py-1.5 px-2.5 text-right">Score</th>
                    <th className="eyebrow py-1.5 px-2.5 text-right">Weight</th>
                    <th className="eyebrow py-1.5 px-2.5 text-right">Contribution</th>
                  </tr>
                </thead>
                <tbody>
                  {health.pillars.map((p) => (
                    <tr key={p.key} className="border-t border-hair">
                      <td className="py-1.5 px-2.5">
                        <div className="text-ink font-medium">{p.key}</div>
                        <div className="text-[10px] text-ink-400">{p.detail}</div>
                      </td>
                      <td className="py-1.5 px-2.5 text-right num font-semibold" style={{ color: bandHex(p.score) }}>{Math.round(p.score)}</td>
                      <td className="py-1.5 px-2.5 text-right num text-ink-500">{p.weight}%</td>
                      <td className="py-1.5 px-2.5 text-right num text-ink-700">{(p.score * p.weight / 100).toFixed(1)}</td>
                    </tr>
                  ))}
                  <tr className="border-t-2 border-ink-200 bg-canvas">
                    <td className="py-1.5 px-2.5 font-bold text-ink" colSpan={3}>Composite score</td>
                    <td className="py-1.5 px-2.5 text-right num font-bold" style={{ color: bandHex(health.total) }}>{health.total}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p className="text-[11px] text-ink-400 mt-3 leading-relaxed">
              Each pillar is scored 0–100 against a target band, then multiplied by its weight; the
              weighted contributions sum to the composite. Weights reflect what matters most to a
              buy-side CFO: profitability first, then cost efficiency, growth, and forecast discipline.
            </p>
          </div>

          {/* right: ask about this score */}
          <div className="flex flex-col min-h-0">
            <div className="px-6 py-3 border-b border-hair shrink-0">
              <div className="flex items-center gap-1.5 text-brand-800 font-semibold text-sm">
                <span className="text-brand-500">✦</span> Ask about this score
              </div>
            </div>
            <div ref={scrollRef} className="flex-1 overflow-y-auto px-6 py-4 space-y-3">
              {msgs.length === 0 && (
                <button onClick={() => ask(suggest)}
                        className="w-full text-left rounded-ctl border border-brand-200 bg-brand-50 px-3 py-2.5 text-sm text-brand-800 hover:bg-brand-100 transition-colors">
                  {suggest}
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

// Morning Brief modal — the full read: mini stat tiles, an alert banner, a long-form
// "What's happening" AI narrative, "Needs action today" (the digest), and footer actions.
function MorningBriefModal({ row, digest, onClose, onNavigate }) {
  const [brief, setBrief] = useState({ loading: true })
  React.useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    let alive = true
    loadCached('/api/home/full-brief')
      .then((r) => alive && setBrief({ text: r.rows?.[0]?.brief || '' }))
      .catch((e) => alive && setBrief({ error: e.message }))
    return () => { alive = false; window.removeEventListener('keydown', onKey) }
  }, [onClose])

  const today = new Date().toLocaleDateString('en-US', { year: 'numeric', month: '2-digit', day: '2-digit' })
  const opInc = Number(row.op_income_ytd)
  const stats = [
    { label: 'Revenue', value: `$${Number(row.rev_ytd).toFixed(0)}M`, bad: Number(row.rev_ytd) < Number(row.rev_plan_ytd) },
    { label: 'Operating income', value: `$${opInc.toFixed(0)}M`, bad: opInc < (Number(row.rev_plan_ytd) - Number(row.exp_plan_ytd)) },
    { label: 'Operating margin', value: `${Number(row.margin_pct).toFixed(1)}%`, bad: Number(row.margin_pct) < Number(row.margin_plan_pct) },
    { label: 'Expense ratio', value: bps(row.er_q2), bad: Number(row.er_q2) > TARGET_BPS },
  ]
  const alert = (digest || []).find((d) => d.kind === 'variance')

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 backdrop-blur-sm p-4" onClick={onClose}>
      <div className="bg-surface w-full max-w-2xl max-h-[88vh] rounded-card shadow-2xl flex flex-col animate-[popIn_.18s_ease]" onClick={(e) => e.stopPropagation()}>
        {/* header */}
        <div className="flex items-start justify-between px-6 py-4 border-b border-hair shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-ctl bg-brand-100 text-brand-700 flex items-center justify-center text-lg">✦</div>
            <div>
              <h2 className="text-lg font-bold text-ink">Morning Brief</h2>
              <p className="text-xs text-ink-500">As of {today}</p>
            </div>
          </div>
          <button onClick={onClose} className="text-ink-400 hover:text-ink text-xl leading-none">✕</button>
        </div>

        <div className="overflow-y-auto px-6 py-4 space-y-4">
          {/* mini stat tiles */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {stats.map((s) => (
              <div key={s.label} className={`rounded-ctl border px-3 py-2 ${s.bad ? 'border-neg/30 bg-neg/5' : 'border-hair bg-canvas'}`}>
                <div className="eyebrow">{s.label}</div>
                <div className={`num text-lg font-bold mt-0.5 ${s.bad ? 'text-neg' : 'text-ink'}`}>{s.value}</div>
              </div>
            ))}
          </div>

          {/* alert */}
          {alert && (
            <div className="flex items-start gap-2 rounded-ctl border border-warn/30 bg-warn/5 px-3 py-2.5">
              <span className="text-warn mt-0.5">⚠</span>
              <p className="text-xs text-ink-700"><span className="font-semibold">{alert.headline}.</span> {alert.detail}</p>
            </div>
          )}

          {/* what's happening */}
          <div>
            <div className="text-sm font-bold text-ink mb-1.5">What's happening</div>
            {brief.loading ? <Loading label="Drafting your brief…" />
             : brief.error ? <ErrorBox error={brief.error} />
             : <p className="text-sm text-ink-700 leading-relaxed">{brief.text}</p>}
          </div>

          {/* needs action today */}
          {(digest || []).length > 0 && (
            <div>
              <div className="text-sm font-bold text-ink mb-1.5">Needs action today</div>
              <div className="space-y-1.5">
                {digest.map((d, i) => {
                  const cat = DIGEST_CAT[d.kind] || { tag: 'Item', cls: 'text-ink-500 bg-canvas' }
                  return (
                    <button key={i} onClick={() => { onClose(); onNavigate?.(d.tab) }}
                            className="group w-full text-left flex items-start gap-2.5 rounded-ctl px-2 py-1.5 hover:bg-canvas transition-colors">
                      <span className={`text-[9px] font-semibold uppercase tracking-wide rounded-full px-1.5 py-0.5 mt-0.5 shrink-0 ${cat.cls}`}>{cat.tag}</span>
                      <span className="text-xs text-ink-700"><span className="font-semibold">{d.headline}</span> — {d.detail}</span>
                    </button>
                  )
                })}
              </div>
            </div>
          )}
        </div>

        {/* footer actions */}
        <div className="flex items-center justify-end gap-2 px-6 py-3 border-t border-hair shrink-0">
          <button className="btn-chip" onClick={() => { onClose(); onNavigate?.('ask') }}>Ask Meridian</button>
          <button className="btn-primary" onClick={() => { onClose(); onNavigate?.('pnl') }}>Open Live P&amp;L →</button>
        </div>
      </div>
    </div>
  )
}

export default function Home({ onNavigate, user }) {
  const m = useData('/api/home/metrics')
  const digest = useData('/api/home/digest')
  const [brief, setBrief] = useState({ loading: true })
  const [activeTile, setActiveTile] = useState(null)   // KPI tile open in the detail modal
  const [briefOpen, setBriefOpen] = useState(false)    // Morning Brief modal
  const [scoreOpen, setScoreOpen] = useState(false)    // Financial Health Score detail modal

  useEffect(() => {
    let alive = true
    loadCached('/api/home/briefing')
      .then((r) => {
        if (!alive) return
        let raw = r.rows?.[0]?.briefing || '{}'
        raw = raw.trim().replace(/^```(?:json)?/i, '').replace(/```$/, '').trim()
        try { setBrief({ b: JSON.parse(raw) }) }
        catch { setBrief({ b: { headline: raw, highlights: [], watch: '' } }) }  // fallback: plain text
      })
      .catch((e) => alive && setBrief({ error: e.message }))
    return () => { alive = false }
  }, [])

  const row = m.data?.[0]
  const health = scorePillars(row)
  const now = new Date()
  const today = now.toLocaleDateString('en-US',
    { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })
  const hr = now.getHours()
  const partOfDay = hr < 12 ? 'morning' : hr < 18 ? 'afternoon' : 'evening'
  // First name of the signed-in Databricks user (falls back to the demo persona).
  const firstName = (user?.name || 'Dana Ruiz').trim().split(/\s+/)[0]

  return (
    <div className="space-y-5">
      {/* Greeting */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-ink">Good {partOfDay}, {firstName}</h2>
          <p className="text-xs text-ink-500 mt-0.5">{today} · what you need to know before your first meeting.</p>
        </div>
        {row && (
          <button onClick={() => setBriefOpen(true)}
                  className="btn-primary flex items-center gap-1.5 shrink-0 !px-3.5 !py-2">
            <span>✦</span> Morning Brief
          </button>
        )}
      </div>

      {/* Financial Health Score + KPI strip */}
      {m.loading ? <Loading label="Loading your morning briefing…" /> : m.error ? <ErrorBox error={m.error} /> : row && (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-[320px_1fr] gap-5">
            {/* Health score */}
            <div data-tour="health-score"><Card title="Financial Health Score"
                  description="A transparent composite (0–100) of four governed pillars — profitability (35%), cost efficiency (30%), growth (20%) and forecast discipline (15%). Each is scored against a target band; the bars show exactly what drives the grade. Every input is a real number from the P&L."
                  right={<button onClick={() => setScoreOpen(true)} className="text-ink-300 hover:text-brand-500 transition-colors text-sm" aria-label="How is this calculated?">↗</button>}>
              <div className="flex items-center gap-4">
                <ScoreDonut score={health.total} />
                <div>
                  <div className="text-sm font-semibold" style={{ color: bandHex(health.total) }}>{labelFor(health.total)}</div>
                  <div className="text-[11px] text-ink-400 mt-0.5 leading-relaxed">
                    Composite of four governed pillars, weighted by importance.
                  </div>
                </div>
              </div>
              <div className="mt-4 space-y-3">
                {health.pillars.map((p) => (
                  <div key={p.key}>
                    <div className="flex justify-between items-baseline">
                      <span className="text-xs font-medium text-ink">
                        {p.key}<span className="text-ink-400 font-normal ml-1.5">{p.weight}%</span>
                      </span>
                      <span className="num text-[11px] font-semibold" style={{ color: bandHex(p.score) }}>{Math.round(p.score)}</span>
                    </div>
                    <div className="h-2 rounded-full bg-canvas mt-1 overflow-hidden">
                      <div className="h-full rounded-full" style={{ width: `${p.score}%`, background: bandHex(p.score), transition: 'width .8s ease' }} />
                    </div>
                    <div className="text-[10px] text-ink-400 mt-1">{p.detail}</div>
                  </div>
                ))}
              </div>
              <button onClick={() => setScoreOpen(true)}
                      className="text-xs font-medium text-brand-700 hover:text-brand-800 mt-4">
                See how this is calculated →
              </button>
            </Card></div>

            {/* KPI strip — the six numbers a buy-side CFO scans first */}
            <div className="space-y-5">
              <div data-tour="kpi-row" className="grid grid-cols-2 md:grid-cols-3 gap-3">
                {kpiTiles(row).map((k) => <KpiTile key={k.label} {...k} onClick={() => setActiveTile(k)} />)}
              </div>

              {/* Executive Briefing — the flagship AI feature, highlighted */}
              <Card title="Executive briefing"
                    subtitle="AI state-of-the-business · grounded in the live P&L"
                    description="A short, grounded state-of-the-business written by ai_query directly over the H1 P&L numbers — every figure is real, nothing invented. The one-paragraph version of the whole app."
                    right={<span className="pill pill-brand">✦ AI · grounded</span>}
                    className="ai-card">
                {brief.loading ? <Loading label="Drafting your briefing…" />
                 : brief.error ? <ErrorBox error={brief.error} />
                 : brief.b && (
                  <div>
                    <p className="text-sm font-medium text-ink leading-relaxed">{brief.b.headline}</p>
                    {brief.b.highlights?.length > 0 && (
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 mt-3">
                        {brief.b.highlights.map((h, i) => (
                          <div key={i} className={`rounded-ctl border px-3 py-2 bg-surface ${TONE[h.tone]?.box || TONE.neutral.box}`}>
                            <div className="eyebrow">{h.label}</div>
                            <div className={`num text-sm font-bold mt-0.5 ${TONE[h.tone]?.text || TONE.neutral.text}`}>{h.value}</div>
                          </div>
                        ))}
                      </div>
                    )}
                    {brief.b.watch && (
                      <div className="flex items-start gap-2 mt-3 pt-3 border-t border-brand/15">
                        <span className="pill pill-warn shrink-0 mt-0.5">Watch</span>
                        <p className="text-xs text-ink-600 leading-relaxed">{brief.b.watch}</p>
                      </div>
                    )}
                    <button onClick={() => setBriefOpen(true)}
                            className="text-xs font-semibold text-brand-700 hover:text-brand-800 mt-3">
                      Read the full Morning Brief →
                    </button>
                  </div>
                )}
              </Card>
            </div>
          </div>

          {/* Morning Digest */}
          <div data-tour="digest"><Card title="Morning digest — what needs you today"
                subtitle="Pulled from governed data · click any item to act on it"
                description="The short list of what actually needs the CFO's attention today, surfaced from the data: the biggest unfavorable variance, assumptions pending sign-off, agent proposals awaiting a decision, and the Investor Day package status. Each row deep-links to where you act on it.">
            {digest.loading ? <Loading /> : digest.error ? <ErrorBox error={digest.error} /> : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {(digest.data || []).map((d, i) => {
                  const cat = DIGEST_CAT[d.kind] || { tag: 'Item', cls: 'text-ink-500 bg-canvas' }
                  return (
                    <button key={i} onClick={() => onNavigate?.(d.tab)}
                            className="group text-left rounded-ctl border border-hair p-3.5 hover:border-brand-200 hover:shadow-md transition-all">
                      <div className="flex items-center justify-between">
                        <span className={`text-[10px] font-semibold uppercase tracking-wide rounded-full px-2 py-0.5 ${cat.cls}`}>{cat.tag}</span>
                        <span className="text-brand-600 text-xs font-medium opacity-0 group-hover:opacity-100 transition-opacity">Open →</span>
                      </div>
                      <div className="text-sm font-semibold text-ink mt-2">{d.headline}</div>
                      <div className="text-xs text-ink-500 mt-0.5 leading-relaxed">{d.detail}</div>
                    </button>
                  )
                })}
                {(digest.data || []).length === 0 && (
                  <p className="text-sm text-ink-400 py-3">Nothing needs your attention — you're clear for your first meeting.</p>
                )}
              </div>
            )}
          </Card></div>
        </>
      )}

      {activeTile && <MetricModal tile={activeTile} onClose={() => setActiveTile(null)} />}
      {scoreOpen && health && <ScoreModal health={health} onClose={() => setScoreOpen(false)} />}
      {briefOpen && row && (
        <MorningBriefModal row={row} digest={digest.data || []}
                           onClose={() => setBriefOpen(false)} onNavigate={onNavigate} />
      )}
    </div>
  )
}
