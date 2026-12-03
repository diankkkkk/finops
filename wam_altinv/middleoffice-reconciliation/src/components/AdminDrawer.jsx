import { useState, useEffect } from 'react'

export default function AdminDrawer({ isOpen, onClose, theme = 'dark', onThemeChange, pipelineUrl }) {
  const [aiModel, setAiModel] = useState(null)
  const [aiModels, setAiModels] = useState([])

  // Fetch current AI model on mount
  useEffect(() => {
    const fetchAiModel = async () => {
      try {
        const res = await fetch('/data/ai-model')
        if (!res.ok) return
        const data = await res.json()
        setAiModel(data.active)
        if (Array.isArray(data.models)) {
          setAiModels(data.models)
        }
      } catch (err) {
        console.error('AI model fetch error:', err)
      }
    }
    fetchAiModel()
  }, [])

  const handleAiModelChange = async (modelId) => {
    try {
      const res = await fetch(`/data/ai-model?model=${modelId}`, { method: 'POST' })
      if (!res.ok) throw new Error('Model change failed')
      setAiModel(modelId)
    } catch (err) {
      console.error('AI model change error:', err)
      alert('Failed to change AI model')
    }
  }

  return (
    <>
      {/* Scrim */}
      {isOpen && (
        <div
          className="admin-scrim"
          onClick={onClose}
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(3,8,16,.45)',
            zIndex: 199
          }}
        />
      )}

      {/* Drawer */}
      <div
        className="admin-drawer"
        style={{
          position: 'fixed',
          right: 0,
          top: 0,
          bottom: 0,
          width: '320px',
          background: 'var(--panel)',
          backdropFilter: 'blur(22px)',
          WebkitBackdropFilter: 'blur(22px)',
          borderLeft: '1px solid var(--line)',
          boxShadow: '-10px 0 30px rgba(0,0,0,.3)',
          zIndex: 200,
          display: 'flex',
          flexDirection: 'column',
          transform: isOpen ? 'translateX(0)' : 'translateX(320px)',
          transition: 'transform 0.3s cubic-bezier(0.4,0,0.2,1)',
          padding: '18px',
          gap: '18px',
          overflowY: 'auto'
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
          <div style={{ fontSize: '13px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '1px', color: 'var(--txt)' }}>
            Admin
          </div>
          <button
            onClick={onClose}
            style={{
              background: 'none',
              border: 'none',
              fontSize: '18px',
              cursor: 'pointer',
              color: 'var(--muted)',
              padding: 0
            }}
          >
            ✕
          </button>
        </div>

        {/* Appearance: Dark / Light theme */}
        {onThemeChange && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.8px', color: 'var(--muted)' }}>
              Appearance
            </div>
            <div style={{ display: 'flex', gap: '6px', padding: '4px', background: 'var(--card)', border: '1px solid var(--line)', borderRadius: '9px' }}>
              {[['dark', '◐  Dark'], ['light', '☀  Light']].map(([val, label]) => {
                const active = theme === val
                return (
                  <button
                    key={val}
                    onClick={() => onThemeChange(val)}
                    aria-pressed={active}
                    style={{
                      flex: 1,
                      padding: '8px 10px',
                      background: active ? 'var(--accent)' : 'transparent',
                      border: 'none',
                      borderRadius: '7px',
                      color: active ? 'var(--on-accent)' : 'var(--muted)',
                      fontSize: '12px',
                      fontWeight: 600,
                      cursor: 'pointer',
                      fontFamily: 'var(--sans)',
                      transition: 'background .15s, color .15s',
                    }}
                  >
                    {label}
                  </button>
                )
              })}
            </div>
          </div>
        )}

        {/* The Trading Day (Restart / Skip to Close) and Clock Control (Pause) sections
            were removed 2026-09-29. They belonged to the old fixed-day, accelerated,
            looped-replay model. The app now streams 24/7 in real ET time (the clock is
            derived from the data's max(trade_ts) and rolls over automatically at ET
            midnight), so there is nothing to restart, no close to skip to, and the
            producer can't be paused from the app — those buttons were no-ops. */}

        {/* AI Model selector */}
        {aiModels.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.8px', color: 'var(--muted)' }}>
              AI Model
            </div>
            <select
              value={aiModel || ''}
              onChange={(e) => handleAiModelChange(e.target.value)}
              style={{
                padding: '8px 10px',
                background: 'var(--card)',
                border: '1px solid var(--line)',
                borderRadius: '8px',
                color: 'var(--txt)',
                fontSize: '12px',
                cursor: 'pointer'
              }}
            >
              {/* Bucketed proprietary vs open-source; fall back to a flat list if
                  the backend didn't tag categories. */}
              {(() => {
                const prop = aiModels.filter(m => m.category === 'proprietary')
                const oss = aiModels.filter(m => m.category === 'open-source')
                if (!prop.length && !oss.length) {
                  return aiModels.map(m => <option key={m.id} value={m.id}>{m.label}</option>)
                }
                return <>
                  {prop.length > 0 && (
                    <optgroup label="Proprietary">
                      {prop.map(m => <option key={m.id} value={m.id}>{m.label}</option>)}
                    </optgroup>
                  )}
                  {oss.length > 0 && (
                    <optgroup label="Open source">
                      {oss.map(m => <option key={m.id} value={m.id}>{m.label}</option>)}
                    </optgroup>
                  )}
                </>
              })()}
            </select>
          </div>
        )}

        {/* Demo: presenter links. The pipeline URL is resolved per deployment by the
            backend (/data/links), so the row hides itself if it can't be resolved.
            The script is a static page shipped with the app (public/demo-script.html). */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.8px', color: 'var(--muted)' }}>
            Demo
          </div>
          {pipelineUrl && (
            <a className="admin-link" href={pipelineUrl} target="_blank" rel="noopener noreferrer">
              <span className="admin-link-text">
                <span className="admin-link-title">Pipeline</span>
                <span className="admin-link-sub">Lakeflow graph</span>
              </span>
              <span className="admin-link-go" aria-hidden="true">↗</span>
            </a>
          )}
          <a className="admin-link" href="/demo-script.html" target="_blank" rel="noopener noreferrer">
            <span className="admin-link-text">
              <span className="admin-link-title">Demo script</span>
              <span className="admin-link-sub">Run of show</span>
            </span>
            <span className="admin-link-go" aria-hidden="true">↗</span>
          </a>
        </div>
      </div>
    </>
  )
}
