import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Opportunity } from '../types'
import { parseArr, usd } from '../format'
import { InfoButton } from './InfoButton'

interface Props {
  onDraftOutreach: (accountId: string, clientName: string) => void
}

/** Secondary payoff section — ranked cross-sell whitespace from the AI-scored
 *  scorecard. Selecting a client reveals the recommendation, rationale, peer
 *  penetration, and a model-routed outreach draft. */
export function Opportunities({ onDraftOutreach }: Props) {
  const [rows, setRows] = useState<Opportunity[]>([])
  const [selected, setSelected] = useState<string | null>(null)

  useEffect(() => {
    api.opportunities().then((r) => {
      setRows(r)
      if (r.length) setSelected(r[0].account_id)
    }).catch(console.error)
  }, [])

  const detail = rows.find((r) => r.account_id === selected) || null

  return (
    <section className="block">
      <div className="di-headrow">
        <h2 className="block-title">
          Opportunities
          <InfoButton feature="crosssell" />
        </h2>
        <span className="di-window">Cross-sell whitespace · what to act on, ranked by propensity</span>
      </div>

      <div className="opp-layout">
        <div className="panel opp-table-panel">
          <table className="opp-table">
            <thead>
              <tr>
                <th>Client</th>
                <th>Segment</th>
                <th>Recommend</th>
                <th className="num">Propensity</th>
                <th className="num">Est. opportunity</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr
                  key={r.account_id}
                  className={`opp-row ${selected === r.account_id ? 'selected' : ''}`}
                  onClick={() => setSelected(r.account_id)}
                >
                  <td className="opp-client">{r.client_name}</td>
                  <td className="opp-dim">{r.segment}</td>
                  <td><span className="opp-rec">{r.top_recommendation}</span></td>
                  <td className="num"><PropensityPill score={r.propensity_score} /></td>
                  <td className="num opp-opp">{usd(r.est_opportunity_usd)}</td>
                </tr>
              ))}
              {rows.length === 0 && (
                <tr><td colSpan={5}><div className="empty">Loading opportunities…</div></td></tr>
              )}
            </tbody>
          </table>
        </div>

        {detail && (
          <div className="panel opp-detail">
            <div className="opp-detail-head">
              <div>
                <div className="opp-detail-name">{detail.client_name}</div>
                <div className="opp-detail-sub">{detail.segment} · {detail.region} · {detail.tier} · {detail.coverage_rep}</div>
              </div>
              <PropensityPill score={detail.propensity_score} large />
            </div>

            <div className="opp-rec-line">
              <span className="opp-k">Recommendation</span>
              <span className="opp-rec big">{detail.top_recommendation}</span>
            </div>

            <div className="opp-meta-grid">
              <div className="opp-meta">
                <span className="opp-k">Peer penetration</span>
                <span className="opp-v">{Math.round(detail.peer_penetration_pct * 100)}% of {detail.segment} peers</span>
              </div>
              <div className="opp-meta">
                <span className="opp-k">Est. annual opportunity</span>
                <span className="opp-v">{usd(detail.est_opportunity_usd)}</span>
              </div>
              <div className="opp-meta">
                <span className="opp-k">Trades today</span>
                <span className="opp-v">{parseArr(detail.products_traded).join(', ') || '—'}</span>
              </div>
              <div className="opp-meta">
                <span className="opp-k">Whitespace</span>
                <span className="opp-v">{parseArr(detail.whitespace_products).join(', ') || '—'}</span>
              </div>
            </div>

            <div className="opp-rationale">
              <span className="opp-k">Rationale</span>
              <p>{detail.rationale}</p>
            </div>
            <div className="opp-rationale">
              <span className="opp-k">Recommended action</span>
              <p>{detail.recommended_action}</p>
            </div>

            <div className="opp-actions">
              <button className="btn primary" onClick={() => onDraftOutreach(detail.account_id, detail.client_name)}>
                Draft outreach
              </button>
              <span className="note-gen-hint">Routed through Databricks Model Serving</span>
            </div>
          </div>
        )}
      </div>
    </section>
  )
}

function PropensityPill({ score, large }: { score: number; large?: boolean }) {
  const tier = score >= 80 ? 'hot' : score >= 65 ? 'warm' : 'base'
  return <span className={`prop-pill ${tier} ${large ? 'lg' : ''}`}>{score}</span>
}
