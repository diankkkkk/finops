import { useEffect, useState } from 'react'
import { api } from '../api'
import type { GovAccountRow, GovernanceResponse } from '../types'
import { intc } from '../format'
import { InfoButton } from './InfoButton'

/** Governance — the credibility beat for a CDO. Shows, side by side, the
 *  entitled research view of the client book versus the governed business-side
 *  view of the SAME account table: PII column-masked to a stable pseudonym and
 *  rows desk-restricted by region. The masking and the 160 -> 41 row reduction
 *  are enforced by Unity Catalog column-mask + row-filter functions on the
 *  account table, not in the app. */
export function Governance() {
  const [data, setData] = useState<GovernanceResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .governance()
      .then(setData)
      .catch((e) => setError(String(e)))
  }, [])

  const entitled = data?.entitled || []
  const business = data?.business || []
  const entCount = data?.entitled_count ?? 160
  const bizCount = data?.business_count ?? 41
  const pct = entCount > 0 ? Math.round((bizCount / entCount) * 100) : 0

  return (
    <section className="block gov">
      <div className="di-headrow">
        <h2 className="block-title">
          Governance
          <InfoButton feature="unity-catalog" />
        </h2>
        <span className="di-window">
          The gate before the business side touches real client and trade data
        </span>
      </div>

      <p className="gov-explainer">
        Client and trade data is governed by <strong>Unity Catalog</strong> —
        the unified governance layer. <strong>Column masking</strong> redacts PII,
        <strong> row-level entitlements</strong> scope each desk to its own book,
        and lineage and audit make every figure traceable. The same account table
        below is read two ways: the research desk is entitled to the full,
        un-masked book, while an un-entitled business-side principal sees masked
        identities and only the rows their desk is permitted.
      </p>

      <div className="gov-grid">
        {/* Left — entitled research view */}
        <div className="panel gov-side">
          <div className="gov-side-head">
            <span className="gov-side-eyebrow entitled">Research desk · entitled</span>
            <span className="gov-side-caption">full access · {intc(entCount)} clients</span>
          </div>
          <GovTable rows={entitled} masked={false} />
        </div>

        {/* Right — governed business-side view */}
        <div className="panel gov-side governed">
          <div className="gov-side-head">
            <span className="gov-side-eyebrow governed">Business side · governed</span>
            <span className="gov-side-caption">
              PII masked · desk-restricted · {intc(bizCount)} of {intc(entCount)} rows
            </span>
          </div>
          <GovTable rows={business} masked={true} />
        </div>
      </div>

      {/* The row-filter effect, made obvious. */}
      <div className="panel gov-effect">
        <div className="gov-effect-row">
          <span className="gov-effect-label">Row-level entitlement</span>
          <div className="gov-effect-bar">
            <div className="gov-effect-fill entitled" style={{ width: '100%' }}>
              <span className="gov-effect-num">{intc(entCount)}</span>
            </div>
          </div>
          <span className="gov-effect-tag">all regions · entitled</span>
        </div>
        <div className="gov-effect-row">
          <span className="gov-effect-label" aria-hidden="true" />
          <div className="gov-effect-bar">
            <div
              className="gov-effect-fill governed"
              style={{ width: `${Math.max(pct, 6)}%` }}
            >
              <span className="gov-effect-num">{intc(bizCount)}</span>
            </div>
          </div>
          <span className="gov-effect-tag">
            NAM only · {pct}% of the book reaches the business side
          </span>
        </div>
      </div>

      <p className="gov-footnote">
        Enforced by Unity Catalog, not in the app: a column-mask function
        (<code>mask_client_name</code>) on <code>client_name</code> and a row-filter
        function (<code>region_entitlement</code>) on <code>region</code>, applied to
        the governed account table. The app issues one query; the masking and the
        row reduction happen inside the governance layer.
      </p>
      {error && <div className="empty">Governance unavailable · {error}</div>}
    </section>
  )
}

function GovTable({ rows, masked }: { rows: GovAccountRow[]; masked: boolean }) {
  if (rows.length === 0) return <div className="empty">Loading…</div>
  return (
    <table className="gov-table">
      <thead>
        <tr>
          <th>Account</th>
          <th>Client name</th>
          <th>Segment</th>
          <th>Region</th>
          <th>Tier</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.account_id}>
            <td className="gov-mono">{r.account_id}</td>
            <td className={masked ? 'gov-mono gov-masked' : 'gov-name'}>
              {r.client_name}
            </td>
            <td>{r.segment}</td>
            <td>
              <span className={`gov-region ${masked ? 'nam' : ''}`}>{r.region}</span>
            </td>
            <td>{r.tier}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
