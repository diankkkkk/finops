import { useEffect, useState } from 'react'
import type { CoveredRow, ScorecardRow } from '../types'
import { sentimentIsRisk, titleCase, toneIsRisk } from '../signals'
import { Collapsible } from './Collapsible'

interface Props {
  rows: CoveredRow[]
  scorecard: Record<string, ScorecardRow>
  selectedId: string | null
  onSelect: (companyId: string) => void
}

function isFlagged(r: CoveredRow): boolean {
  return r.material_flag_count > 0 || r.net_sell_streak >= 3
}

interface Group {
  key: string
  title: string
  rows: CoveredRow[]
  pinned?: boolean
}

export function CoveredGrid({ rows, scorecard, selectedId, onSelect }: Props) {
  // Build groups: a pinned "Needs attention" group first, then by sector.
  const groups = buildGroups(rows)

  // Default-open state: needs-attention pinned group open; sectors open too,
  // but remembered for the session.
  const [openMap, setOpenMap] = useState<Record<string, boolean>>({})

  // Seed defaults once groups are known (without clobbering user choices).
  useEffect(() => {
    setOpenMap((prev) => {
      const next = { ...prev }
      for (const g of groups) {
        if (!(g.key in next)) next[g.key] = true
      }
      return next
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [groups.map((g) => g.key).join('|')])

  function toggle(key: string) {
    setOpenMap((m) => ({ ...m, [key]: !m[key] }))
  }

  return (
    <div className="cov-groups">
      {groups.map((g) => {
        const flagged = g.rows.filter(isFlagged).length
        const open = openMap[g.key] ?? true
        return (
          <Collapsible
            key={g.key}
            open={open}
            onToggle={() => toggle(g.key)}
            className={`cov-group ${g.pinned ? 'pinned' : ''}`}
            header={
              <span className="cov-group-title">
                {g.pinned && <span className="cov-group-pin">Needs attention</span>}
                {!g.pinned && g.title}
                <span className="cov-group-count">{g.rows.length}</span>
              </span>
            }
            aside={
              <span className="cov-group-rollup">
                {flagged > 0 ? (
                  <span className="cov-rollup-flag">{flagged} flagged</span>
                ) : (
                  <span className="cov-rollup-clear">No flags</span>
                )}
              </span>
            }
          >
            <CoveredTable
              rows={g.rows}
              scorecard={scorecard}
              selectedId={selectedId}
              onSelect={onSelect}
            />
          </Collapsible>
        )
      })}
    </div>
  )
}

function buildGroups(rows: CoveredRow[]): Group[] {
  const groups: Group[] = []
  const attention = rows.filter(isFlagged)
  if (attention.length > 0) {
    groups.push({ key: 'attention', title: 'Needs attention', rows: attention, pinned: true })
  }

  // Sector groups (every name appears in its sector regardless of flag state,
  // so the universe is fully visible; the pinned group is a fast triage lens).
  const bySector = new Map<string, CoveredRow[]>()
  for (const r of rows) {
    const s = r.sector || 'Other'
    if (!bySector.has(s)) bySector.set(s, [])
    bySector.get(s)!.push(r)
  }
  for (const [sector, secRows] of [...bySector.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
    groups.push({ key: `sector:${sector}`, title: sector, rows: secRows })
  }
  return groups
}

function CoveredTable({ rows, scorecard, selectedId, onSelect }: Props) {
  return (
    <table className="cov-table">
      <thead>
        <tr>
          <th>Company</th>
          <th>
            AI signal
            <span className="th-note">10-K via AI Functions</span>
          </th>
          <th>Flags</th>
          <th>Rec.</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => {
          const flagged = isFlagged(r)
          const sc = scorecard[r.company_id]
          return (
            <tr
              key={r.company_id}
              className={`cov-row ${flagged ? 'flagged' : ''} ${selectedId === r.company_id ? 'selected' : ''}`}
              onClick={() => onSelect(r.company_id)}
            >
              <td>
                <div className="cov-ticker">
                  {r.ticker}
                  {r.is_mine === 1 && <span className="mine-tag">Mine</span>}
                </div>
                <div className="cov-name">{r.company_name}</div>
              </td>
              <td>
                {sc ? (
                  <div className="ai-signals">
                    <span
                      className={`sig ${toneIsRisk(sc.management_tone) ? 'risk' : ''}`}
                      title="Management tone (AI-derived from 10-K)"
                    >
                      {titleCase(sc.management_tone)}
                    </span>
                    <span
                      className={`sig ${sentimentIsRisk(sc.filing_sentiment) ? 'risk' : ''}`}
                      title="Filing sentiment (AI-derived from 10-K)"
                    >
                      {titleCase(sc.filing_sentiment)}
                    </span>
                  </div>
                ) : (
                  <span className="chip-none">—</span>
                )}
              </td>
              <td>
                {r.material_flag_count > 0 && (
                  <span className="chip risk">
                    {r.material_flag_count} material flag{r.material_flag_count > 1 ? 's' : ''}
                  </span>
                )}
                {r.net_sell_streak >= 3 && (
                  <span className="chip risk">{r.net_sell_streak}-day net-sell</span>
                )}
                {!flagged && <span className="chip-none">—</span>}
              </td>
              <td>
                <span className={`rec ${r.recommendation}`}>{r.recommendation}</span>
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
