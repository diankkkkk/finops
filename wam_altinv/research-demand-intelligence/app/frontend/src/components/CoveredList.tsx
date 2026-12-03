import type { CoveredRow, ScorecardRow } from '../types'
import { sentimentIsRisk, titleCase, toneIsRisk } from '../signals'

interface Props {
  rows: CoveredRow[]
  scorecard: Record<string, ScorecardRow>
  selectedId: string | null
  onSelect: (companyId: string) => void
}

function isFlagged(r: CoveredRow): boolean {
  return r.material_flag_count > 0 || r.net_sell_streak >= 3
}

/**
 * A single quiet signal phrased in plain analyst language. Flagged names lead
 * with the reason they need attention; otherwise we surface the AI-read filing
 * tone/sentiment as a calm one-liner (no competing badge clusters).
 */
function signalFor(r: CoveredRow, sc: ScorecardRow | undefined): { text: string; risk: boolean } {
  if (r.material_flag_count > 0) {
    const n = r.material_flag_count
    return { text: `${n} material change${n > 1 ? 's' : ''} in latest filing`, risk: true }
  }
  if (r.net_sell_streak >= 3) {
    return { text: `${r.net_sell_streak} sessions of net client selling`, risk: true }
  }
  if (sc) {
    const tone = titleCase(sc.management_tone)
    const sent = titleCase(sc.filing_sentiment)
    const risk = toneIsRisk(sc.management_tone) || sentimentIsRisk(sc.filing_sentiment)
    return { text: `${tone} tone · ${sent} filing read`, risk }
  }
  return { text: 'Nothing notable', risk: false }
}

/**
 * Calm single-table covered list. Flagged names (material flags or net-sell
 * streak) float to the top and carry a subtle left rail; everything else reads
 * quietly. Ticker · company · sector · one signal · recommendation.
 */
export function CoveredList({ rows, scorecard, selectedId, onSelect }: Props) {
  const ordered = [...rows].sort((a, b) => {
    const fa = isFlagged(a) ? 0 : 1
    const fb = isFlagged(b) ? 0 : 1
    if (fa !== fb) return fa - fb
    return a.ticker.localeCompare(b.ticker)
  })

  return (
    <div className="covlist-wrap">
      <table className="covlist">
        <thead>
          <tr>
            <th>Company</th>
            <th>Sector</th>
            <th>Signal</th>
            <th className="covlist-rec-col">Rec.</th>
          </tr>
        </thead>
        <tbody>
          {ordered.map((r) => {
            const flagged = isFlagged(r)
            const sc = scorecard[r.company_id]
            const sig = signalFor(r, sc)
            return (
              <tr
                key={r.company_id}
                className={`covlist-row ${flagged ? 'flagged' : ''} ${selectedId === r.company_id ? 'selected' : ''}`}
                onClick={() => onSelect(r.company_id)}
              >
                <td>
                  <div className="covlist-ticker">
                    {r.ticker}
                    {r.is_mine === 1 && <span className="mine-tag">Mine</span>}
                  </div>
                  <div className="covlist-name">{r.company_name}</div>
                </td>
                <td className="covlist-sector">{r.sector}</td>
                <td>
                  <span className={`covlist-signal ${sig.risk ? 'risk' : ''}`}>
                    {sig.risk && <span className="covlist-dot" aria-hidden="true" />}
                    {sig.text}
                  </span>
                </td>
                <td className="covlist-rec-col">
                  <span className={`rec ${r.recommendation}`}>{r.recommendation}</span>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
