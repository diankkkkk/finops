import { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { api } from '../api'
import { useAppConfig, brandSlug } from '../useAppConfig'
import type { Brief, BriefSummary, ModelInfo } from '../types'
import { InfoButton } from './InfoButton'
import { downloadThreadPdf } from './geniePdf'

interface Props {
  model: string
  models: ModelInfo[]
}

type Mode = 'library' | 'create' | 'view'


// One-click starting points so a brief can be created in the demo without typing.
const SUGGESTED: { label: string; context: string; scope: string }[] = [
  {
    label: 'Quarter-end demand review',
    context:
      'Quarter-end demand brief for the desk: where client demand is concentrated across asset classes, where it is trending into next quarter using the forward forecast, the most material shifts, and the top cross-sell whitespace to action.',
    scope: 'Rates, Metals, Listed Derivatives',
  },
  {
    label: 'EM FX & rates focus',
    context:
      'Focus on EM FX and rates demand: momentum over the last quarter, which client segments are driving it, and where peers show whitespace we should pitch.',
    scope: 'EM FX, Rates',
  },
  {
    label: 'Hedge-fund coverage prep',
    context:
      'Prep for hedge-fund coverage calls: summarize demand and flow for the segment, flag the highest-propensity cross-sell whitespace, and note any names where activity is shifting.',
    scope: 'Hedge Fund segment',
  },
]

function fmtDate(ts: string | null): string {
  if (!ts) return ''
  const d = new Date(ts.replace(' ', 'T'))
  if (isNaN(d.getTime())) return ts
  return d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

/** Brief Studio — a separate-but-connected segment for creating and managing
 *  governed market & demand briefs. Prior briefs are persisted to a Unity
 *  Catalog Volume and listed from the brief_library table. */
export function BriefStudio({ model, models }: Props) {
  const [mode, setMode] = useState<Mode>('library')
  const [list, setList] = useState<BriefSummary[]>([])
  const [listLoading, setListLoading] = useState(true)

  // Create-flow form state.
  const [formModel, setFormModel] = useState(model)
  const [context, setContext] = useState('')
  const [scope, setScope] = useState('')
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Active brief being viewed.
  const [active, setActive] = useState<Brief | null>(null)
  const [viewLoading, setViewLoading] = useState(false)

  // Deployment config (brand + governed-artifact volume path), resolved from the
  // backend so nothing is baked into the build.
  const cfg = useAppConfig()
  const volumeRoot = cfg?.volume_root || ''
  const brand = cfg?.brand_name || 'Research'

  const modelOf = (name: string) => models.find((m) => m.name === name)?.display || name

  function refresh() {
    setListLoading(true)
    api
      .briefs()
      .then(setList)
      .catch(console.error)
      .finally(() => setListLoading(false))
  }

  useEffect(() => {
    refresh()
  }, [])

  // Keep the create-form model in sync with the top-bar selection when opening.
  function openCreate() {
    setFormModel(model)
    setContext('')
    setScope('')
    setError(null)
    setMode('create')
  }

  function openBrief(briefId: string) {
    setMode('view')
    setActive(null)
    setViewLoading(true)
    api
      .brief(briefId)
      .then(setActive)
      .catch(console.error)
      .finally(() => setViewLoading(false))
  }

  function generate() {
    setGenerating(true)
    setError(null)
    api
      .generateStudioBrief(formModel, context, scope)
      .then((b) => {
        setActive(b)
        setMode('view')
        refresh()
      })
      .catch((e) => setError(String(e)))
      .finally(() => setGenerating(false))
  }

  function downloadPdf(b: Brief) {
    downloadThreadPdf(
      [{ question: b.title, answer: b.body }],
      `${brand} — ${b.title}`,
      `${brandSlug(brand)}-brief-${b.brief_id}.pdf`,
    )
  }

  return (
    <section className="block bs">
      <div className="di-headrow">
        <h2 className="block-title">
          Brief Studio
          <InfoButton feature="ai-gateway" />
        </h2>
        <span className="di-window">
          Governed market &amp; demand briefs · saved to Unity Catalog
        </span>
      </div>

      {/* ---- LIBRARY ---- */}
      {mode === 'library' && (
        <>
          <div className="bs-libbar">
            <p className="bs-intro">
              Prior briefs are governed artifacts, saved to the Unity Catalog volume{' '}
              <code>{volumeRoot}</code> and catalogued in <code>brief_library</code>.
            </p>
            <button className="btn accent" onClick={openCreate}>
              New brief
            </button>
          </div>

          {listLoading && (
            <div className="loading"><span className="spinner" /> Loading saved briefs…</div>
          )}

          {!listLoading && list.length === 0 && (
            <div className="panel bs-empty">
              <h3>No briefs yet</h3>
              <p>
                Create the first market &amp; demand brief — pick a model, add focus, and it will be
                generated live and saved to Unity Catalog for the desk to revisit.
              </p>
              <button className="btn accent" onClick={openCreate}>Create the first brief</button>
            </div>
          )}

          {!listLoading && list.length > 0 && (
            <div className="bs-grid">
              {list.map((b) => (
                <button key={b.brief_id} className="bs-card" onClick={() => openBrief(b.brief_id)}>
                  <div className="bs-card-title">{b.title}</div>
                  <div className="bs-card-meta">
                    <span className="bs-tag model">{modelOf(b.model)}</span>
                    {b.scope ? <span className="bs-tag">{b.scope}</span> : null}
                  </div>
                  <div className="bs-card-foot">
                    <span>{fmtDate(b.created_ts)}</span>
                    {b.created_by ? <span className="bs-by">{b.created_by}</span> : null}
                  </div>
                </button>
              ))}
            </div>
          )}
        </>
      )}

      {/* ---- CREATE ---- */}
      {mode === 'create' && (
        <div className="panel bs-create">
          <div className="bs-create-head">
            <h3>New brief<span className="di-sub">Generated live and saved to Unity Catalog</span></h3>
            <button className="btn sm" onClick={() => setMode('library')}>Back to library</button>
          </div>

          <div className="bs-suggest">
            <span className="bs-field-label">Suggested — click to fill, then Generate</span>
            <div className="bs-suggest-chips">
              {SUGGESTED.map((s) => (
                <button
                  key={s.label}
                  type="button"
                  className="bs-suggest-chip"
                  onClick={() => { setContext(s.context); setScope(s.scope) }}
                  disabled={generating}
                >
                  {s.label}
                </button>
              ))}
            </div>
          </div>

          <label className="bs-field">
            <span className="bs-field-label">Model</span>
            <select
              className="bs-select"
              value={formModel}
              onChange={(e) => setFormModel(e.target.value)}
              disabled={generating || models.length === 0}
            >
              {models.map((m) => (
                <option key={m.name} value={m.name}>{m.display} · {m.provider}</option>
              ))}
            </select>
            <span className="bs-field-hint">Routed through Databricks Model Serving · model-agnostic</span>
          </label>

          <label className="bs-field">
            <span className="bs-field-label">Additional context</span>
            <textarea
              className="bs-textarea"
              rows={4}
              placeholder="e.g. focus on EM FX and rates demand into quarter-end; framing for a hedge-fund coverage review"
              value={context}
              onChange={(e) => setContext(e.target.value)}
              disabled={generating}
            />
          </label>

          <label className="bs-field">
            <span className="bs-field-label">Scope <span className="bs-opt">optional</span></span>
            <input
              className="bs-input"
              placeholder="e.g. Rates, EM FX, Commodities — asset classes or theme to emphasize"
              value={scope}
              onChange={(e) => setScope(e.target.value)}
              disabled={generating}
            />
          </label>

          {error && <div className="note-gen-error">Generation failed: {error}</div>}

          <div className="bs-create-actions">
            <button className="btn accent" onClick={generate} disabled={generating}>
              {generating ? `Generating with ${modelOf(formModel)}…` : 'Generate'}
            </button>
            <span className="bs-field-hint">
              Grounded on live demand &amp; the forward ai_forecast, then saved to the briefs volume.
            </span>
          </div>

          {generating && (
            <div className="loading"><span className="spinner" /> Generating with {modelOf(formModel)}…</div>
          )}
        </div>
      )}

      {/* ---- VIEW ---- */}
      {mode === 'view' && (
        <div className="bs-view">
          <div className="bs-view-bar">
            <button className="btn sm" onClick={() => setMode('library')}>Back to library</button>
            {active && (
              <button className="btn sm accent" onClick={() => downloadPdf(active)}>Download PDF</button>
            )}
          </div>

          {viewLoading && (
            <div className="loading"><span className="spinner" /> Loading brief…</div>
          )}

          {!viewLoading && active && (
            <div className="panel bs-doc">
              <h3 className="bs-doc-title">{active.title}</h3>
              <div className="bs-doc-meta">
                <span className="bs-tag model">{modelOf(active.model)}</span>
                {active.scope ? <span className="bs-tag">Scope: {active.scope}</span> : null}
                <span className="bs-doc-date">{fmtDate(active.created_ts)}</span>
                {active.created_by ? <span className="bs-by">{active.created_by}</span> : null}
              </div>
              {active.context ? (
                <div className="bs-doc-context">
                  <span className="bs-doc-context-label">Context</span> {active.context}
                </div>
              ) : null}
              <div className="bs-doc-path">
                Saved to Unity Catalog: <code>{active.volume_path}</code>
              </div>
              <div className="note-body bs-doc-body">
                <ReactMarkdown>{active.body}</ReactMarkdown>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
