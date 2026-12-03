import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { api } from '../api'
import type { DraftNote, ModelInfo } from '../types'

interface Props {
  note: DraftNote | null
  loading: boolean
  onClose: () => void
  /** Company the drawer is showing — enables live, model-routed regeneration. */
  companyId: string | null
  model: string
  models: ModelInfo[]
}

export function NoteDrawer({ note, loading, onClose, companyId, model, models }: Props) {
  const [live, setLive] = useState<DraftNote | null>(null)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const modelDisplay = models.find((m) => m.name === model)?.display || model
  const shown = live || note
  const isLive = !!live || !!shown?.live

  async function regenerate() {
    if (!companyId || generating) return
    setGenerating(true)
    setError(null)
    try {
      const result = await api.generateNote(companyId, model)
      setLive(result)
    } catch (e) {
      setError(String(e))
    } finally {
      setGenerating(false)
    }
  }

  const eyebrow = isLive
    ? `Generated live · ${modelDisplay}`
    : 'Cached draft · ready instantly'

  return (
    <div className="overlay" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <div>
            <div className="drawer-eyebrow">{eyebrow}</div>
            <h2 className="drawer-title">{loading ? 'Loading…' : shown?.title}</h2>
          </div>
          <button className="drawer-close" onClick={onClose} aria-label="Close">×</button>
        </div>

        {companyId && (
          <div className="note-gen-bar">
            <button
              className="btn primary sm"
              onClick={regenerate}
              disabled={generating || loading}
            >
              {generating
                ? `Generating with ${modelDisplay}…`
                : isLive
                  ? `Regenerate with ${modelDisplay}`
                  : `Draft with ${modelDisplay}`}
            </button>
            <span className="note-gen-hint">
              Routed through Databricks Model Serving · {modelDisplay}
            </span>
          </div>
        )}

        {error && <div className="note-gen-error">Generation failed: {error}</div>}

        {(loading || generating) && (
          <div className="loading">
            <span className="spinner" />{' '}
            {generating ? `Generating with ${modelDisplay}…` : 'Retrieving note…'}
          </div>
        )}

        {!generating && shown && (
          <>
            <div className="note-meta">
              {shown.note_id} · analyst {shown.analyst_id}
              {shown.created_ts ? ` · ${shown.created_ts.slice(0, 10)}` : ''}
            </div>
            <div className="note-body">
              <ReactMarkdown>{shown.body}</ReactMarkdown>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
