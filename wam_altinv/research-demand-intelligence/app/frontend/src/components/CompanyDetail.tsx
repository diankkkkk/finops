import { useState } from 'react'
import type { ReactNode } from 'react'
import type { CompanyDetail as Detail, DocFinding } from '../types'
import { FlowChart } from './FlowChart'
import { Collapsible } from './Collapsible'
import { guidanceIsRisk, sentimentIsRisk, titleCase, toneIsRisk } from '../signals'

interface Props {
  detail: Detail | null
  loading: boolean
  onDraftNote: (noteId: string) => void
  onAsk: (companyName: string) => void
  onClose: () => void
}

export function CompanyDetail({ detail, loading, onDraftNote, onAsk, onClose }: Props) {
  const [openCite, setOpenCite] = useState<string | null>(null)

  return (
    <div className="overlay" onClick={onClose}>
      <div className="drawer dd-drawer" onClick={(e) => e.stopPropagation()}>
        <button className="drawer-close dd-drawer-close" onClick={onClose} aria-label="Close company view">
          ×
        </button>
        {loading && (
          <div className="loading"><span className="spinner" /> Loading company…</div>
        )}
        {detail && (
          <DeepDiveBody
            detail={detail}
            openCite={openCite}
            setOpenCite={setOpenCite}
            onDraftNote={onDraftNote}
            onAsk={onAsk}
          />
        )}
      </div>
    </div>
  )
}

interface BodyProps {
  detail: Detail
  openCite: string | null
  setOpenCite: (n: string | null) => void
  onDraftNote: (noteId: string) => void
  onAsk: (companyName: string) => void
}

function DeepDiveBody({ detail, openCite, setOpenCite, onDraftNote, onAsk }: BodyProps) {
  const { profile, scorecard, doc_intelligence, flow, materiality, exposure, draft_note_id } = detail
  const streak = Math.max(0, ...flow.map((f) => (f.net_client_flow_mm < 0 ? f.session_count : 0)))
  const materialFlags = materiality.filter((m) => m.is_material)

  // Compose the AI summary from fields already on the detail — no model call,
  // so it renders instantly. Inline citation chips reference the top findings.
  const leadFindings = doc_intelligence.slice(0, 2)

  return (
    <div>
      <div className="dd-head">
        <div className="dd-title">
          {profile.ticker}
          <small>{profile.company_name} · {profile.sector}</small>
        </div>
        <span className={`rec dd-rec ${profile.recommendation}`}>{profile.recommendation}</span>
      </div>

      {scorecard && (
        <div className="panel ai-summary">
          <div className="ai-summary-head">
            <h3>AI summary</h3>
            <span className="ai-summary-src">from the latest filings</span>
          </div>

          <p className="ai-summary-prose">{scorecard.investment_thesis}</p>

          <p className="ai-summary-prose">
            The latest filing reads{' '}
            <ToneWord value={scorecard.filing_sentiment} risk={sentimentIsRisk(scorecard.filing_sentiment)} />
            {' '}with{' '}
            <ToneWord value={scorecard.management_tone} risk={toneIsRisk(scorecard.management_tone)} />
            {' '}management tone and{' '}
            <ToneWord value={scorecard.guidance_direction} risk={guidanceIsRisk(scorecard.guidance_direction)} />
            {' '}guidance. The standout risk is {lowerFirst(scorecard.top_risk)}
            {leadFindings.length > 0 && (
              <>
                {' — '}
                {leadFindings.map((d, i) => (
                  <span key={i}>
                    {i > 0 && '; '}
                    {lowerFirst(d.finding)}
                    <CiteChip
                      finding={d}
                      open={openCite === `lead:${i}`}
                      onToggle={() => setOpenCite(openCite === `lead:${i}` ? null : `lead:${i}`)}
                    />
                  </span>
                ))}
              </>
            )}
            .
          </p>

          {(materialFlags.length > 0 || streak >= 3) && (
            <div className="ai-summary-flags">
              {materialFlags.length > 0 && (
                <span className="ai-summary-flag">
                  {materialFlags.length} material change{materialFlags.length > 1 ? 's' : ''} vs. prior quarter
                </span>
              )}
              {streak >= 3 && (
                <span className="ai-summary-flag">{streak} consecutive net-sell sessions in client flow</span>
              )}
            </div>
          )}

          <div className="ai-summary-actions">
            <button className="btn primary" onClick={() => onAsk(profile.company_name)}>
              Ask about {profile.company_name}
            </button>
            {draft_note_id && (
              <button className="btn" onClick={() => onDraftNote(draft_note_id)}>
                Draft research note
              </button>
            )}
          </div>
        </div>
      )}

      {!scorecard && draft_note_id && (
        <div className="ai-summary-actions standalone">
          <button className="btn primary" onClick={() => onAsk(profile.company_name)}>
            Ask about {profile.company_name}
          </button>
          <button className="btn" onClick={() => onDraftNote(draft_note_id)}>
            Draft research note
          </button>
        </div>
      )}

      <div className="dd-details">
        <DetailExpander
          title="Filing findings"
          count={doc_intelligence.length}
          defaultOpen={false}
        >
          {doc_intelligence.map((d, i) => (
            <div className="finding" key={i}>
              <div className="finding-kpi">{labelKpi(d.kpi_name)}</div>
              <div className="finding-val">{d.value}</div>
              <div className="finding-text">{d.finding}</div>
              <span
                className="cite-chip"
                onClick={() => setOpenCite(openCite === `find:${i}` ? null : `find:${i}`)}
              >
                <DocIcon /> {d.doc_title} ¶{d.paragraph_idx}
              </span>
              {openCite === `find:${i}` && <div className="excerpt">{d.source_excerpt}</div>}
            </div>
          ))}
        </DetailExpander>

        <DetailExpander
          title="Materiality"
          count={materiality.length}
          defaultOpen={false}
        >
          <table className="mat-table">
            <thead>
              <tr>
                <th>KPI</th>
                <th className="num">Prior</th>
                <th className="num">Current</th>
                <th className="num">Δ%</th>
                <th className="num">Threshold</th>
              </tr>
            </thead>
            <tbody>
              {materiality.map((m, i) => (
                <tr key={i} className={`mat-row ${m.is_material ? 'material' : ''}`}>
                  <td>
                    {labelKpi(m.kpi_name)}
                    {m.is_material && <span className="mat-flag">Material</span>}
                  </td>
                  <td className="num">{m.prior_quarter_value}</td>
                  <td className="num">{m.current_value}</td>
                  <td className={`num delta ${m.pct_change < 0 ? 'neg' : 'pos'}`}>{m.pct_change}%</td>
                  <td className="num">{m.materiality_threshold}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </DetailExpander>

        <DetailExpander
          title="Client flow"
          count={flow.length}
          countLabel="sessions"
          defaultOpen={false}
        >
          <FlowChart flow={flow} />
          {streak >= 3 && (
            <div className="streak-note">
              {streak} consecutive net-sell sessions detected, highlighted in red.
            </div>
          )}
        </DetailExpander>

        {exposure.length > 0 && (
          <DetailExpander
            title="Client exposure"
            count={exposure.length}
            defaultOpen={false}
          >
            {exposure.map((e, i) => (
              <div className="exposure-line" key={i}>
                <span className="who">{e.client_name || e.client_id}</span>
                <span>
                  <span className={`dir ${e.direction}`}>{e.direction}</span> · ${e.position_size_mm}M
                </span>
              </div>
            ))}
          </DetailExpander>
        )}
      </div>
    </div>
  )
}

interface ExpanderProps {
  title: string
  count?: number
  countLabel?: string
  defaultOpen?: boolean
  children: ReactNode
}

function DetailExpander({ title, count, countLabel, defaultOpen, children }: ExpanderProps) {
  const [open, setOpen] = useState(!!defaultOpen)
  return (
    <Collapsible
      open={open}
      onToggle={() => setOpen((o) => !o)}
      className="dd-expander"
      header={
        <span className="dd-expander-title">
          {title}
          {count != null && (
            <span className="dd-expander-count">
              {count}{countLabel ? ` ${countLabel}` : ''}
            </span>
          )}
        </span>
      }
    >
      <div className="dd-expander-body">{children}</div>
    </Collapsible>
  )
}

function CiteChip({ finding, open, onToggle }: { finding: DocFinding; open: boolean; onToggle: () => void }) {
  return (
    <span className="cite-inline-wrap">
      <button className="cite-inline" onClick={onToggle} type="button" aria-expanded={open}>
        <DocIcon /> {finding.doc_title} ¶{finding.paragraph_idx}
      </button>
      {open && <span className="excerpt cite-inline-excerpt">{finding.source_excerpt}</span>}
    </span>
  )
}

function ToneWord({ value, risk }: { value: string; risk: boolean }) {
  return <span className={`ai-tone ${risk ? 'risk' : ''}`}>{titleCase(value).toLowerCase()}</span>
}

function lowerFirst(s: string): string {
  if (!s) return ''
  const trimmed = s.trim().replace(/\.$/, '')
  return trimmed.charAt(0).toLowerCase() + trimmed.slice(1)
}

function DocIcon() {
  return (
    <svg width="11" height="11" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.3" aria-hidden="true">
      <path d="M3 1.5h5L11 4.5V12a.5.5 0 0 1-.5.5h-7A.5.5 0 0 1 3 12V2a.5.5 0 0 1 .5-.5Z" />
      <path d="M8 1.5V4.5h3" />
    </svg>
  )
}

function labelKpi(kpi: string): string {
  return kpi.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
}
