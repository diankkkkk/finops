import React, { useState, useMemo } from 'react'
import { Card, Loading, ErrorBox } from '../components/ui.jsx'
import { useData } from '../lib/useData.js'
import { usd } from '../lib/api.js'

const TARGET_BPS = 48   // FY2029 through-cycle expense-ratio target
const ORDER = ['Base Case', 'AUM Stress', 'Efficiency Target']
const KIND = { 'Base Case': 'base', 'AUM Stress': 'down', 'Efficiency Target': 'up' }
const TAG = { base: 'current', down: 'downside', up: 'upside' }
const ACCENT = { base: '#7C3AED', down: '#DC2626', up: '#16A34A' }

// Robustly pull a JSON object out of an ai_query response (fence or preamble tolerant).
function parseJson(raw) {
  if (!raw) return {}
  let s = String(raw).trim().replace(/^```(?:json)?/i, '').replace(/```$/, '').trim()
  const a = s.indexOf('{'), b = s.lastIndexOf('}')
  if (a !== -1 && b > a) s = s.slice(a, b + 1)
  try { return JSON.parse(s) } catch { return {} }
}

// Firm-wide scenarios — the board resilience view. Rendered as the "Firm scenarios" mode of
// the Reforecast tab. Three coherent worldviews (Base / Downside / Upside) modeled end to end,
// each with a resilience verdict, plus a custom builder and an AI board read.
export default function Scenarios() {
  const scen = useData('/api/scenarios')
  const ai = useData('/api/scenarios/ai')

  const [aum, setAum] = useState(0)
  const [perf, setPerf] = useState(100)
  const [cost, setCost] = useState(0)

  const rows = scen.data || []
  const aiByName = Object.fromEntries((ai.data || []).map((r) => [r.scenario, parseJson(r.narrative)]))

  const cards = ORDER.filter((n) => rows.some((r) => r.scenario === n)).map((n) => {
    const s = rows.find((r) => r.scenario === n)
    const rev = Number(s.revenue_usd), opex = Number(s.opex_usd)
    return {
      name: n, kind: KIND[n], note: s.note, er: Number(s.expense_ratio_bps),
      rev, opex, aum: Number(s.avg_aum_usd), margin: rev - opex,
      marginPct: rev ? (rev - opex) / rev * 100 : 0,
      aumDelta: Number(s.aum_delta_pct), perfMult: Number(s.perf_fee_mult_pct), costDelta: Number(s.cost_delta_pct),
      ai: aiByName[n] || {},
    }
  })

  const base = rows.find((r) => r.scenario === 'Base Case')
  const custom = useMemo(() => {
    if (!base) return null
    const baseAum = Number(base.avg_aum_usd), baseRev = Number(base.revenue_usd), baseOpex = Number(base.opex_usd)
    const perfShare = 0.28
    const newAum = baseAum * (1 + aum / 100)
    const newRev = baseRev * (1 - perfShare) * (1 + aum / 100) + baseRev * perfShare * (perf / 100)
    const newOpex = baseOpex * (1 + cost / 100)
    const er = newOpex * 4 / newAum * 10000
    return { er, rev: newRev, opex: newOpex, aum: newAum, margin: newRev - newOpex,
             marginPct: newRev ? (newRev - newOpex) / newRev * 100 : 0 }
  }, [base, aum, perf, cost])

  const baseEr = base ? Number(base.expense_ratio_bps) : 0

  return (
    <div className="space-y-5">
      {scen.loading ? <Loading label="Modeling scenarios…" /> : scen.error ? <ErrorBox error={scen.error} /> : (
        <>
          {/* Scenario cards — the full cascade + resilience verdict */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {cards.map((c) => <ScenarioCard key={c.name} c={c} baseEr={baseEr} />)}
          </div>

          {/* Custom builder + assumptions matrix */}
          <div className="grid grid-cols-1 lg:grid-cols-[340px_1fr] gap-5">
            <Card title="Build your own scenario" subtitle="Set the assumptions · the P&L cascades live"
                  description="Set your own market and cost assumptions and watch them cascade through the full P&L in real time — revenue, opex, margin and expense ratio recompute together. A sandbox for the off-script board question.">
              <div className="space-y-4">
                <Slider label="AUM change" value={aum} onChange={setAum} min={-25} max={15} suffix="%" hint="market + net flows" />
                <Slider label="Performance fees" value={perf} onChange={setPerf} min={0} max={150} suffix="% of normal" hint="0% = perf fees wiped out" />
                <Slider label="Cost change" value={cost} onChange={setCost} min={-20} max={15} suffix="%" hint="operating expense" />
                {custom && (
                  <div className="pt-3 border-t border-hair grid grid-cols-2 gap-3">
                    <Stat label="Expense ratio" value={`${custom.er.toFixed(1)} bps`}
                          delta={`${custom.er - baseEr >= 0 ? '+' : '−'}${Math.abs(custom.er - baseEr).toFixed(1)} vs base`}
                          bad={custom.er > baseEr} />
                    <Stat label="Operating margin" value={`${custom.marginPct.toFixed(1)}%`} />
                    <Stat label="Revenue" value={usd(custom.rev, { compact: true })} />
                    <Stat label="Op. income" value={usd(custom.margin, { compact: true })} />
                  </div>
                )}
                {(aum || perf !== 100 || cost) ? (
                  <button className="btn-chip w-full" onClick={() => { setAum(0); setPerf(100); setCost(0) }}>Reset</button>
                ) : null}
              </div>
            </Card>

            <Card title="Scenario assumptions" subtitle="The parameters behind each worldview"
                  description="The exact assumptions (AUM, performance fees, cost) that define each scenario, and where the expense ratio and margin land — so the board can see what drives every outcome.">
              <AssumptionsMatrix cards={cards} />
            </Card>
          </div>
        </>
      )}
    </div>
  )
}

// One scenario card: tag + resilience verdict, headline margin, full cascade, board line.
function ScenarioCard({ c, baseEr }) {
  const accent = ACCENT[c.kind]
  const erDelta = c.er - baseEr
  return (
    <div className="card p-4 relative overflow-hidden">
      <div className="absolute top-0 left-0 h-full w-1" style={{ background: accent }} />
      <div className="flex items-center justify-between">
        <div className="text-sm font-semibold text-ink">{c.name}</div>
        <span className="text-[10px] font-semibold uppercase tracking-wide rounded-full px-2 py-0.5"
              style={{ color: accent, background: `${accent}1A` }}>{TAG[c.kind]}</span>
      </div>
      <div className="text-[11px] text-ink-500 mt-0.5">{c.note}</div>

      {/* headline: margin + resilience verdict */}
      <div className="mt-3 flex items-end justify-between">
        <div>
          <div className="num text-3xl font-bold text-ink leading-none">{c.marginPct.toFixed(1)}%</div>
          <div className="text-[11px] text-ink-400 mt-1">operating margin</div>
        </div>
        {c.ai.verdict && (
          <span className="text-[11px] font-semibold text-right" style={{ color: accent }}>{c.ai.verdict}</span>
        )}
      </div>

      {/* the cascade */}
      <div className="mt-3 pt-3 border-t border-hair grid grid-cols-2 gap-y-2 gap-x-3 text-xs">
        <Cascade label="Avg AUM" value={usd(c.aum, { compact: true })} />
        <Cascade label="Revenue" value={usd(c.rev, { compact: true })} />
        <Cascade label="Op. income" value={usd(c.margin, { compact: true })} />
        <Cascade label="Expense ratio" value={`${c.er.toFixed(1)} bps`}
                 sub={`${erDelta >= 0 ? '+' : '−'}${Math.abs(erDelta).toFixed(1)} vs base`} />
      </div>

      {/* board line */}
      {c.ai.assessment && (
        <p className="text-[11px] text-ink-600 leading-relaxed mt-3 pt-3 border-t border-hair">{c.ai.assessment}</p>
      )}
    </div>
  )
}

function Cascade({ label, value, sub }) {
  return (
    <div>
      <div className="eyebrow">{label}</div>
      <div className="num text-ink font-medium">{value}</div>
      {sub && <div className="text-[10px] text-ink-400">{sub}</div>}
    </div>
  )
}

function Stat({ label, value, delta, bad }) {
  return (
    <div>
      <div className="eyebrow">{label}</div>
      <div className="num text-lg font-bold text-ink leading-none">{value}</div>
      {delta && <div className={`num text-[11px] ${bad ? 'text-neg' : 'text-pos'}`}>{delta}</div>}
    </div>
  )
}

function AssumptionsMatrix({ cards }) {
  const specs = [
    ['AUM change', (c) => `${c.aumDelta > 0 ? '+' : ''}${c.aumDelta.toFixed(0)}%`],
    ['Performance fees', (c) => `${c.perfMult.toFixed(0)}% of normal`],
    ['Cost change', (c) => `${c.costDelta > 0 ? '+' : ''}${c.costDelta.toFixed(0)}%`],
    ['Operating margin', (c) => `${c.marginPct.toFixed(1)}%`],
    ['Expense ratio', (c) => `${c.er.toFixed(1)} bps`],
  ]
  return (
    <table className="w-full text-xs">
      <thead><tr className="text-left">
        <th className="eyebrow py-1.5">Assumption</th>
        {cards.map((c) => <th key={c.name} className="eyebrow py-1.5 text-right" style={{ color: ACCENT[c.kind] }}>{c.name}</th>)}
      </tr></thead>
      <tbody>
        {specs.map(([label, fmt]) => (
          <tr key={label} className="border-t border-hair">
            <td className="py-1.5 text-ink font-medium">{label}</td>
            {cards.map((c) => <td key={c.name} className="py-1.5 text-right num text-ink-600">{fmt(c)}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Slider({ label, value, onChange, min, max, suffix, hint }) {
  return (
    <div>
      <div className="flex justify-between items-baseline">
        <span className="text-xs font-medium text-ink">{label}</span>
        <span className="num text-xs font-semibold text-brand-800">{value}{suffix}</span>
      </div>
      <input type="range" min={min} max={max} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full accent-brand mt-1" />
      {hint && <div className="text-[10px] text-ink-400">{hint}</div>}
    </div>
  )
}
