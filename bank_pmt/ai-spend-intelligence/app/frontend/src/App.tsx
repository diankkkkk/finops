import { useEffect, useMemo, useState } from "react"
import { AlertTriangle, RefreshCw } from "lucide-react"
import { useDashboard } from "./hooks/useDashboard"
import { DashboardSkeleton } from "./components/Skeletons"
import { GenieDrawer } from "./components/GenieDrawer"
import { EmailModal, type EmailRequest } from "./components/EmailModal"
import { PersonaMenu } from "./components/PersonaMenu"
import { ThemeToggle } from "./components/ThemeToggle"
import { FilterBar } from "./components/FilterBar"
import { Sidebar, NAV } from "./components/Sidebar"
import {
  ExecSection, OpexSection, ProvidersSection, GenieSection, ControlSection,
  ReallocSection, ValueSection, WorkforceSection, RiskSection,
} from "./components/sections"
import { readPersona, writePersona } from "./lib/persona"
import { computeView, EMPTY_FILTERS, anyActive } from "./lib/filters"
import type { FilterState } from "./lib/types"

export default function App() {
  const { data: base, isLoading, error, refresh } = useDashboard()
  const [active, setActive] = useState("sec-exec")
  const [personaId, setPersonaId] = useState<string>(() => readPersona("cfo"))
  const [filters, setFilters] = useState<FilterState>({ ...EMPTY_FILTERS })
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [pendingQ, setPendingQ] = useState<string | null>(null)
  const [emailReq, setEmailReq] = useState<EmailRequest | null>(null)

  const data = useMemo(() => (base ? computeView(base, filters) : undefined), [base, filters])

  const persona = useMemo(() => {
    const list = base?.personas?.list || []
    return list.find((p) => p.id === personaId) || list[0]
  }, [base, personaId])
  const personaInsights = base?.personas?.insights?.[personaId] || base?.exec.insights || []

  function jumpTo(id: string) { document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }) }
  function askGenie(q: string) { setPendingQ(q); setDrawerOpen(true) }
  function openAssistant() { setPendingQ(null); setDrawerOpen(true) }
  function selectPersona(id: string) { setPersonaId(id); writePersona(id) }

  useEffect(() => { if (window.location.search.includes("open=assistant")) openAssistant() }, [])

  useEffect(() => {
    if (!base) return
    let ticking = false
    const pick = () => {
      ticking = false
      const line = 160 // just below the sticky topbar + filter bar
      let current = NAV[0].id
      for (const n of NAV) {
        const el = document.getElementById(n.id)
        if (el && el.getBoundingClientRect().top <= line) current = n.id
      }
      // bottom of page → last section
      if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4) current = NAV[NAV.length - 1].id
      setActive(current)
    }
    const onScroll = () => { if (!ticking) { ticking = true; requestAnimationFrame(pick) } }
    pick()
    window.addEventListener("scroll", onScroll, { passive: true })
    window.addEventListener("resize", onScroll)
    return () => { window.removeEventListener("scroll", onScroll); window.removeEventListener("resize", onScroll) }
  }, [base])

  const seedChips = persona?.chips || data?.genie.questions || []

  return (
    <div className="app">
      <div className="topbar">
        <div className="brand">
          <div className="logo">
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M12 3 3 7.5v9L12 21l9-4.5v-9L12 3Z" fill="#fff" opacity=".95" />
              <path d="M12 7 7 9.5 12 12l5-2.5L12 7Z" fill="#ff3621" />
              <path d="M7 13.5 12 16l5-2.5" stroke="#ff3621" strokeWidth="1.6" />
            </svg>
          </div>
          <div>
            <h1>AI Spend Intelligence</h1>
            <div className="tag">Optimize AI investment. Maximize business value.</div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          {base && (
            <div className="livepill" title={`Source: ${data?.source || base.source || "unity_catalog"}`}>
              <span className="dot" />
              <span className="lv">Live</span>
              {(data?.timestamp || base.timestamp) && <span className="ts">{data?.timestamp || base.timestamp}</span>}
            </div>
          )}
          {base?.personas?.list && (
            <PersonaMenu personas={base.personas.list} activeId={personaId} onSelect={selectPersona} />
          )}
          <ThemeToggle />
        </div>
      </div>

      <Sidebar active={active} onNavigate={jumpTo} onAssistant={openAssistant} genieUrl={data?.meta?.genie_url} />

      <main className="main">
        {error && !base ? (
          <div className="errstate" role="alert">
            <div className="eicon"><AlertTriangle size={26} /></div>
            <h2>Couldn't load the dashboard</h2>
            <p>The governed spend data didn't come back from the server. This is usually transient — check the SQL warehouse is running, then retry.</p>
            <button className="gbtn" onClick={() => refresh()}><RefreshCw size={14} /> Retry</button>
          </div>
        ) : isLoading || !base || !data ? (
          <DashboardSkeleton />
        ) : (
          <>
            <div className="filterbar-sticky">
              <FilterBar base={base} filters={filters} onChange={setFilters} />
              {anyActive(filters) && (
                <div className="filter-note">
                  Showing a filtered slice — every KPI, chart and table below is recomputed client-side (ratios re-derived, not averaged).
                </div>
              )}
            </div>
            <ExecSection
              kpis={data.kpis} insights={personaInsights} onJump={jumpTo} onAsk={askGenie}
              kpiOrder={persona?.kpi_order || []} kpiHot={persona?.kpi_hot || []}
              personaName={persona?.name || ""} personaRole={persona?.role || ""}
            />
            <OpexSection opex={data.opex} onJump={jumpTo} />
            <ProvidersSection providers={data.providers} activeProvider={data.activeProvider} />
            <GenieSection genie={{ questions: seedChips, answers: [] }} onAsk={askGenie} />
            <ControlSection control={data.control} onEmail={setEmailReq} />
            <ReallocSection realloc={data.realloc} />
            <ValueSection value={data.value} />
            <WorkforceSection workforce={data.workforce} />
            <RiskSection risk={data.risk} onEmail={setEmailReq} />
            <div className="note">
              AI Spend Intelligence · governed synthetic totals from finance_hub.ai_tokenomics blended with provider / surface mix
              and gateway telemetry from the Databricks system tables. Persona, filters, Genie streaming and action emails are all fully interactive.
            </div>
          </>
        )}
      </main>

      <GenieDrawer open={drawerOpen} onClose={() => setDrawerOpen(false)} seedQuestions={seedChips}
        pendingQuestion={pendingQ} onConsumed={() => setPendingQ(null)} />
      <EmailModal req={emailReq} onClose={() => setEmailReq(null)} />
    </div>
  )
}
