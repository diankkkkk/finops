import ReactMarkdown from 'react-markdown'
import type { GeneratedDoc, ModelInfo } from '../types'

interface Props {
  doc: GeneratedDoc | null
  loading: boolean
  error: string | null
  eyebrow: string
  fallbackTitle: string
  onClose: () => void
  onRegenerate: () => void
  model: string
  models: ModelInfo[]
}

/** Shared slide-over for live, model-routed generated documents (demand brief,
 *  client outreach). Renders markdown and exposes a regenerate control wired to
 *  the top-bar model selector. */
export function GeneratedDocDrawer({
  doc,
  loading,
  error,
  eyebrow,
  fallbackTitle,
  onClose,
  onRegenerate,
  model,
  models,
}: Props) {
  const modelDisplay = models.find((m) => m.name === model)?.display || model

  return (
    <div className="overlay" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <div>
            <div className="drawer-eyebrow">{eyebrow} · {modelDisplay}</div>
            <h2 className="drawer-title">{loading ? 'Generating…' : doc?.title || fallbackTitle}</h2>
          </div>
          <button className="drawer-close" onClick={onClose} aria-label="Close">×</button>
        </div>

        <div className="note-gen-bar">
          <button className="btn primary sm" onClick={onRegenerate} disabled={loading}>
            {loading ? `Generating with ${modelDisplay}…` : `Regenerate with ${modelDisplay}`}
          </button>
          <span className="note-gen-hint">Routed through Databricks Model Serving · {modelDisplay}</span>
        </div>

        {error && <div className="note-gen-error">Generation failed: {error}</div>}

        {loading && (
          <div className="loading"><span className="spinner" /> Generating with {modelDisplay}…</div>
        )}

        {!loading && doc && (
          <div className="note-body">
            <ReactMarkdown>{doc.body}</ReactMarkdown>
          </div>
        )}
      </div>
    </div>
  )
}
