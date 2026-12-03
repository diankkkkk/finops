import { useEffect, useState } from 'react'
import { api } from './api'
import { useBrand } from './useAppConfig'
import type {
  Alert,
  CompanyDetail as Detail,
  CoveredRow,
  DraftNote,
  GeneratedDoc,
  ModelInfo,
  ScorecardRow,
} from './types'
import { CoveredList } from './components/CoveredList'
import { CompanyDetail } from './components/CompanyDetail'
import { NoteDrawer } from './components/NoteDrawer'
import { GenieChat } from './components/GenieChat'
import { MarketPulse } from './components/MarketPulse'
import { Landing } from './components/Landing'
import { Identity } from './components/Identity'
import { AmbientField } from './components/AmbientField'
import { ViewToggle, type View } from './components/ViewToggle'
import { ModelSelector } from './components/ModelSelector'
import { TerminalView } from './components/TerminalView'
import { DemandIntelligence } from './components/DemandIntelligence'
import { Opportunities } from './components/Opportunities'
import { Governance } from './components/Governance'
import { BriefStudio } from './components/BriefStudio'
import { GeneratedDocDrawer } from './components/GeneratedDocDrawer'
import { SectionNav, type Section } from './components/SectionNav'
import { BrandMark } from './components/BrandMark'

const ANALYST = 'AN001'
const VIEW_KEY = 'rw.view'
const MODEL_KEY = 'rw.model'

function initialView(): View {
  const v = (typeof localStorage !== 'undefined' && localStorage.getItem(VIEW_KEY)) as View | null
  return v === 'terminal' || v === 'intelligence' ? v : 'intelligence'
}

export default function App() {
  const brand = useBrand()
  useEffect(() => {
    document.title = `${brand} Research Intelligence`
  }, [brand])
  const [entered, setEntered] = useState(false)
  const [view, setView] = useState<View>(initialView)
  const [section, setSection] = useState<Section>('demand')
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [covered, setCovered] = useState<CoveredRow[]>([])
  const [scorecard, setScorecard] = useState<Record<string, ScorecardRow>>({})
  const [selected, setSelected] = useState<string | null>(null)
  const [detail, setDetail] = useState<Detail | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [note, setNote] = useState<DraftNote | null>(null)
  const [noteOpen, setNoteOpen] = useState(false)
  const [noteLoading, setNoteLoading] = useState(false)
  const [noteCompanyId, setNoteCompanyId] = useState<string | null>(null)

  // Live, model-routed generated documents (demand brief + client outreach).
  const [genDoc, setGenDoc] = useState<GeneratedDoc | null>(null)
  const [genOpen, setGenOpen] = useState(false)
  const [genLoading, setGenLoading] = useState(false)
  const [genError, setGenError] = useState<string | null>(null)
  const [genKind, setGenKind] = useState<'brief' | 'outreach'>('brief')
  const [genAccount, setGenAccount] = useState<string | null>(null)

  // Model abstraction — the swappable component governing generative surfaces.
  const [models, setModels] = useState<ModelInfo[]>([])
  const [model, setModel] = useState<string>(
    () => (typeof localStorage !== 'undefined' && localStorage.getItem(MODEL_KEY)) || '',
  )

  // Research Agent bottom sheet — closed by default. `genieSeed` carries a
  // contextual question (e.g. from "Ask about <Company>") that the sheet
  // auto-sends once when opened.
  const [genieOpen, setGenieOpen] = useState(false)
  const [genieSeed, setGenieSeed] = useState<string | null>(null)

  useEffect(() => {
    // Prefetch so the workspace is fully populated the instant the user enters.
    api.alerts().then(setAlerts).catch(console.error)
    api.covered(ANALYST).then(setCovered).catch(console.error)
    api
      .scorecard()
      .then((rows) =>
        setScorecard(Object.fromEntries(rows.map((r) => [r.company_id, r]))),
      )
      .catch(console.error)
    api
      .models()
      .then((resp) => {
        setModels(resp.models)
        setModel((cur) =>
          cur && resp.models.some((m) => m.name === cur) ? cur : resp.default,
        )
      })
      .catch(console.error)
  }, [])

  useEffect(() => {
    try { localStorage.setItem(VIEW_KEY, view) } catch { /* ignore */ }
  }, [view])

  useEffect(() => {
    if (model) try { localStorage.setItem(MODEL_KEY, model) } catch { /* ignore */ }
  }, [model])

  // Close the deep-dive on Escape for keyboard accessibility.
  useEffect(() => {
    if (!selected) return
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') closeDetail()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [selected])

  function selectCompany(companyId: string) {
    setSelected(companyId)
    setDetail(null)
    setDetailLoading(true)
    api
      .company(companyId)
      .then(setDetail)
      .catch(console.error)
      .finally(() => setDetailLoading(false))
  }

  function closeDetail() {
    setSelected(null)
    setDetail(null)
  }

  // Open the Research Agent pre-seeded with a contextual question about a
  // company; the sheet auto-sends it once. A timestamp suffix keeps each ask a
  // distinct seed so re-asking the same name fires again.
  function askAbout(companyName: string) {
    // Seed a flow/demand question the Research Agent (over the trade data) answers
    // cleanly — it complements the filings summary already on the page.
    setGenieSeed(`How is our client flow and demand trending for ${companyName}?`)
    setGenieOpen(true)
  }

  // Manual Research Agent open (launcher / terminal): no seed, so nothing is
  // auto-sent and the user drives the conversation.
  function openGenie() {
    setGenieSeed(null)
    setGenieOpen(true)
  }

  function openNote(companyId: string | null, noteId: string) {
    setNoteOpen(true)
    setNote(null)
    setNoteCompanyId(companyId)
    setNoteLoading(true)
    api
      .note(noteId)
      .then(setNote)
      .catch(console.error)
      .finally(() => setNoteLoading(false))
  }

  function generateBrief() {
    setGenKind('brief')
    setGenAccount(null)
    setGenOpen(true)
    setGenDoc(null)
    setGenError(null)
    setGenLoading(true)
    api
      .generateBrief(model)
      .then(setGenDoc)
      .catch((e) => setGenError(String(e)))
      .finally(() => setGenLoading(false))
  }

  function generateOutreach(accountId: string) {
    setGenKind('outreach')
    setGenAccount(accountId)
    setGenOpen(true)
    setGenDoc(null)
    setGenError(null)
    setGenLoading(true)
    api
      .generateOutreach(accountId, model)
      .then(setGenDoc)
      .catch((e) => setGenError(String(e)))
      .finally(() => setGenLoading(false))
  }

  function regenerate() {
    if (genKind === 'brief') generateBrief()
    else if (genAccount) generateOutreach(genAccount)
  }

  const hero = alerts[0]

  if (!entered) {
    return <Landing onEnter={() => setEntered(true)} />
  }

  const noteDrawer = noteOpen && (
    <NoteDrawer
      note={note}
      loading={noteLoading}
      onClose={() => setNoteOpen(false)}
      companyId={noteCompanyId}
      model={model}
      models={models}
    />
  )

  const genDrawer = genOpen && (
    <GeneratedDocDrawer
      doc={genDoc}
      loading={genLoading}
      error={genError}
      eyebrow={genKind === 'brief' ? 'Generated live · demand brief' : 'Generated live · outreach draft'}
      fallbackTitle={genKind === 'brief' ? 'Market & Demand Intelligence — Brief' : 'Outreach draft'}
      onClose={() => setGenOpen(false)}
      onRegenerate={regenerate}
      model={model}
      models={models}
    />
  )

  if (view === 'terminal') {
    return (
      <div className="term-shell">
        <div className="term-topbar">
          <div className="term-brand">
            <span className="term-brand-mark">{'>_'}</span>
            <span className="term-brand-name">{brand.toUpperCase()} RESEARCH</span>
          </div>
          <div className="term-topbar-right">
            <ViewToggle view={view} onChange={setView} />
            <ModelSelector models={models} selected={model} onSelect={setModel} terminal />
            <Identity />
          </div>
        </div>
        <TerminalView
          covered={covered}
          scorecard={scorecard}
          alert={hero}
          selected={selected}
          detail={detail}
          detailLoading={detailLoading}
          onSelect={selectCompany}
          onDraftNote={openNote}
          onDraftOutreach={(accountId) => generateOutreach(accountId)}
          model={model}
          models={models}
        />
        {noteDrawer}
        {genDrawer}
      </div>
    )
  }

  return (
    <div className="ws-shell">
      <div className="ws-ambient">
        <AmbientField dense={false} />
      </div>
      <div className="app app-enter">
        <div className="topbar">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true"><BrandMark size={32} /></span>
            <span className="brand-text">
              <span className="brand-title">Research Workspace</span>
              <span className="sub">Market &amp; Demand Intelligence</span>
            </span>
          </div>
          <div className="topbar-right">
            <ViewToggle view={view} onChange={setView} />
            <ModelSelector models={models} selected={model} onSelect={setModel} />
            <Identity />
          </div>
        </div>

        <MarketPulse covered={covered} />

        <SectionNav active={section} onChange={setSection} />

        <div className="ws-main">
          <div className="ws-content">
            {section === 'demand' && <DemandIntelligence />}

            {section === 'opportunities' && (
              <Opportunities onDraftOutreach={(accountId) => generateOutreach(accountId)} />
            )}

            {section === 'governance' && <Governance />}

            {section === 'briefs' && (
              <BriefStudio model={model} models={models} />
            )}

            {section === 'coverage' && (
              <section className="block cov-section">
                <div className="di-headrow">
                  <h2 className="block-title">Company research</h2>
                </div>
                <p className="cov-purpose">
                  Deep research on your covered names — grounded in their latest
                  public filings and your own client flow. Pick a name to read a
                  crisp synthesis, then ask or draft from it.
                </p>

                {hero && (
                  <button
                    className="cov-flag-chip"
                    onClick={() => selectCompany(hero.entity_id)}
                  >
                    <span className="cov-flag-dot" aria-hidden="true" />
                    <span className="cov-flag-count">1 name flagged</span>
                    <span className="cov-flag-name">{hero.entity_name}</span>
                    <span className="cov-flag-go" aria-hidden="true">→</span>
                  </button>
                )}

                <CoveredList
                  rows={covered}
                  scorecard={scorecard}
                  selectedId={selected}
                  onSelect={selectCompany}
                />
              </section>
            )}
          </div>
        </div>

        <GenieChat open={genieOpen} onOpen={openGenie} onClose={() => setGenieOpen(false)} seed={genieSeed} />

        {selected && (
          <CompanyDetail
            detail={detail}
            loading={detailLoading}
            onDraftNote={(noteId) => openNote(selected, noteId)}
            onAsk={askAbout}
            onClose={closeDetail}
          />
        )}

        {noteDrawer}
        {genDrawer}
      </div>
    </div>
  )
}
