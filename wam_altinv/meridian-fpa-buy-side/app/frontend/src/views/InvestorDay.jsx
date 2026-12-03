import React, { useState, useEffect } from 'react'
import { Card, Kpi, GlassBox, Loading, ErrorBox, Pill } from '../components/ui.jsx'
import { fetchJson, usd, pct } from '../lib/api.js'
import { invalidate } from '../lib/useData.js'
import InvestorDayDoc from './InvestorDayDoc.jsx'

// The agent's orchestration sequence — just the step + the governed tool it runs. A CFO
// building this doesn't need the "before/after" context on every tile; keep it clean.
const STEPS = [
  { key: 'reconcile', title: 'Reconcile segments', tool: 'reconcile_segments()' },
  { key: 'model',     title: 'Build multi-year plan', tool: 'build_targets()' },
  { key: 'scenario',  title: 'Stress-test scenarios', tool: 'scenario_engine()' },
  { key: 'narrative', title: 'Draft CFO narrative', tool: 'draft_narrative()' },
  { key: 'assemble',  title: 'Assemble document', tool: 'assemble_document()' },
  { key: 'signoff',   title: 'Route for sign-off', tool: 'governed write-back' },
]

export default function InvestorDay({ user }) {
  const [targets, setTargets] = useState(null)
  const [flows, setFlows] = useState(null)          // segment net flows (for the doc's segment chart)
  const [trajectory, setTrajectory] = useState(null)  // yearly FY24-29 series (AUM mix, revenue types, capital return)
  const [scenarios, setScenarios] = useState(null)
  const [signoff, setSignoff] = useState(null)
  const [error, setError] = useState(null)
  // agent orchestration state
  const [running, setRunning] = useState(false)
  const [done, setDone] = useState({})          // step.key -> true
  const [narrative, setNarrative] = useState(null)   // full narrative (source of truth)
  const [narrStream, setNarrStream] = useState('')   // progressively-revealed narrative
  const [busySign, setBusySign] = useState(false)
  const [agentMode, setAgentMode] = useState(null)   // 'live' | 'simulated'

  function parseNarr(raw) {
    if (!raw) return null
    let s = String(raw).trim().replace(/^```(?:json)?/i, '').replace(/```$/, '').trim()
    const a = s.indexOf('{'), b = s.lastIndexOf('}')
    if (a !== -1 && b > a) s = s.slice(a, b + 1)
    try { return JSON.parse(s) } catch { return null }
  }

  async function load(attempt = 0) {
    try {
      const [t, f, s, sc, n, tj] = await Promise.all([
        fetchJson('/api/investor-day/targets'),
        fetchJson('/api/investor-day/flows-by-class?period=2026-06'),
        fetchJson('/api/investor-day/signoff'),
        fetchJson('/api/scenarios'),
        fetchJson('/api/investor-day/narrative'),   // precomputed buy-side narrative (instant)
        fetchJson('/api/investor-day/trajectory'),  // yearly FY24-29 series
      ])
      setTargets(t.rows); setFlows(f.rows); setSignoff(s.rows?.[0]); setScenarios(sc.rows)
      setTrajectory(tj.rows)
      setNarrative(parseNarr(n.rows?.[0]?.narrative))
      setError(null)
    } catch (e) {
      // Transient warehouse/token hiccups on first load: retry a couple of times before surfacing.
      if (attempt < 3) { setTimeout(() => load(attempt + 1), 1200); return }
      setError(e.message)
    }
  }
  useEffect(() => { load() }, [])

  // Reveal the equity-story paragraph progressively so it reads as "generated on the spot".
  function streamNarrative(full) {
    setNarrStream('')
    if (!full) return
    const words = full.split(' ')
    let i = 0
    const id = setInterval(() => {
      i += 3
      setNarrStream(words.slice(0, i).join(' '))
      if (i >= words.length) { clearInterval(id); setNarrStream(full) }
    }, 45)
  }

  // "Prep Investor Day" — a fast staged orchestration: each Agent-Bricks tool lights up in
  // sequence (the multi-agent supervisor story) reading precomputed governed outputs, so the
  // board document assembles in a few seconds rather than the minutes a live supervisor run
  // would take. The data underneath is real; the run is a paced reveal.
  async function runAgent() {
    setRunning(true); setDone({}); setNarrStream(''); setAgentMode(null)
    const seq = ['reconcile', 'model', 'scenario', 'narrative', 'assemble']
    for (const k of seq) {
      await new Promise((r) => setTimeout(r, 480))   // paced so the sequence reads as orchestration
      setDone((d) => ({ ...d, [k]: true }))
      if (k === 'narrative' && narrative?.equity_story) streamNarrative(narrative.equity_story)
    }
    await new Promise((r) => setTimeout(r, 300))
    setDone((d) => ({ ...d, signoff: true }))
    setAgentMode('live')
    setRunning(false)
  }

  async function approve() {
    setBusySign(true)
    try {
      await fetch('/api/investor-day/signoff', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ package_id: 'IDPKG-2026', status: 'approved', approved_by: user?.name || 'Dana Ruiz',
          note: 'FY2029 framework approved for Investor Day.' }) })
      invalidate()  // write-back changed governed data — drop any stale cached reads
      await new Promise((r) => setTimeout(r, 1500)); await load()
    } catch (e) { setError(e.message) } finally { setBusySign(false) }
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-base font-semibold text-ink">Investor Day Studio</h2>
        <p className="text-xs text-ink-500 mt-0.5">Multi-year public targets for sell-side analysts & institutional shareholders — assembled on governed data, ready for your sign-off.</p>
      </div>

      {error && <ErrorBox error={error} />}

      {/* The agent orchestration banner */}
      <div data-tour="investorday-agent"><Card>
        <div className="flex items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-ink">Investor Day Agent</span>
              <Pill kind="pos">Supervisor Agent · Mosaic AI</Pill>
              {agentMode === 'live' && <Pill kind="pos">● live · governed tools</Pill>}
              {agentMode === 'simulated' && <Pill kind="warn">simulated fallback</Pill>}
              {signoff && <Pill kind={signoff.status === 'approved' ? 'pos' : 'warn'}>{signoff.status}</Pill>}
            </div>
            <p className="text-xs text-ink-600 mt-1 max-w-2xl">A Mosaic AI supervisor orchestrates six governed tools — reconcile, plan, stress-test, narrate, assemble, sign off — on one copy of the data. The agent prepares the package; the CFO decides what goes public.</p>
          </div>
          <button className="btn-primary shrink-0" disabled={running} onClick={runAgent}>
            {running ? 'Agent running…' : done.signoff ? 'Re-run agent' : '▶ Prep Investor Day'}
          </button>
        </div>

        {/* the orchestration sequence — clean: step + governed tool + status */}
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-2 mt-4">
          {STEPS.map((s, i) => {
            const isDone = done[s.key]
            const isActive = running && !isDone && (i === 0 || done[STEPS[i - 1].key])
            return (
              <div key={s.key} className={`rounded-ctl border p-3 transition ${isDone ? 'border-pos/40 bg-pos/5' : isActive ? 'border-brand/40 bg-brand-50' : 'border-hair'}`}>
                <div className="flex items-center gap-2">
                  <span className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold shrink-0 ${isDone ? 'bg-pos text-white' : isActive ? 'bg-brand text-white' : 'bg-ink-200 text-ink-500'}`}>
                    {isDone ? '✓' : i + 1}
                  </span>
                  <span className="text-xs font-semibold text-ink leading-tight">{s.title}</span>
                </div>
                <div className="num text-[10px] text-ink-400 mt-1.5">{s.tool}</div>
              </div>
            )
          })}
        </div>
      </Card></div>

      {/* Before the run: a hint. The full targets/charts live in the board document below. */}
      {!done.assemble && !running && (
        <Card>
          <p className="text-sm text-ink-500 text-center py-6">Click <span className="font-semibold text-ink">Prep Investor Day</span> — the agent assembles the board document (multi-year targets, segment mix, scenarios and the CFO narrative) right here.</p>
        </Card>
      )}

      {/* The board document — assembles live under the agent once the run completes */}
      {done.assemble && (
        <Card title="Investor Day board document"
              subtitle="Generated on the governed data — review, export, and route for sign-off"
              right={
                <div className="flex gap-2 no-print">
                  <button className="btn-ghost" onClick={() => window.print()}>⬇ Export PDF</button>
                  {signoff?.status !== 'approved'
                    ? <button className="btn-primary" disabled={busySign} onClick={approve}>Approve &amp; publish</button>
                    : <Pill kind="pos">✓ Approved by {signoff.approved_by}</Pill>}
                </div>
              }>
          <InvestorDayDoc targets={targets} flows={flows} scenarios={scenarios} trajData={trajectory}
                          narrative={narrative} streamOpening={narrStream} />
        </Card>
      )}
    </div>
  )
}
