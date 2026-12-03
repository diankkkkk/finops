import React, { useState, useMemo } from 'react'
import { Card, GlassBox, Loading, ErrorBox } from '../components/ui.jsx'
import { ForecastBand } from '../components/charts.jsx'
import { useData } from '../lib/useData.js'
import Scenarios from './Scenarios.jsx'

// Robustly pull a JSON object out of an ai_query response that may include a ```fence``` or a
// prose preamble ("Here is the brief: {...}"). Falls back to {} if nothing parses.
function parseJson(raw) {
  if (!raw) return {}
  let s = String(raw).trim().replace(/^```(?:json)?/i, '').replace(/```$/, '').trim()
  const a = s.indexOf('{'), b = s.lastIndexOf('}')
  if (a !== -1 && b !== -1 && b > a) s = s.slice(a, b + 1)
  try { return JSON.parse(s) } catch { return {} }
}

// ---- The seven things a buy-side CFO reforecasts, each with its own drivers -------------
// Each metric: label, unit, endpoint key, a short "what drives it" line, and the levers that
// actually move it (self-contained: a lever only reshapes its own chart). `apply` maps the
// lever values → a multiplier on the forecast baseline.
const METRICS = [
  { key: 'aum', label: 'AUM', unit: '$B',
    blurb: 'Beginning AUM + net flows + market/investment return.',
    levers: [
      { id: 'flows', label: 'Net flows', min: -8, max: 8, suffix: '%/yr', hint: 'organic subscriptions − redemptions' },
      { id: 'market', label: 'Market return', min: -15, max: 15, suffix: '%/yr', hint: 'beta on the book' },
    ],
    apply: (v) => (1 + (v.flows || 0) / 100 / 12) * (1 + (v.market || 0) / 100 / 12) },
  { key: 'net_flows', label: 'Net flows', unit: '$M',
    blurb: 'Monthly organic net flows — gross subscriptions less redemptions.',
    levers: [
      { id: 'gross_in', label: 'Gross inflows', min: -20, max: 30, suffix: '%', hint: 'new mandates & subscriptions' },
      { id: 'redempt', label: 'Redemption rate', min: -20, max: 30, suffix: '%', hint: 'higher redemptions cut net flows' },
    ],
    apply: (v) => (1 + (v.gross_in || 0) / 100) * (1 - (v.redempt || 0) / 100) },
  { key: 'mgmt_fees', label: 'Management fees', unit: '$M',
    blurb: 'Average AUM × effective fee rate. Fee rate drifts as mix shifts.',
    levers: [
      { id: 'aum', label: 'AUM growth', min: -10, max: 10, suffix: '%', hint: 'the fee base' },
      { id: 'feedrift', label: 'Effective fee-rate drift', min: -8, max: 4, suffix: '%', hint: 'passive/mix pressure lowers the rate' },
    ],
    apply: (v) => (1 + (v.aum || 0) / 100) * (1 + (v.feedrift || 0) / 100) },
  { key: 'perf_fees', label: 'Performance fees', unit: '$M',
    blurb: 'Lumpy — crystallizes at quarter-ends on returns above the high-water mark.',
    levers: [
      { id: 'gross_ret', label: 'Gross return vs hurdle', min: -20, max: 25, suffix: '%', hint: 'return above the hurdle' },
      { id: 'hwm', label: 'Share above high-water mark', min: -30, max: 30, suffix: '%', hint: 'more funds above HWM crystallize' },
    ],
    apply: (v) => Math.max(0, (1 + (v.gross_ret || 0) / 100) * (1 + (v.hwm || 0) / 100)) },
  { key: 'comp', label: 'Compensation', unit: '$M',
    blurb: 'The largest cost — the variable pool flexes as a % of revenue.',
    levers: [
      { id: 'comp_ratio', label: 'Comp-to-revenue', min: -10, max: 10, suffix: '%', hint: 'variable pool as a share of revenue' },
      { id: 'headcount', label: 'Headcount adds', min: -10, max: 15, suffix: '%', hint: 'base comp from hiring' },
    ],
    apply: (v) => (1 + (v.comp_ratio || 0) / 100) * (1 + (v.headcount || 0) / 100) },
  { key: 'op_margin', label: 'Operating margin', unit: '%',
    blurb: 'Operating income ÷ revenue — the operating-leverage story.',
    levers: [
      { id: 'rev', label: 'Revenue growth', min: -10, max: 10, suffix: '%', hint: 'lifts margin' },
      { id: 'cost', label: 'Non-comp cost growth', min: -10, max: 15, suffix: '%', hint: 'compresses margin' },
    ],
    // margin is a level (%); nudge additively: +rev helps, +cost hurts (points, scaled)
    apply: null,
    applyLevel: (base, v) => base + (v.rev || 0) * 0.4 - (v.cost || 0) * 0.3 },
  { key: 'expense_ratio', label: 'Expense ratio', unit: 'bps',
    blurb: 'Annualized operating expense ÷ AUM — the board efficiency metric.',
    levers: [
      { id: 'aumflow', label: 'AUM net flow', min: -15, max: 10, suffix: '%', hint: 'outflows raise the ratio' },
      { id: 'compramp', label: 'Comp ramp', min: -10, max: 15, suffix: '%', hint: 'hiring raises cost' },
      { id: 'compute', label: 'Right-size compute', min: 0, max: 30, suffix: '%', hint: 'cut research compute' },
    ],
    apply: (v) => (1 + (v.compramp || 0) / 100) * (1 - (v.compute || 0) / 100) / (1 + (v.aumflow || 0) / 100) },
]

const fmtVal = (v, unit) => v == null ? '—'
  : unit === '$B' ? `$${Number(v).toFixed(1)}B`
  : unit === '$M' ? `$${Number(v).toFixed(0)}M`
  : unit === '%' ? `${Number(v).toFixed(1)}%`
  : `${Number(v).toFixed(1)} bps`

export default function Reforecast() {
  const [mode, setMode] = useState('forecast')   // 'forecast' (living forecast) | 'scenarios'
  const [metricKey, setMetricKey] = useState('aum')
  const metric = METRICS.find((m) => m.key === metricKey)

  return (
    <div className="space-y-5">
      <div className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <h2 className="text-base font-semibold text-ink">
            {mode === 'forecast' ? 'Continuous reforecast'
                                  : 'Firm scenarios'}
          </h2>
          <p className="text-xs text-ink-500 mt-0.5">
            {mode === 'forecast'
              ? 'Living forecasts via ai_forecast() · pick a topic, flex its drivers, and turn it into actions'
              : 'Stress the whole firm across coherent Base / Downside / Upside worldviews'}
          </p>
        </div>
        {/* Mode toggle: single-metric forecast vs whole-firm scenarios */}
        <div className="inline-flex rounded-ctl border border-hair bg-surface p-0.5 shrink-0">
          {[['forecast', 'Living forecast'], ['scenarios', 'Firm scenarios']].map(([m, label]) => (
            <button key={m} onClick={() => setMode(m)}
                    className={`rounded-[6px] px-3 py-1.5 text-xs font-semibold transition ${
                      mode === m ? 'bg-brand text-white shadow-sm' : 'text-ink-500 hover:text-ink'}`}>
              {label}
            </button>
          ))}
        </div>
      </div>

      {mode === 'scenarios' ? <Scenarios /> : (
        <>
          {/* Topic chips — each swaps the forecast chart AND its levers */}
          <div data-tour="reforecast-chips" className="flex flex-wrap items-center gap-2">
            <span className="eyebrow text-ink-400 mr-1">Reforecast</span>
            {METRICS.map((m) => (
              <button key={m.key} onClick={() => setMetricKey(m.key)}
                      className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all ${
                        metricKey === m.key
                          ? 'text-white shadow-md scale-[1.03]'
                          : 'bg-brand-50 text-brand-700 border border-brand-200 hover:bg-brand-100 hover:border-brand-300'}`}
                      style={metricKey === m.key
                        ? { backgroundImage: 'linear-gradient(90deg, #7C3AED 0%, #A855F7 100%)' } : undefined}>
                {m.label}
              </button>
            ))}
          </div>

          <MetricForecast key={metric.key} metric={metric} />

          <BoardBrief />
        </>
      )}
    </div>
  )
}

// Board-ready reforecast brief — the agent rolls the whole reforecast into a board narrative
// (opening + first-person talking points + decisions), streamed word-by-word so it reads as
// generated on the spot. This is the overhead-remover: the CFO's board section, drafted.
function BoardBrief() {
  const [state, setState] = useState({ idle: true })
  const [stream, setStream] = useState('')   // typewriter text for the opening paragraph

  function typewriter(full) {
    setStream('')
    if (!full) return
    const words = full.split(' ')
    let i = 0
    const id = setInterval(() => {
      i += 3
      setStream(words.slice(0, i).join(' '))
      if (i >= words.length) { clearInterval(id); setStream(full) }
    }, 45)
  }

  async function generate() {
    setState({ loading: true }); setStream('')
    try {
      const res = await fetch('/api/reforecast/board-brief')
      const data = await res.json()
      const b = parseJson(data.rows?.[0]?.narrative)
      if (!b.opening) throw new Error('The brief came back unreadable — try again.')
      setState({ b })
      typewriter(b.opening || '')
    } catch (e) { setState({ error: e.message }) }
  }

  const openingDone = state.b && stream === (state.b.opening || '')

  return (
    <Card title="Board-ready reforecast brief"
          subtitle="The agent drafts your board reforecast section — narrative, talking points, and the decisions you're bringing"
          description="Assembling the board reforecast narrative across every line is one of the most time-consuming pre-board tasks. The agent rolls the full-year reforecast (H1 actuals + H2 ai_forecast()) into a board-ready brief — in the CFO's voice — that you review, edit, and drop straight into the deck."
          right={<span className="pill pill-brand">✦ AI · grounded</span>} className="ai-card">
      {state.idle && (
        <div className="flex items-center justify-between gap-4">
          <p className="text-sm text-ink-600">Draft the board reforecast section from the live numbers — a measured, numbers-led narrative with talking points and the decisions to bring.</p>
          <button className="ai-suggest-btn shrink-0" onClick={generate}>✦ Draft board brief</button>
        </div>
      )}
      {state.loading && <Loading label="The agent is drafting your board brief…" />}
      {state.error && <ErrorBox error={state.error} />}
      {state.b && (
        <div>
          {/* Opening paragraph — streamed */}
          <p className="text-sm text-ink-800 leading-relaxed">
            {stream}{!openingDone && <span className="inline-block w-1.5 h-4 bg-brand-400 ml-0.5 align-middle animate-pulse" />}
          </p>

          {/* Talking points + decisions reveal once the opening finishes typing */}
          {openingDone && (
            <div className="mt-4 grid grid-cols-1 lg:grid-cols-[1fr_300px] gap-5">
              <div>
                <div className="eyebrow text-brand-700 mb-2">Board talking points</div>
                <ul className="space-y-2">
                  {(state.b.talking_points || []).map((t, i) => (
                    <li key={i} className="flex items-start gap-2 rounded-ctl bg-surface border border-hair px-3 py-2">
                      <span className="text-brand-500 mt-0.5">▪</span>
                      <p className="text-xs text-ink-700 leading-relaxed italic">“{t}”</p>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <div className="eyebrow text-brand-700 mb-2">Decisions to bring</div>
                <ul className="space-y-1.5">
                  {(state.b.decisions || []).map((d, i) => (
                    <li key={i} className="flex items-start gap-2 text-xs text-ink-700 leading-relaxed">
                      <span className="pill pill-brand shrink-0">{i + 1}</span><span className="mt-0.5">{d}</span>
                    </li>
                  ))}
                </ul>
                <button className="btn-chip mt-4 w-full"
                        onClick={() => {
                          const txt = [state.b.opening, '', 'Board talking points:',
                            ...(state.b.talking_points || []).map((t) => `• ${t}`), '', 'Decisions:',
                            ...(state.b.decisions || []).map((d) => `• ${d}`)].join('\n')
                          navigator.clipboard?.writeText(txt)
                        }}>Copy for the deck</button>
                <button className="text-xs text-brand-700 hover:text-brand-800 mt-2 w-full" onClick={generate}>↻ Regenerate</button>
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}

// One metric's forecast: history → ai_forecast() forward + CI, with topic-specific levers.
function MetricForecast({ metric }) {
  const d = useData(`/api/reforecast/metric/${metric.key}`)
  const [lev, setLev] = useState({})   // lever id -> value

  const { periods, actual, forecast, lower, upper, splitAt, endFc, baseEnd } = useMemo(() => {
    const rows = d.data || []
    const periods = rows.map((r) => r.period)
    const splitAt = rows.find((r) => r.kind === 'forecast')
      ? rows.filter((r) => r.kind === 'actual').slice(-1)[0]?.period : null
    // scenario transform on the forecast baseline
    const mult = metric.apply ? metric.apply(lev) : 1
    const scaleLo = metric.apply ? metric.apply(lev) : 1
    const val = (r) => {
      if (metric.applyLevel) return metric.applyLevel(Number(r.value), lev)
      return Number(r.value) * mult
    }
    const lastActualIdx = rows.map((r) => r.kind).lastIndexOf('actual')
    const actual = rows.map((r) => r.kind === 'actual' ? Number(r.value) : null)
    // connect the last actual point into the forecast line
    const forecast = rows.map((r, i) => {
      if (r.kind === 'forecast') return val(r)
      if (i === lastActualIdx) return Number(r.value)
      return null
    })
    const lower = rows.map((r) => r.kind === 'forecast' && r.lo != null
      ? (metric.applyLevel ? metric.applyLevel(Number(r.lo), lev) : Number(r.lo) * scaleLo) : null)
    const upper = rows.map((r) => r.kind === 'forecast' && r.hi != null
      ? (metric.applyLevel ? metric.applyLevel(Number(r.hi), lev) : Number(r.hi) * scaleLo) : null)
    const fcRows = rows.filter((r) => r.kind === 'forecast')
    const lastFc = fcRows.slice(-1)[0]
    const endFc = lastFc ? val(lastFc) : null
    const baseEnd = lastFc ? Number(lastFc.value) : null
    return { periods, actual, forecast, lower, upper, splitAt, endFc, baseEnd }
  }, [d.data, lev, metric])

  const delta = (endFc != null && baseEnd != null) ? endFc - baseEnd : 0
  const dirty = Object.values(lev).some((v) => v)

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[1fr_300px] gap-5">
      <Card title={`${metric.label} — history → forecast`}
            subtitle="Actual (solid) · ai_forecast() forward (dashed, 95% CI)"
            description={`Extends ${metric.label.toLowerCase()} history into a forward forecast generated by ai_forecast(); the shaded band is the 95% confidence interval. ${metric.blurb} Flex the drivers on the right to pressure-test the number.`}
            right={<span className="pill pill-brand">✦ ai_forecast()</span>}>
        {d.loading ? <Loading label="Loading forecast…" /> : d.error ? <ErrorBox error={d.error} /> : (
          <ForecastBand periods={periods} actual={actual} forecast={forecast}
                        lower={lower} upper={upper} plan={[]} splitAt={splitAt} unit={metric.unit} />
        )}
      </Card>

      {/* Topic-specific what-if levers */}
      <Card title="What-if drivers" subtitle={`The levers that move ${metric.label.toLowerCase()}`}
            description="Adjust the assumptions that actually drive this metric and watch the forecast move instantly — the fast way to pressure-test a number before it goes to the board.">
        <div className="space-y-4">
          {metric.levers.map((l) => (
            <Slider key={l.id} label={l.label} value={lev[l.id] || 0}
                    onChange={(v) => setLev((s) => ({ ...s, [l.id]: v }))}
                    min={l.min} max={l.max} suffix={l.suffix} hint={l.hint} />
          ))}
          <div className="pt-3 border-t border-hair">
            <div className="eyebrow">Dec 2026 forecast</div>
            <div className="num text-2xl font-bold text-ink">{fmtVal(endFc, metric.unit)}</div>
            <div className={`num text-xs font-medium ${delta > 0 ? 'text-pos' : delta < 0 ? 'text-neg' : 'text-ink-400'}`}>
              {!dirty ? 'ai_forecast() baseline'
                : `${delta >= 0 ? '+' : '−'}${fmtVal(Math.abs(delta), metric.unit).replace('$','$')} vs baseline`}
            </div>
            {dirty && <button className="btn-chip mt-3 w-full" onClick={() => setLev({})}>Reset to baseline</button>}
          </div>
        </div>
      </Card>

      {/* Chip-aware action recommendations (span both columns) */}
      <div className="lg:col-span-2">
        <MetricNarrative metric={metric} />
      </div>
    </div>
  )
}

// Chip-aware recommended actions — the CFO's WORKING view: what to decide about this metric.
// Each action is title · why · quantified impact (board language lives in the Board Brief).
// User clicks to generate; reads a precomputed table (ai_query at load) so it returns instantly.
function MetricNarrative({ metric }) {
  const [state, setState] = useState({ idle: true })

  // reset to idle whenever the chip changes
  React.useEffect(() => { setState({ idle: true }) }, [metric.key])

  async function generate() {
    setState({ loading: true })
    try {
      const res = await fetch(`/api/reforecast/actions/${metric.key}`)
      const data = await res.json()
      const n = parseJson(data.rows?.[0]?.narrative)
      if (!n.actions) throw new Error('The recommendations came back unreadable — try again.')
      setState({ n })
    } catch (e) { setState({ error: e.message }) }
  }

  return (
    <Card title="Recommended actions" subtitle={`What to decide about the ${metric.label.toLowerCase()} forecast`}
          description="The point of forecasting is to decide. This turns the selected forecast into concrete actions the CFO can take now — each with a rationale tied to the numbers and its estimated impact. Board language lives in the board brief below."
          right={<span className="pill pill-brand">✦ AI · grounded</span>} className="ai-card">
      {state.idle && (
        <div className="flex items-center justify-between gap-4">
          <p className="text-sm text-ink-600">Turn the {metric.label.toLowerCase()} forecast into concrete actions to take now — each with its rationale and estimated impact.</p>
          <button className="ai-suggest-btn shrink-0" onClick={generate}>✦ Recommend actions</button>
        </div>
      )}
      {state.loading && <Loading label="Turning the forecast into actions…" />}
      {state.error && <ErrorBox error={state.error} />}
      {state.n && (
        <div>
          {state.n.summary && <p className="text-sm font-medium text-ink leading-relaxed">{state.n.summary}</p>}
          <div className="mt-3 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
            {(state.n.actions || []).map((a, i) => (
              <div key={i} className="rounded-ctl border border-hair bg-surface p-3 flex flex-col">
                <div className="text-sm font-semibold text-ink">{a.title}</div>
                {a.why && <div className="text-[11px] text-ink-500 mt-1 leading-relaxed flex-1">{a.why}</div>}
                {a.impact && (
                  <div className="mt-2">
                    <span className="inline-block rounded-full bg-brand-50 text-brand-700 text-[11px] font-semibold px-2 py-0.5">{a.impact}</span>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </Card>
  )
}

function Slider({ label, value, onChange, min, max, suffix, hint }) {
  return (
    <div>
      <div className="flex justify-between items-baseline">
        <span className="text-xs font-medium text-ink">{label}</span>
        <span className="num text-xs font-semibold text-brand-800">{value > 0 ? '+' : ''}{value}{suffix}</span>
      </div>
      <input type="range" min={min} max={max} value={value} onChange={(e) => onChange(Number(e.target.value))}
             className="w-full accent-brand mt-1" />
      <div className="text-[10px] text-ink-400">{hint}</div>
    </div>
  )
}
