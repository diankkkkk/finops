import { useEffect, useRef, useState } from 'react'
import type { ModelInfo } from '../types'
import { InfoButton } from './InfoButton'

interface Props {
  models: ModelInfo[]
  selected: string
  onSelect: (name: string) => void
  /** Compact monospace variant for the Terminal view. */
  terminal?: boolean
}

/** Top-bar model selector. Governs the generative surfaces (note drafting and
 *  free-form agent answers) — Genie's text-to-SQL stays as-is. The model is a
 *  swappable component routed through Model Serving / the AI Gateway. */
export function ModelSelector({ models, selected, onSelect, terminal }: Props) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    function onDoc(e: MouseEvent) {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDoc)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const current = models.find((m) => m.name === selected) || models[0]

  return (
    <div className={`model-selector ${terminal ? 'term' : ''}`} ref={ref}>
      <InfoButton feature="ai-gateway" />
      <button
        className={`model-chip ${open ? 'active' : ''}`}
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="listbox"
        aria-expanded={open}
        disabled={models.length === 0}
      >
        <span className="model-chip-label">Model</span>
        <span className="model-chip-name">{current ? current.display : 'Loading…'}</span>
        <svg className="chev" viewBox="0 0 12 12" width="11" height="11" aria-hidden="true">
          <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>

      {open && (
        <div className="model-menu" role="listbox">
          <div className="model-menu-head">
            <span className="model-menu-eyebrow">Model Serving · AI Gateway</span>
            <span className="model-menu-sub">Routes note drafting through a governed interface</span>
          </div>
          {models.map((m) => (
            <button
              key={m.name}
              role="option"
              aria-selected={m.name === selected}
              className={`model-opt ${m.name === selected ? 'active' : ''}`}
              onClick={() => {
                onSelect(m.name)
                setOpen(false)
              }}
            >
              <span className="model-opt-main">
                <span className="model-opt-name">{m.display}</span>
                <span className="model-opt-provider">{m.provider}</span>
              </span>
              {m.name === selected && <CheckGlyph />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

function CheckGlyph() {
  return (
    <svg viewBox="0 0 14 14" width="13" height="13" aria-hidden="true" className="model-opt-check">
      <path d="M2.5 7.5 6 11l5.5-7.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
