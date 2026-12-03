import React, { useState, useEffect } from 'react'
import { fetchJson } from './lib/api.js'
import ModuleCard from './components/ModuleCard.jsx'
import WorkspaceLinks from './components/WorkspaceLinks.jsx'

// The three platform capabilities the suite proves — shown as a strip under the hero.
const PILLARS = [
  { k: 'Governed', d: 'One Unity Catalog copy of the data behind all three demos — lineage, access, and audit built in.' },
  { k: 'Real-time', d: 'Numbers refresh on a pipeline cadence, not a monthly spreadsheet cycle.' },
  { k: 'No hand-off', d: 'Fund Ops → LP Reporting → FP&A run on the same data. No reconciliation gap between them.' },
]

export default function App() {
  const [demos, setDemos] = useState(null)
  const [error, setError] = useState(null)
  const [user, setUser] = useState({ name: 'CFO Office', initials: 'CF' })

  useEffect(() => {
    fetchJson('/api/demos').then((r) => setDemos(r.demos)).catch((e) => setError(e.message))
    fetchJson('/api/me').then((u) => u?.name && setUser(u)).catch(() => {})
  }, [])

  return (
    <div className="flex h-full">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 bg-surface flex flex-col border-r border-hair">
        <div className="px-5 py-4 border-b border-hair">
          <div className="flex items-center gap-2">
            <div className="w-6 h-6 rounded-md bg-brand flex items-center justify-center text-white text-xs font-bold">C</div>
            <div>
              <div className="text-sm font-bold text-ink leading-tight">Buy-Side CFO</div>
              <div className="text-[10px] text-ink-400 leading-tight">Office of the CFO · Demo Hub</div>
            </div>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto py-3">
          <button className="nav-item nav-item-active">Demo Hub</button>
          <div className="px-5 mt-4 mb-1 eyebrow text-ink-400">Demos</div>
          {(demos || []).map((d) => (
            <a key={d.slug} href={d.app_url || undefined} target="_blank" rel="noreferrer"
               className={`nav-item ${!d.app_url ? 'opacity-50 pointer-events-none' : ''}`}>
              <span className="num text-[11px] text-brand-400 w-5">{String(d.card_no).padStart(2, '0')}</span>
              <span className="truncate">{d.title.split(' — ')[0]}</span>
            </a>
          ))}
        </nav>
        <div className="px-5 py-3 border-t border-hair flex items-center gap-3">
          <div className="w-8 h-8 rounded-full bg-brand-100 text-brand-800 flex items-center justify-center text-xs font-semibold shrink-0">{user.initials}</div>
          <div className="min-w-0">
            <div className="text-sm font-medium text-ink truncate">{user.name}</div>
            <div className="text-[11px] text-ink-400 truncate">{user.email || 'Buy-Side · Office of the CFO'}</div>
          </div>
        </div>
      </aside>

      {/* Main */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-[52px] shrink-0 bg-surface border-b border-hair flex items-center justify-between px-6">
          <h1 className="text-base font-bold text-ink">Buy-Side Office of the CFO — Demo Hub</h1>
          <span className="text-[11px] text-ink-400">Powered by Databricks</span>
        </header>

        <main className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Hero band */}
          <section className="hero fade-up">
            <div className="relative max-w-3xl">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-brand-200/90">Asset Managers · Alternatives · Private Markets</div>
              <h2 className="text-2xl font-bold text-white mt-2">Buy-Side Office of the CFO</h2>
              <p className="text-sm text-brand-100/90 mt-2 leading-relaxed">
                Three connected use cases — fund operations, LP reporting, and FP&A — running on a
                single governed Databricks Lakehouse. No manual assembly, no data lag between them.
              </p>
              <p className="hero-quote mt-3">
                “One platform, one governance layer — so the finance team spends its time on decisions,
                not on assembling and reconciling the data.”
              </p>
            </div>
            {/* decorative glow */}
            <div className="pointer-events-none absolute -right-16 -top-16 w-64 h-64 rounded-full bg-white/10 blur-2xl" />
          </section>

          {/* One-platform pillars */}
          <section className="grid grid-cols-1 md:grid-cols-3 gap-3 fade-up">
            {PILLARS.map((p) => (
              <div key={p.k} className="feature-tile">
                <div className="text-sm font-semibold text-ink">{p.k}</div>
                <p className="text-[11px] text-ink-500 mt-1 leading-relaxed">{p.d}</p>
              </div>
            ))}
          </section>

          {/* Module cards */}
          <section className="fade-up">
            <div className="flex items-center justify-between mb-2">
              <div className="eyebrow text-ink-400">Demo modules</div>
              <div className="text-[11px] text-ink-400">{demos ? `${demos.length} demos` : ''}</div>
            </div>
            {error ? (
              <div className="card p-4 text-sm text-neg">Couldn’t load the demo suite: {error}</div>
            ) : !demos ? (
              <div className="text-sm text-ink-400 py-8">Loading demo suite…</div>
            ) : (
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                {demos.map((d) => <ModuleCard key={d.slug} demo={d} />)}
              </div>
            )}
          </section>
        </main>

        <footer className="shrink-0 px-6 py-2 border-t border-hair flex items-center justify-between text-[11px] text-ink-400">
          <span>Buy-Side Office of the CFO — Confidential · synthetic data</span>
          <WorkspaceLinks />
        </footer>
      </div>
    </div>
  )
}
