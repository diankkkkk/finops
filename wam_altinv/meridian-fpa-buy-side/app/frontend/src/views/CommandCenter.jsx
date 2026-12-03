import React, { useState } from 'react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, BarChart, Bar,
  Cell, CartesianGrid, LabelList } from 'recharts'
import { Card, GlassBox, Loading, ErrorBox, Pill } from '../components/ui.jsx'
import { useData } from '../lib/useData.js'
import { fetchJson, usd } from '../lib/api.js'
import Assumptions from './Assumptions.jsx'

// P&L line item -> drill-down key (matches backend _PNL_LINES).
const LINE_KEY = {
  'Management fees': 'mgmt_fees', 'Performance fees': 'perf_fees', 'Net interest income': 'net_interest',
  'Compensation': 'compensation', 'Technology & data': 'technology', 'Market data': 'market_data',
  'Research': 'research', 'Distribution': 'distribution', 'Operations': 'operations',
}

// H1 2026 month columns (keys match /api/pnl/monthly-detail).
const MONTHS = [['2026-01', 'Jan'], ['2026-02', 'Feb'], ['2026-03', 'Mar'],
                ['2026-04', 'Apr'], ['2026-05', 'May'], ['2026-06', 'Jun']]
const NCOLS = MONTHS.length + 5   // line item + 6 months + YTD + Plan YTD + Var $ + Var %  = 11
const m$ = (v) => (v == null ? '—' : `$${Number(v).toFixed(0)}M`)     // month cells (compact)
const y$ = (v) => (v == null ? '—' : `$${Number(v).toFixed(1)}M`)     // YTD / plan / var (1 dp)
// signed $ variance: '+$3.2M' / '−$8.1M'
const vd$ = (v) => (v == null ? '—' : `${Number(v) >= 0 ? '+' : '−'}$${Math.abs(Number(v)).toFixed(1)}M`)

export default function CommandCenter() {
  const md = useData('/api/pnl/monthly-detail')     // monthly line-item P&L (H1 2026)
  const kpis = useData('/api/cockpit/kpis')
  const trend = useData('/api/cockpit/trend')
  const wf = useData('/api/cockpit/waterfall')
  const assump = useData('/api/assumptions')        // for the pending count on the collapsed card
  const [openLine, setOpenLine] = useState(null)   // which P&L line is expanded
  const [showAssumptions, setShowAssumptions] = useState(false)
  const [focusAssumption, setFocusAssumption] = useState(null)   // deep-link target from a P&L line
  const assumpRef = React.useRef(null)

  // Expand the Planning Assumptions section (it lives below the P&L), scroll it into view, and
  // (when a specific driver was clicked) tell it which assumption to select. Used by the
  // "Open in Assumption Workspace" link inside a P&L line's driver card.
  function openAssumptions(assumptionId = null) {
    setShowAssumptions(true)
    // Force the deep-link effect to re-fire even if the same id is clicked twice in a row.
    setFocusAssumption(null)
    requestAnimationFrame(() => {
      assumpRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      if (assumptionId) setFocusAssumption(assumptionId)
    })
  }

  const rows = md.data || []
  const rev = rows.filter((r) => r.line_type === 'Revenue')
  const exp = rows.filter((r) => r.line_type === 'Expense')
  const sumField = (arr, f) => arr.reduce((s, r) => s + (Number(r[f]) || 0), 0)
  // per-month + YTD subtotals (values already in $M from the endpoint)
  const monthTot = (arr) => Object.fromEntries(MONTHS.map(([k]) => [k, sumField(arr, k)]))
  const revM = monthTot(rev), expM = monthTot(exp)
  const totRevY = sumField(rev, 'ytd'), totExpY = sumField(exp, 'ytd')
  const totRevP = sumField(rev, 'plan_ytd'), totExpP = sumField(exp, 'plan_ytd')
  const opIncY = totRevY - totExpY, opIncP = totRevP - totExpP
  const marginPct = totRevY ? (opIncY / totRevY) * 100 : null
  const marginPlanPct = totRevP ? (opIncP / totRevP) * 100 : null
  // Compensation ratio — the signature asset-manager metric (comp ÷ revenue).
  const compY = (exp.find((r) => r.line_item === 'Compensation')?.ytd) || 0
  const compRatio = totRevY ? (Number(compY) / totRevY) * 100 : null
  const pendingAssump = (assump.data || []).filter((a) => a.status !== 'approved').length

  const kq = kpis.data || []
  const curr = kq.find((r) => r.fiscal_quarter === '2026-Q2')
  const prior = kq.find((r) => r.fiscal_quarter === '2026-Q1')
  const move = curr && prior ? Number(curr.expense_ratio_bps) - Number(prior.expense_ratio_bps) : null

  const [activeTile, setActiveTile] = useState(null)   // hero metric open in the detail modal
  const tiles = buildTiles({ rev, exp, revM, expM, totRevY, totRevP, totExpY, totExpP,
                             opIncY, opIncP, marginPct, marginPlanPct, compRatio, compY,
                             curr, prior, move, trend: trend.data })

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-base font-semibold text-ink">Live P&amp;L — H1 2026, month by month</h2>
        <p className="text-xs text-ink-500 mt-0.5">The full profit &amp; loss, monthly with year-to-date and variance to plan — click a headline number for its breakdown, trend and an AI action plan, or expand any line to see exactly why it moved.</p>
      </div>

      {/* Hero KPI tiles — clickable: each opens a breakdown + fluctuation chart + AI action plan + Ask AI */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
        {tiles.map((t) => <PnlTile key={t.key} tile={t} onClick={() => setActiveTile(t)} />)}
      </div>

      {/* Monthly P&L statement with expandable rows — the primary content */}
      <Card title="Profit &amp; loss — monthly, with YTD and variance to plan"
            subtitle="Jan–Jun 2026 · click any line to see its breakdown and exactly why it moved"
            description="The full profit & loss statement by month, with year-to-date totals and variance versus plan. Subtotals roll up to operating income and margin. Click any revenue or expense line to expand a real sub-component breakdown (by strategy, team, vendor or cost center) and a grounded explanation of why it moved.">
        {md.loading ? <Loading /> : md.error ? <ErrorBox error={md.error} /> : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm whitespace-nowrap">
                <thead><tr className="text-left">
                  <th className="eyebrow py-2">Line item</th>
                  {MONTHS.map(([, lbl]) => <th key={lbl} className="eyebrow py-2 text-right">{lbl}</th>)}
                  <th className="eyebrow py-2 text-right">YTD</th>
                  <th className="eyebrow py-2 text-right">Plan YTD</th>
                  <th className="eyebrow py-2 text-right">Var $</th>
                  <th className="eyebrow py-2 text-right">Var %</th>
                </tr></thead>
                <tbody>
                  <SubHeader label="Revenue" />
                  {rev.map((r) => <PnlRow key={r.line_item} r={r}
                    open={openLine === LINE_KEY[r.line_item]}
                    assumptions={assump.data} onOpenAssumptions={openAssumptions}
                    onToggle={(k) => setOpenLine(openLine === k ? null : k)} />)}
                  <TotalRow label="Total revenue" months={revM} ytd={totRevY} plan={totRevP} />
                  <SubHeader label="Expenses" />
                  {exp.map((r) => <PnlRow key={r.line_item} r={r} expense
                    open={openLine === LINE_KEY[r.line_item]}
                    assumptions={assump.data} onOpenAssumptions={openAssumptions}
                    onToggle={(k) => setOpenLine(openLine === k ? null : k)} />)}
                  <TotalRow label="Total operating expense" months={expM} ytd={totExpY} plan={totExpP} expense />
                  <OpIncomeRow revM={revM} expM={expM} ytd={opIncY} plan={opIncP} />
                  <MarginRow pct={marginPct} planPct={marginPlanPct} />
                </tbody>
              </table>
            </div>
            <GlassBox sql={md.sql} note="fact_pnl monthly actuals vs plan; actuals accrue daily via Lakeflow." />
          </>
        )}
      </Card>

      {/* Improvement plan — agentic */}
      <ImprovementPlan />

      {/* Governed planning assumptions — the control point that drives every number above.
          Placed here (above the trend/waterfall) because it's an action, not a footnote. */}
      <div ref={assumpRef} className="scroll-mt-4">
      {showAssumptions ? (
        <Card title="Planning assumptions — the governed inputs behind the plan"
              subtitle={`${(assump.data || []).length} assumptions · ${pendingAssump} awaiting your sign-off`}
              description="The governed assumptions that drive the forecast — fee rates, growth, headcount, cost. Every P&L and scenario number traces back to these; approving one recomputes the plan everywhere, with a full audit trail."
              right={<button className="btn-chip" onClick={() => setShowAssumptions(false)}>Hide</button>}>
          <div className="-mx-4 -mb-4"><Assumptions embedded initialSelect={focusAssumption} /></div>
        </Card>
      ) : (
        <div className="card p-5 relative overflow-hidden">
          <div className="absolute top-0 left-0 h-full w-1 bg-brand" />
          <div className="flex items-center justify-between gap-4 flex-wrap">
            <div className="max-w-2xl">
              <div className="flex items-center gap-2">
                <h2 className="text-base font-semibold text-ink">Planning assumptions</h2>
                {pendingAssump > 0 && <span className="pill pill-warn">{pendingAssump} awaiting your sign-off</span>}
              </div>
              <p className="text-sm text-ink-600 mt-1 leading-relaxed">
                Every number above traces back to a governed set of assumptions — fee rates, growth,
                headcount, cost. Open a pending change to see <span className="font-medium text-ink">what
                it's made of and its P&amp;L impact</span> before you sign off. Approving locks the value,
                versions it with a full audit trail, recomputes the plan, and notifies the affected teams.
              </p>
            </div>
            <button onClick={() => setShowAssumptions(true)} className="ai-suggest-btn shrink-0">
              Review &amp; approve assumptions →
            </button>
          </div>
        </div>
      )}
      </div>

      {/* Trend + waterfall */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card title="Expense ratio trend" subtitle="Actual vs. plan · monthly, annualized bps"
              description="Cost efficiency over time — annualized operating expense as a fraction of AUM, in basis points. Violet is actual; dashed is the board-approved plan.">
          {trend.loading ? <Loading /> : trend.error ? <ErrorBox error={trend.error} /> : (
            <>
              <ResponsiveContainer width="100%" height={220}>
                <LineChart data={trend.data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#F3F4F6" vertical={false} />
                  <XAxis dataKey="period" tick={{ fontSize: 10, fill: '#9CA3AF' }} interval={4} />
                  <YAxis tick={{ fontSize: 10, fill: '#9CA3AF' }} domain={['auto', 'auto']} width={38} />
                  <Tooltip formatter={(v) => `${Number(v).toFixed(1)} bps`} />
                  <Line type="monotone" dataKey="plan_expense_ratio_bps" stroke="#9CA3AF" strokeDasharray="4 3" dot={false} name="Plan" />
                  <Line type="monotone" dataKey="expense_ratio_bps" stroke="#7C3AED" strokeWidth={2} dot={false} name="Actual" />
                </LineChart>
              </ResponsiveContainer>
              <GlassBox sql={trend.sql} />
            </>
          )}
        </Card>

        <Card title="Why the ratio moved — QoQ waterfall" subtitle="Q1 → Q2 2026 · additive bps drivers (ties out exactly)"
              description="Breaks the quarter-over-quarter change in the expense ratio into its causes. From last quarter's level, each bar shows how much a driver pushed the ratio up (red) or down (green), landing on this quarter's level.">
          {wf.loading ? <Loading /> : wf.error ? <ErrorBox error={wf.error} /> : (
            <Waterfall rows={wf.data} sql={wf.sql} />
          )}
        </Card>
      </div>

      {activeTile && <PnlMetricModal tile={activeTile} onClose={() => setActiveTile(null)} />}
    </div>
  )
}

// --- Hero metric tiles + detail modal -------------------------------------------------
// Clickable headline tile (mirrors the Home Command Center tiles).
function PnlTile({ tile, onClick }) {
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

// Build the five hero tiles with all the metadata their modal needs: value, delta, a monthly
// fluctuation series (actual vs plan), a breakdown table, and the AI-action-plan context.
function buildTiles(d) {
  const BRAND = '#7C3AED', TAN = '#8B6F47'
  const months = MONTHS.map(([, lbl]) => lbl)
  // monthly series helpers (values already in $M)
  const revSeries = MONTHS.map(([k], i) => ({ m: months[i], actual: d.revM[k] }))
  const expSeries = MONTHS.map(([k], i) => ({ m: months[i], actual: d.expM[k] }))
  const marginSeries = MONTHS.map(([k], i) => ({ m: months[i],
    actual: d.revM[k] ? (d.revM[k] - d.expM[k]) / d.revM[k] * 100 : null }))
  const compRow = d.exp.find((r) => r.line_item === 'Compensation')
  const compSeries = MONTHS.map(([k], i) => ({ m: months[i],
    actual: (d.revM[k] && compRow) ? Number(compRow[k]) / d.revM[k] * 100 : null }))
  // expense-ratio monthly trend from the cockpit trend endpoint (annualized bps, last 12m)
  const erSeries = (d.trend || []).slice(-6).map((r) => ({
    m: String(r.period).slice(2), actual: Number(r.expense_ratio_bps), plan: Number(r.plan_expense_ratio_bps) }))
  const bd = (arr, valKey = 'ytd') => arr.map((r) => ({ name: r.line_item, actual: Number(r[valKey]), plan: Number(r.plan_ytd), varv: Number(r.var_usd) }))

  return [
    { key: 'expense_ratio', label: 'Expense ratio', accent: TAN,
      value: `${Number(d.curr?.expense_ratio_bps ?? 0).toFixed(1)} bps`,
      sub: `Q2 · target 48 bps`,
      deltaText: d.move != null ? `${Math.abs(d.move).toFixed(1)} bps QoQ` : null,
      deltaKind: d.move > 0 ? 'neg' : 'pos',
      blurb: 'Annualized operating expense ÷ AUM',
      unit: 'bps', chartData: erSeries, chartKind: 'line',
      breakdown: { title: 'Operating expense by line ($M, H1)', rows: bd(d.exp) },
      context: `Expense ratio Q2 ${Number(d.curr?.expense_ratio_bps ?? 0).toFixed(1)} bps vs Q1 ${Number(d.prior?.expense_ratio_bps ?? 0).toFixed(1)} bps; through-cycle target 48 bps; ~30 bps peer median. H1 operating expense $${d.totExpY.toFixed(0)}M vs plan $${d.totExpP.toFixed(0)}M.` },
    { key: 'revenue', label: 'Total revenue', accent: BRAND,
      value: y$(d.totRevY), sub: `H1 YTD · plan ${y$(d.totRevP)}`,
      deltaText: `$${Math.abs(d.totRevY - d.totRevP).toFixed(0)}M vs plan`, deltaKind: d.totRevY >= d.totRevP ? 'pos' : 'neg',
      blurb: 'Management + performance + net interest', unit: '$M', chartData: revSeries, chartKind: 'bar',
      breakdown: { title: 'Revenue by line ($M, H1)', rows: bd(d.rev) },
      context: `H1 revenue $${d.totRevY.toFixed(0)}M vs plan $${d.totRevP.toFixed(0)}M. Lines: ${d.rev.map((r) => `${r.line_item} $${Number(r.ytd).toFixed(0)}M vs plan $${Number(r.plan_ytd).toFixed(0)}M`).join('; ')}.` },
    { key: 'opex', label: 'Operating expense', accent: TAN,
      value: y$(d.totExpY), sub: `H1 YTD · plan ${y$(d.totExpP)}`,
      deltaText: `$${Math.abs(d.totExpY - d.totExpP).toFixed(0)}M vs plan`, deltaKind: d.totExpY <= d.totExpP ? 'pos' : 'neg',
      blurb: 'Total operating expense', unit: '$M', chartData: expSeries, chartKind: 'bar',
      breakdown: { title: 'Operating expense by line ($M, H1)', rows: bd(d.exp) },
      context: `H1 operating expense $${d.totExpY.toFixed(0)}M vs plan $${d.totExpP.toFixed(0)}M. Lines: ${d.exp.map((r) => `${r.line_item} $${Number(r.ytd).toFixed(0)}M vs plan $${Number(r.plan_ytd).toFixed(0)}M`).join('; ')}.` },
    { key: 'margin', label: 'Operating margin', accent: BRAND,
      value: d.marginPct != null ? `${d.marginPct.toFixed(1)}%` : '—',
      sub: `H1 · plan ${d.marginPlanPct != null ? d.marginPlanPct.toFixed(1) + '%' : '—'}`,
      deltaText: (d.marginPct != null && d.marginPlanPct != null) ? `${(d.marginPct - d.marginPlanPct).toFixed(1)} pts` : null,
      deltaKind: (d.marginPct ?? 0) >= (d.marginPlanPct ?? 0) ? 'pos' : 'neg',
      blurb: 'Operating income as a % of revenue', unit: '%', chartData: marginSeries, chartKind: 'line',
      breakdown: { title: 'P&L — actual vs plan ($M, H1)', rows: [...bd(d.rev), ...bd(d.exp)] },
      context: `H1 operating margin ${d.marginPct?.toFixed(1)}% vs plan ${d.marginPlanPct?.toFixed(1)}%; operating income $${d.opIncY.toFixed(0)}M vs plan $${d.opIncP.toFixed(0)}M; revenue $${d.totRevY.toFixed(0)}M, opex $${d.totExpY.toFixed(0)}M.` },
    { key: 'comp_ratio', label: 'Compensation ratio', accent: TAN,
      value: d.compRatio != null ? `${d.compRatio.toFixed(1)}%` : '—', sub: 'H1 · comp ÷ revenue',
      blurb: 'Compensation as a % of revenue', unit: '%', chartData: compSeries, chartKind: 'line',
      breakdown: { title: 'P&L — actual vs plan ($M, H1)', rows: [...bd(d.rev), ...bd(d.exp)] },
      context: `H1 compensation ratio ${d.compRatio?.toFixed(1)}% (compensation $${Number(d.compY).toFixed(0)}M ÷ revenue $${d.totRevY.toFixed(0)}M); asset-manager peers run 40-50%.` },
  ]
}

// --- P&L rows -------------------------------------------------------------------------
function PnlRow({ r, expense, open, onToggle, assumptions, onOpenAssumptions }) {
  const v = Number(r.var_pct)
  const bad = expense ? v > 0 : v < 0
  const key = LINE_KEY[r.line_item]
  return (
    <>
      <tr className={`border-t border-hair ${key ? 'cursor-pointer hover:bg-canvas' : ''}`}
          onClick={() => key && onToggle(key)}>
        <td className="py-1.5 pl-3 text-ink">
          {key && <span className="text-brand-500 mr-1 inline-block w-3">{open ? '▾' : '▸'}</span>}
          {r.line_item}
        </td>
        {MONTHS.map(([k]) => <td key={k} className="py-1.5 text-right num text-ink-500">{m$(r[k])}</td>)}
        <td className="py-1.5 text-right num font-semibold text-ink">{y$(r.ytd)}</td>
        <td className="py-1.5 text-right num text-ink-400">{y$(r.plan_ytd)}</td>
        <td className={`py-1.5 text-right num ${bad ? 'text-neg' : 'text-pos'}`}>{vd$(r.var_usd)}</td>
        <td className={`py-1.5 text-right num ${bad ? 'text-neg' : 'text-pos'}`}>{v > 0 ? '+' : ''}{Number(v).toFixed(1)}%</td>
      </tr>
      {open && key && (
        <tr><td colSpan={NCOLS} className="bg-canvas px-3 py-3">
          <LineDetail k={key} assumptions={assumptions} onOpenAssumptions={onOpenAssumptions} />
        </td></tr>
      )}
    </>
  )
}

// Fetches + renders one line's breakdown + why. Caches per mount.
function LineDetail({ k, assumptions, onOpenAssumptions }) {
  const [state, setState] = useState({ loading: true })
  const [showLevers, setShowLevers] = useState(false)
  React.useEffect(() => {
    let alive = true
    setState({ loading: true }); setShowLevers(false)
    fetchJson(`/api/pnl/line/${k}`)
      .then((r) => alive && setState({ loading: false, ...r }))
      .catch((e) => alive && setState({ loading: false, error: e.message }))
    return () => { alive = false }
  }, [k])

  if (state.loading) return <Loading label="Loading breakdown…" />
  if (state.error) return <ErrorBox error={state.error} />
  const cols = state.columns || []
  const isUsd = (c) => c.endsWith('_usd') || c.endsWith('_comp')
  const label = (c) => c.replace(/_usd$/, '').replace(/_/g, ' ')
  return (
    <div className="whitespace-normal">
      <div className="flex items-start gap-2 mb-2">
        <span className="pill pill-warn shrink-0">Why</span>
        <p className="text-xs text-ink-700 leading-relaxed">{state.why}</p>
      </div>
      <table className="w-full text-xs">
        <thead><tr className="text-left">
          {cols.map((c, i) => <th key={c} className={`eyebrow py-1 px-2.5 ${i === 0 ? 'text-left' : 'text-right'}`}>{label(c)}</th>)}
        </tr></thead>
        <tbody>
          {(state.rows || []).map((row, i) => (
            <tr key={i} className="border-t border-hair">
              {cols.map((c, j) => (
                <td key={c} className={`py-1 px-2.5 ${j === 0 ? 'text-ink' : 'text-right num'}`}>
                  {isUsd(c) ? usd(row[c], { compact: true }) : (row[c] == null ? '—' : row[c])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>

      {/* Driver assumptions — the governed inputs that move this line. Click → jump to the
          Assumption Workspace instead of hunting through the full register. */}
      {(() => {
        const ids = state.drivers || []
        const drivers = (assumptions || []).filter((a) => ids.includes(a.assumption_id))
        if (drivers.length === 0) return null
        return (
          <div className="mt-3 pt-3 border-t border-hair">
            <div className="flex items-center justify-between gap-2 mb-2">
              <div className="flex items-center gap-2">
                <span className="pill pill-brand shrink-0">Driver assumptions</span>
                <span className="text-[11px] text-ink-400">the governed inputs behind this line</span>
              </div>
              {onOpenAssumptions && (
                <button onClick={() => onOpenAssumptions(drivers.length === 1 ? drivers[0].assumption_id : null)}
                        className="text-[11px] text-brand-700 font-medium hover:underline shrink-0">
                  Open in Assumption Workspace →
                </button>
              )}
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
              {drivers.map((a) => (
                <button key={a.assumption_id} onClick={() => onOpenAssumptions?.(a.assumption_id)}
                        className="text-left rounded-ctl border border-hair p-2.5 bg-surface hover:border-brand-200 hover:shadow-sm transition-all group">
                  <div className="flex items-start justify-between gap-2">
                    <div className="text-xs font-semibold text-ink">{a.name}</div>
                    <span className={`pill shrink-0 ${a.status === 'approved' ? 'pill-pos' : 'pill-warn'}`}>
                      {a.status === 'approved' ? 'locked' : 'pending'}
                    </span>
                  </div>
                  <div className="num text-sm text-ink mt-1">{a.value}{a.unit ? ` ${a.unit}` : ''}
                    {a.prior_value != null && a.prior_value !== a.value &&
                      <span className="text-[11px] text-ink-400 ml-1.5">(was {a.prior_value}{a.unit ? ` ${a.unit}` : ''})</span>}
                  </div>
                  <div className="flex items-center justify-between mt-0.5">
                    <span className="text-[11px] text-ink-500">Owner: {a.owner}</span>
                    <span className="text-[11px] text-brand-600 font-medium opacity-0 group-hover:opacity-100 transition-opacity">Review →</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        )
      })()}

      {state.levers && state.levers.length > 0 && (
        <div className="mt-3 pt-3 border-t border-hair">
          {!showLevers ? (
            <button onClick={() => setShowLevers(true)}
                    className="ai-suggest-btn group">
              <span className="text-base leading-none">✦</span>
              <span>AI suggestions to improve this</span>
              <span className="ai-suggest-count">{state.levers.length}</span>
            </button>
          ) : (
            <>
              <div className="flex items-center gap-2 mb-2">
                <span className="pill pill-pos shrink-0">How to improve it</span>
                <span className="text-[11px] text-ink-400">agent-proposed levers</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                {state.levers.map((l, i) => (
                  <div key={i} className="rounded-ctl border border-hair p-2.5 bg-surface">
                    <div className="flex items-start justify-between gap-2">
                      <div className="text-xs font-semibold text-ink">{l.action}</div>
                      <span className={`pill shrink-0 ${l.kind === 'cut' ? 'pill-neg' : 'pill-pos'}`}>{l.impact}</span>
                    </div>
                    <div className="text-[11px] text-ink-500 mt-1 leading-relaxed">{l.rationale}</div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}
      <GlassBox sql={state.sql} note="Live breakdown from governed Unity Catalog tables." />
    </div>
  )
}

function SubHeader({ label }) {
  return <tr><td colSpan={NCOLS} className="eyebrow pt-3 pb-1 text-brand-800">{label}</td></tr>
}
// Subtotal row (Total revenue / Total operating expense): monthly sums + YTD + plan + var.
function TotalRow({ label, months, ytd, plan, expense }) {
  const bad = expense ? ytd > plan : ytd < plan
  const varPct = plan ? (ytd / plan - 1) * 100 : 0
  return (
    <tr className="border-t-2 border-hair">
      <td className="py-1.5 font-semibold text-ink">{label}</td>
      {MONTHS.map(([k]) => <td key={k} className="py-1.5 text-right num text-ink-600">{m$(months[k])}</td>)}
      <td className="py-1.5 text-right num font-bold text-ink">{y$(ytd)}</td>
      <td className="py-1.5 text-right num text-ink-400">{y$(plan)}</td>
      <td className={`py-1.5 text-right num ${bad ? 'text-neg' : 'text-pos'}`}>{vd$(ytd - plan)}</td>
      <td className={`py-1.5 text-right num ${bad ? 'text-neg' : 'text-pos'}`}>{varPct > 0 ? '+' : ''}{varPct.toFixed(1)}%</td>
    </tr>
  )
}
// Operating income = revenue − expense, per month + YTD.
function OpIncomeRow({ revM, expM, ytd, plan }) {
  const bad = ytd < plan
  const varPct = plan ? (ytd / plan - 1) * 100 : 0
  return (
    <tr className="border-t-2 border-ink-500 bg-canvas">
      <td className="py-2 font-bold text-ink">Operating income</td>
      {MONTHS.map(([k]) => <td key={k} className="py-2 text-right num font-semibold text-ink">{m$((revM[k] || 0) - (expM[k] || 0))}</td>)}
      <td className="py-2 text-right num font-bold text-ink">{y$(ytd)}</td>
      <td className="py-2 text-right num text-ink-400">{y$(plan)}</td>
      <td className={`py-2 text-right num font-semibold ${bad ? 'text-neg' : 'text-pos'}`}>{vd$(ytd - plan)}</td>
      <td className={`py-2 text-right num font-semibold ${bad ? 'text-neg' : 'text-pos'}`}>{varPct > 0 ? '+' : ''}{varPct.toFixed(1)}%</td>
    </tr>
  )
}
// Derived operating margin % (YTD) + plan margin for reference.
function MarginRow({ pct: marginPct, planPct }) {
  return (
    <tr className="border-t border-hair">
      <td className="py-1.5 text-ink-500 italic">Operating margin</td>
      <td colSpan={MONTHS.length} className="py-1.5"></td>
      <td className="py-1.5 text-right num font-semibold text-ink">{marginPct != null ? marginPct.toFixed(1) + '%' : '—'}</td>
      <td className="py-1.5 text-right num text-ink-400">{planPct != null ? planPct.toFixed(1) + '%' : '—'}</td>
      <td colSpan={2} className="py-1.5"></td>
    </tr>
  )
}

// --- Agentic improvement plan ---------------------------------------------------------
function ImprovementPlan() {
  const [state, setState] = useState({ idle: true })
  async function run() {
    setState({ loading: true })
    try {
      const r = await fetchJson('/api/improvement-plan')
      let raw = r.rows?.[0]?.plan || '{}'
      raw = raw.trim().replace(/^```(?:json)?/i, '').replace(/```$/, '').trim()  // strip fence if present
      const plan = JSON.parse(raw)
      setState({ plan })
    } catch (e) { setState({ error: e.message }) }
  }
  return (
    <Card title="Board-ready improvement plan — consolidated by the agent"
          subtitle="Agentic: rolls the per-line levers above into one ranked plan, grounded in this quarter's actual P&L vs plan"
          description="Each P&L line above carries its own improvement levers. This asks the FP&A agent to consolidate them into one board-ready plan — ranked cost reductions and revenue-growth moves across every line, each with an estimated dollar or basis-point impact and a rationale tied to an actual line. The agent proposes; the CFO decides."
          right={<span className="pill pill-brand">✦ AI proposes</span>}>
      {state.idle && (
        <div className="flex items-center justify-between gap-4">
          <p className="text-sm text-ink-600">Consolidate every line's levers into one plan to close the gap to plan — ranked expense cuts and revenue actions with quantified impact.</p>
          <button className="btn-primary shrink-0" onClick={run}>✦ Consolidate into board plan</button>
        </div>
      )}
      {state.loading && <Loading label="Agent analyzing the P&L…" />}
      {state.error && <ErrorBox error={state.error} />}
      {state.plan && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <PlanColumn title="Reduce cost" kind="neg" items={state.plan.reduce_cost} />
          <PlanColumn title="Grow revenue" kind="pos" items={state.plan.grow_revenue} />
        </div>
      )}
      {state.plan && (
        <button className="btn-chip mt-3" onClick={run}>↻ Regenerate</button>
      )}
    </Card>
  )
}
function PlanColumn({ title, kind, items }) {
  return (
    <div>
      <div className="eyebrow text-brand-800 mb-2">{title}</div>
      <div className="space-y-2">
        {(items || []).map((it, i) => (
          <div key={i} className="rounded-ctl border border-hair p-3">
            <div className="flex items-start justify-between gap-2">
              <div className="text-xs font-semibold text-ink">{it.action}</div>
              <span className={`pill shrink-0 ${kind === 'pos' ? 'pill-pos' : 'pill-neg'}`}>{it.impact}</span>
            </div>
            <div className="text-[11px] text-ink-500 mt-1 leading-relaxed">{it.rationale}</div>
          </div>
        ))}
      </div>
    </div>
  )
}

// --- QoQ waterfall (copied from the former Cockpit; zoomed Y-axis + value labels) ------
function Waterfall({ rows, sql }) {
  if (!rows?.length) return <Loading label="No data" />
  const COLORS = { anchor: '#6B7280', up: '#DC2626', down: '#16A34A' }
  let cum = 0
  const levels = []
  const data = rows.map((r) => {
    const v = Number(r.bps)
    if (r.kind === 'start') { cum = v; levels.push(0, v); return { name: r.driver, base: 0, bar: v, kind: r.kind, value: v } }
    if (r.kind === 'end') { levels.push(0, v); return { name: r.driver, base: 0, bar: v, kind: r.kind, value: v } }
    const base = v >= 0 ? cum : cum + v
    const top = cum + v
    levels.push(cum, top)
    const seg = { name: r.driver, base, bar: Math.max(Math.abs(v), 0.001), kind: r.kind, value: v }
    cum = top
    return seg
  })
  const lo = Math.min(...levels), hi = Math.max(...levels)
  const pad = Math.max((hi - lo) * 0.25, 2)
  const yFloor = Math.max(0, Math.floor((lo - pad) / 5) * 5)
  const yCeil = Math.ceil((hi + pad) / 5) * 5
  const plotted = data.map((d) => ({ ...d, pad: Math.max(d.base - yFloor, 0) }))
  const fmt = (v) => `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(2)}`
  const labelFor = (d) => d.kind === 'start' || d.kind === 'end' ? `${d.value.toFixed(1)}` : fmt(d.value)
  const renderLabel = (props) => {
    const { x, y, width, index } = props
    const d = plotted[index]
    if (!d) return null
    const color = d.kind === 'start' || d.kind === 'end' ? '#374151' : d.value >= 0 ? '#B91C1C' : '#15803D'
    return <text x={x + width / 2} y={y - 5} textAnchor="middle" fontSize={10} fontWeight={600} fill={color}>{labelFor(d)}</text>
  }
  return (
    <>
      <ResponsiveContainer width="100%" height={240}>
        <BarChart data={plotted} margin={{ top: 20, right: 12, left: 0, bottom: 40 }} barCategoryGap="18%">
          <CartesianGrid stroke="#F3F4F6" vertical={false} />
          <XAxis dataKey="name" tick={{ fontSize: 9, fill: '#6B7280' }} angle={-22} textAnchor="end" interval={0} height={52} />
          <YAxis tick={{ fontSize: 10, fill: '#9CA3AF' }} width={40} domain={[yFloor, yCeil]}
                 label={{ value: 'bps', angle: -90, position: 'insideLeft', fontSize: 10, fill: '#9CA3AF', dy: 20 }} />
          <Tooltip cursor={{ fill: '#F9FAFB' }}
                   formatter={(v, n, p) => [`${fmt(p.payload.value)} bps`, p.payload.kind === 'start' || p.payload.kind === 'end' ? 'Level' : 'Contribution']} />
          <Bar dataKey="pad" stackId="a" fill="transparent" isAnimationActive={false} />
          <Bar dataKey="bar" stackId="a" radius={[3, 3, 0, 0]} isAnimationActive={false}>
            {plotted.map((d, i) => (
              <Cell key={i} fill={d.kind === 'start' || d.kind === 'end' ? COLORS.anchor : d.value >= 0 ? COLORS.up : COLORS.down} />
            ))}
            <LabelList content={renderLabel} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <div className="flex items-center gap-4 text-[11px] text-ink-500 mt-1">
        <span className="flex items-center gap-1"><span className="inline-block w-2.5 h-2.5 rounded-sm" style={{ background: COLORS.anchor }} />Quarter level</span>
        <span className="flex items-center gap-1"><span className="inline-block w-2.5 h-2.5 rounded-sm" style={{ background: COLORS.up }} />Raised the ratio</span>
        <span className="flex items-center gap-1"><span className="inline-block w-2.5 h-2.5 rounded-sm" style={{ background: COLORS.down }} />Lowered it</span>
      </div>
      <GlassBox sql={sql} note="Additive decomposition via the fn_qoq_waterfall UC function." />
    </>
  )
}

// --- Hero metric detail modal: breakdown + fluctuation chart + AI action plan + Ask AI ----
function PnlMetricModal({ tile, onClose }) {
  const [msgs, setMsgs] = useState([])
  const [q, setQ] = useState('')
  const [busy, setBusy] = useState(false)
  const [plan, setPlan] = useState({ loading: true })
  const scrollRef = React.useRef(null)

  React.useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    // AI action plan (grounded, ranked moves to improve this metric)
    let alive = true
    fetch('/api/metric-action-plan', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ metric: tile.label, context: tile.context }),
    }).then((r) => r.json()).then((data) => {
      if (!alive) return
      let raw = data.rows?.[0]?.plan || '{}'
      raw = raw.trim().replace(/^```(?:json)?/i, '').replace(/```$/, '').trim()
      try { setPlan({ actions: JSON.parse(raw).actions || [] }) }
      catch { setPlan({ error: 'Could not parse plan.' }) }
    }).catch((e) => alive && setPlan({ error: e.message }))
    return () => { alive = false; window.removeEventListener('keydown', onKey) }
  }, [onClose, tile])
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
      if (!res.ok) { let dd; try { dd = (await res.json()).detail } catch { dd = res.statusText }
        throw new Error(typeof dd === 'string' ? dd : JSON.stringify(dd)) }
      const data = await res.json()
      setMsgs((m) => [...m, { role: 'ai', text: data.rows?.[0]?.answer || '(no answer)' }])
    } catch (e) { setMsgs((m) => [...m, { role: 'ai', text: `Sorry — ${e.message}` }]) }
    finally { setBusy(false) }
  }

  const fmtY = (v) => tile.unit === 'bps' ? `${v}` : tile.unit === '%' ? `${v}%` : `$${v}M`
  const bdRows = tile.breakdown.rows.filter((r) => r.actual != null)

  return (
    <div className="fixed inset-0 z-50 flex items-stretch justify-end bg-ink/30 backdrop-blur-sm" onClick={onClose}>
      <div className="bg-surface w-full max-w-5xl h-full shadow-2xl flex flex-col animate-[slideIn_.2s_ease]" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between px-6 py-4 border-b border-hair shrink-0">
          <div className="flex items-baseline gap-3">
            <div>
              <h2 className="text-lg font-bold text-ink">{tile.label}</h2>
              <p className="text-xs text-ink-500 mt-0.5">{tile.blurb}</p>
            </div>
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
          {/* left: fluctuation chart + breakdown + action plan */}
          <div className="p-6 overflow-y-auto border-r border-hair space-y-5">
            {/* fluctuation chart */}
            <div>
              <div className="eyebrow mb-2">How it moved · monthly, H1 2026</div>
              <ResponsiveContainer width="100%" height={180}>
                {tile.chartKind === 'bar' ? (
                  <BarChart data={tile.chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#F3F4F6" vertical={false} />
                    <XAxis dataKey="m" tick={{ fontSize: 10, fill: '#9CA3AF' }} />
                    <YAxis tick={{ fontSize: 10, fill: '#9CA3AF' }} width={40} tickFormatter={fmtY} />
                    <Tooltip formatter={(v) => fmtY(Number(v).toFixed(1))} />
                    <Bar dataKey="actual" fill={tile.accent} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                ) : (
                  <LineChart data={tile.chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#F3F4F6" vertical={false} />
                    <XAxis dataKey="m" tick={{ fontSize: 10, fill: '#9CA3AF' }} />
                    <YAxis tick={{ fontSize: 10, fill: '#9CA3AF' }} width={40} domain={['auto', 'auto']} tickFormatter={fmtY} />
                    <Tooltip formatter={(v) => fmtY(Number(v).toFixed(1))} />
                    {tile.chartData.some((r) => r.plan != null) &&
                      <Line type="monotone" dataKey="plan" stroke="#9CA3AF" strokeDasharray="4 3" dot={false} name="Plan" isAnimationActive={false} />}
                    <Line type="monotone" dataKey="actual" stroke={tile.accent} strokeWidth={2} dot={{ r: 2.5 }} name="Actual" isAnimationActive={false} />
                  </LineChart>
                )}
              </ResponsiveContainer>
            </div>

            {/* breakdown table */}
            <div>
              <div className="eyebrow mb-2">{tile.breakdown.title}</div>
              <div className="border border-hair rounded-ctl overflow-hidden">
                <table className="w-full text-xs">
                  <thead className="bg-canvas"><tr>
                    <th className="eyebrow py-1.5 px-2.5 text-left">Line</th>
                    <th className="eyebrow py-1.5 px-2.5 text-right">Actual</th>
                    <th className="eyebrow py-1.5 px-2.5 text-right">Plan</th>
                    <th className="eyebrow py-1.5 px-2.5 text-right">Var</th>
                  </tr></thead>
                  <tbody>
                    {bdRows.map((r, i) => (
                      <tr key={i} className="border-t border-hair">
                        <td className="py-1.5 px-2.5 text-ink">{r.name}</td>
                        <td className="py-1.5 px-2.5 text-right num text-ink-700">${r.actual.toFixed(1)}M</td>
                        <td className="py-1.5 px-2.5 text-right num text-ink-400">${r.plan.toFixed(1)}M</td>
                        <td className={`py-1.5 px-2.5 text-right num ${r.varv >= 0 ? 'text-pos' : 'text-neg'}`}>{r.varv >= 0 ? '+' : '−'}${Math.abs(r.varv).toFixed(1)}M</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* AI action plan */}
            <div>
              <div className="flex items-center gap-1.5 mb-2">
                <span className="eyebrow text-brand-800">Action plan to improve this</span>
                <span className="pill pill-warn">AI</span>
              </div>
              {plan.loading ? <Loading label="Drafting an action plan…" />
               : plan.error ? <ErrorBox error={plan.error} />
               : (
                <div className="space-y-2">
                  {(plan.actions || []).map((a, i) => (
                    <div key={i} className="rounded-ctl border border-hair p-3">
                      <div className="flex items-baseline gap-2">
                        <span className="num text-xs font-bold text-brand-700 shrink-0">{i + 1}.</span>
                        <div className="text-xs font-semibold text-ink break-words min-w-0">{a.action}</div>
                      </div>
                      {a.impact && (
                        <div className="mt-1.5">
                          <span className="inline-block rounded-full bg-pos/10 text-pos text-[11px] font-semibold px-2 py-0.5">{a.impact}</span>
                        </div>
                      )}
                      <div className="text-[11px] text-ink-500 mt-1.5 leading-relaxed break-words">{a.rationale}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* right: ask AI */}
          <div className="flex flex-col min-h-0">
            <div className="px-6 py-3 border-b border-hair shrink-0">
              <div className="flex items-center gap-1.5 text-brand-800 font-semibold text-sm">
                <span className="text-brand-500">✦</span> Ask about this metric
              </div>
            </div>
            <div ref={scrollRef} className="flex-1 overflow-y-auto px-6 py-4 space-y-3">
              {msgs.length === 0 && (
                <button onClick={() => ask(`Why is ${tile.label.toLowerCase()} where it is, and what's the fastest way to improve it?`)}
                        className="w-full text-left rounded-ctl border border-brand-200 bg-brand-50 px-3 py-2.5 text-sm text-brand-800 hover:bg-brand-100 transition-colors">
                  Why is {tile.label.toLowerCase()} where it is, and what's the fastest way to improve it?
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
