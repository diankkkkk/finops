import React, { useState, useEffect } from 'react'
import Home from './views/Home.jsx'
import Financials from './views/Financials.jsx'
import Reforecast from './views/Reforecast.jsx'
import InvestorDay from './views/InvestorDay.jsx'
import AskMeridian from './views/AskMeridian.jsx'
import Agent from './views/Agent.jsx'
import Tour from './components/Tour.jsx'
import WorkspaceLinks from './components/WorkspaceLinks.jsx'
import { prefetch } from './lib/useData.js'
import { IconGrid, IconLedger, IconTrend, IconReport, IconChat, IconSpark } from './components/icons.jsx'

// The read-only endpoints behind the tabs a user visits first. Warmed in the background a
// beat after the app mounts (once Home's own fetches are in flight) so the first click into
// Financials / Forecast lands on already-cached data instead of a cold warehouse query.
const PREFETCH_PATHS = [
  '/api/home/metrics', '/api/home/digest', '/api/home/briefing', '/api/home/full-brief',
  '/api/pnl/monthly-detail', '/api/cockpit/kpis', '/api/cockpit/trend',
  '/api/financials/balance-sheet', '/api/financials/cash-flow',
  '/api/scenarios', '/api/investor-day/trajectory',
]

const NAV = [
  { section: 'HOME', items: [
    { id: 'home', label: 'Command Center', el: Home, icon: IconGrid, subtitle: 'What you need to know this morning' },
  ]},
  { section: 'MONITOR', items: [
    { id: 'pnl', label: 'Financials', el: Financials, icon: IconLedger, subtitle: 'P&L · Balance Sheet · Cash Flow' },
  ]},
  { section: 'PLAN', items: [
    { id: 'reforecast', label: 'Forecast & Scenarios', el: Reforecast, icon: IconTrend, subtitle: 'ai_forecast() · living forecast + firm scenarios' },
  ]},
  { section: 'REPORT', items: [
    { id: 'investorday', label: 'Investor Day Studio', el: InvestorDay, icon: IconReport, subtitle: 'Agent-orchestrated · multi-year targets + doc' },
  ]},
  { section: 'ASK', items: [
    { id: 'ask', label: 'Ask Meridian', el: AskMeridian, icon: IconChat, subtitle: 'Genie · natural language' },
    { id: 'agent', label: 'Autonomous Finance', el: Agent, icon: IconSpark, subtitle: 'FP&A Agent · art of the possible' },
  ]},
]

const ALL = NAV.flatMap((g) => g.items)

export default function App() {
  const [active, setActive] = useState('home')
  const [tourStep, setTourStep] = useState(null)   // null = tour closed; else 0-based step
  const [user, setUser] = useState({ name: 'Dana Ruiz', initials: 'DR' })
  const current = ALL.find((i) => i.id === active)
  const View = current.el

  // Signed-in Databricks user (from the Apps identity headers); falls back to the demo persona.
  useEffect(() => {
    fetch('/api/me').then((r) => r.json())
      .then((u) => u?.name && setUser(u)).catch(() => {})
  }, [])

  // Warm the common tabs in the background so navigation feels instant.
  useEffect(() => {
    const t = setTimeout(() => prefetch(PREFETCH_PATHS), 800)
    return () => clearTimeout(t)
  }, [])

  return (
    <div className="flex h-full">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 bg-surface flex flex-col border-r border-hair">
        <div className="px-5 py-4 border-b border-hair">
          <div className="text-base font-bold text-ink">FP&A</div>
          <div className="text-[11px] text-ink-400">Powered by Databricks</div>
        </div>
        <nav className="flex-1 overflow-y-auto py-3">
          {NAV.map((group) => (
            <div key={group.section} className="mb-4">
              <div className="px-5 mb-1 eyebrow text-ink-400">{group.section}</div>
              {group.items.map((item) => {
                const Icon = item.icon
                return (
                  <button
                    key={item.id}
                    className={`nav-item ${active === item.id ? 'nav-item-active' : ''}`}
                    onClick={() => setActive(item.id)}
                  >
                    {Icon && <Icon />}
                    {item.label}
                  </button>
                )
              })}
            </div>
          ))}
        </nav>
        <div className="px-5 py-3 border-t border-hair flex items-center gap-3">
          <div className="w-8 h-8 rounded-full bg-brand-100 text-brand-800 flex items-center justify-center text-xs font-semibold shrink-0">{user.initials}</div>
          <div className="min-w-0">
            <div className="text-sm font-medium text-ink truncate">{user.name}</div>
            <div className="text-[11px] text-ink-400 truncate">{user.email || 'VP, FP&A · Office of the CFO'}</div>
          </div>
        </div>
      </aside>

      {/* Main */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-[52px] shrink-0 bg-surface border-b border-hair flex items-center justify-between px-6">
          <div className="flex items-center gap-3">
            <h1 className="text-base font-bold text-ink">{current.label}</h1>
          </div>
          <button onClick={() => setTourStep(0)}
                  className="flex items-center gap-1.5 rounded-ctl border border-brand-200 bg-brand-50 text-brand-700 px-3 py-1.5 text-xs font-semibold hover:bg-brand-100 transition">
            <span>✦</span> Take a tour
          </button>
        </header>
        <main className="flex-1 overflow-y-auto p-6">
          <View onNavigate={setActive} user={user} />
        </main>
        <footer className="shrink-0 px-6 py-2 border-t border-hair flex items-center justify-between text-[11px] text-ink-400">
          <span>Meridian Capital, L.P. — Confidential · synthetic data</span>
          <WorkspaceLinks />
        </footer>
      </div>

      {tourStep !== null && (
        <Tour step={tourStep} onNavigate={setActive} onStep={setTourStep} onClose={() => setTourStep(null)} />
      )}
    </div>
  )
}
