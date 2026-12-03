import type { Alert } from '../types'
import { InfoButton } from './InfoButton'

interface Props {
  alert: Alert
  collapsed: boolean
  onToggle: () => void
  onViewNote: (noteId: string) => void
  onViewCompany: (companyId: string) => void
}

export function HeroAlert({ alert, collapsed, onToggle, onViewNote, onViewCompany }: Props) {
  const p = alert.payload || {}
  const mat = p.materiality
  const exp = p.client_exposure

  if (collapsed) {
    return (
      <button className="hero-summary" onClick={onToggle} aria-expanded={false}>
        <span className="hero-summary-dot" />
        <span className="hero-summary-sev">{alert.severity} severity</span>
        <span className="hero-summary-text">
          1 priority alert · {alert.entity_name} — {plainSummary(alert.summary)}
        </span>
        <span className="hero-summary-chev">▸</span>
      </button>
    )
  }

  return (
    <div className="hero">
      <div className="hero-head">
        <span className="hero-eyebrow">Priority alert</span>
        <InfoButton feature="lakeflow" />
        <span className="sev-pill">{alert.severity} severity</span>
        <span className="conf-pill">Confidence {Math.round(alert.confidence * 100)}%</span>
        <button className="hero-collapse" onClick={onToggle} aria-label="Collapse alert">
          Collapse
        </button>
      </div>
      <h2 className="hero-title" dangerouslySetInnerHTML={{ __html: emphasize(alert.summary) }} />
      <div className="hero-stat-row">
        {mat && (
          <div className="hero-stat">
            <div className="k">{labelKpi(mat.kpi)}</div>
            <div className="v neg">
              {mat.current}x <small>from {mat.prior}x ({mat.pct_change}%)</small>
            </div>
          </div>
        )}
        {p.cumulative_net_flow_mm != null && (
          <div className="hero-stat">
            <div className="k">Cumulative net flow</div>
            <div className="v neg">${p.cumulative_net_flow_mm}mm</div>
          </div>
        )}
        {p.flow_sessions && (
          <div className="hero-stat">
            <div className="k">Net-sell streak</div>
            <div className="v neg">{p.flow_sessions.length} <small>sessions</small></div>
          </div>
        )}
        {exp && (
          <div className="hero-stat">
            <div className="k">Client exposure</div>
            <div className="v">
              ${exp.position_mm}M <small>{exp.direction} · {exp.client_name}</small>
            </div>
          </div>
        )}
      </div>
      <div className="hero-actions">
        {p.draft_note_id && (
          <button className="btn primary" onClick={() => onViewNote(p.draft_note_id!)}>
            View draft note
          </button>
        )}
        <button className="btn" onClick={() => onViewCompany(alert.entity_id)}>
          Open company
        </button>
      </div>
    </div>
  )
}

function emphasize(text: string): string {
  // Convert **bold** markdown to <b>, escape the rest.
  const esc = text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  return esc.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
}

function plainSummary(text: string): string {
  const stripped = text.replace(/\*\*(.+?)\*\*/g, '$1')
  return stripped.length > 90 ? stripped.slice(0, 88).trimEnd() + '…' : stripped
}

function labelKpi(kpi: string): string {
  return kpi.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}
