import { useState, useEffect } from 'react'
import { getLinks } from '../links'

// What "their" side each domain reconciles against — names the compare column.
const SOURCE_LABEL = {
  internal_frontback: 'Front office',
  nyfix_confirmation: 'NYFIX confirm',
  settlement: 'Settlement agent',
  position: 'Custodian',
  cash_nostro: 'Nostro statement',
  margin_collateral: 'Counterparty',
  valuation_pnl: 'Independent price',
  reg_reporting: 'Reg report',
}

// Build the seeded-Genie payload for "show me the underlying rows" on one check.
// The table names come from the backend (/data/links -> genie_tables[tab]), so the
// questions cite tables that are actually in THIS deployment's Genie space, for the tab
// the trade is open in. Until they load, the questions name no tables.
function sourceRowsGenie(trade, check, tables) {
  const tid = trade.trade_id
  const dom = check.domain_label
  const feed = SOURCE_LABEL[check.domain] || 'source feed'
  const book = tables?.book
  const src = tables?.feeds?.[check.domain]
  const recon = tables?.recon
  const when = tables?.when ? ` ${tables.when}` : ''
  const isBreak = (check.status || '').toUpperCase() === 'BREAK'
  let primary, diff
  if (src) {
    primary = `Show the raw rows behind the ${dom} check for trade ${tid}: our booking from ${book} and the ${feed} feed from ${src}, side by side.`
    diff = `Which fields differ between our booking (${book}) and the ${feed} feed (${src}) for ${tid}?`
  } else if (recon) {
    primary = `Show the ${dom} check for trade ${tid}${when} from ${recon}, with our_value and their_value, next to the trade from ${book}.`
    diff = `What drove the ${dom} status for ${tid}${when}?`
  } else {
    primary = `Show the raw rows behind the ${dom} check for trade ${tid}: our booking and the ${feed} feed, side by side.`
    diff = `Which fields differ between our booking and the ${feed} feed for ${tid}?`
  }
  return {
    title: `Source rows · ${dom} · ${tid}`,
    suggestions: [
      primary,
      `Show every reconciliation result for trade ${tid}${when} across all domains${recon ? ` from ${recon}` : ''}, with our_value and their_value.`,
      diff,
      isBreak
        ? `List other trades breaking on ${dom}${when}.`
        : `How many trades reconciled cleanly on ${dom}${when}?`,
    ],
  }
}

const parsePlaybook = (text) => {
  const out = { steps: [], owner: '', sla: '', executes_in: '' }
  if (!text) return out
  const parts = text.split(/#+\s*(STEPS|OWNER|SLA|EXECUTES_IN)\s*:/i)
  for (let i = 1; i < parts.length - 1; i += 2) {
    const key = parts[i].trim().toLowerCase()
    const body = parts[i + 1].trim()
    if (key === 'steps') {
      const steps = body.split('\n').map(ln => ln.replace(/^\s*\d+[.)]\s*/, '').trim()).filter(Boolean)
      out.steps = steps
    } else if (key === 'owner') {
      out.owner = (body.split('\n')[0] || '').trim()
    } else if (key === 'sla') {
      out.sla = (body.split('\n')[0] || '').trim()
    } else if (key === 'executes_in') {
      // The stored guidance is a verbose paragraph ("OMS, with verification against
      // NYFIX … The corrected data can be generated …"). This is a CHIP — keep just
      // the system(s), not the prose. Take the first clause up to the first comma or
      // sentence end, drop trailing filler, cap length.
      let v = (body.split('\n')[0] || '').trim()
      v = v.split(/[.;]|,\s+(?:with|and|or|which|where|so that|as needed)\b/i)[0].trim()
      v = v.replace(/\s+/g, ' ')
      if (v.length > 42) v = v.slice(0, 40).trim() + '…'
      out.executes_in = v
    }
  }
  return out
}

export default function TradeDetail({ detail, onAskGenie, view = 'live' }) {
  // EOD is a FROZEN historical snapshot — remediation is a live-only action (it writes
  // a today-stamped event into the streaming pipeline). Never offer it on the EOD book.
  const canRemediate = view !== 'eod'
  const { trade, checks, break_detail, fix_messages, readiness, playbook } = detail
  const [selectedBreak, setSelectedBreak] = useState(null)
  const [checkNba, setCheckNba] = useState({})
  const [workflowStatus, setWorkflowStatus] = useState({})
  const [nbaLoading, setNbaLoading] = useState({})
  // Remediation round-trip state, keyed by domain:
  //  remState[domain] = 'idle' | 'composing' (box open) | 'submitting'
  //    | 'remediating' (event sent, waiting for it to bubble through the pipeline)
  //    | 'remediated' (landed in the `remediations` table → break cleared)
  const [remState, setRemState] = useState({})
  const [remReason, setRemReason] = useState({})     // editable note text per domain
  const [remReasonLoading, setRemReasonLoading] = useState({})
  const [remLanded, setRemLanded] = useState({})     // domains confirmed cleared by the pipeline
  // Table names for this deployment: what its Genie space covers, and where each tab's
  // raw source rows live (from /data/links; they vary per workspace and per tab).
  const [links, setLinks] = useState(null)
  useEffect(() => {
    let alive = true
    getLinks().then(d => { if (alive && d) setLinks(d) })
    return () => { alive = false }
  }, [])
  const genieTables = links?.genie_tables?.[view === 'eod' ? 'eod' : 'live'] || null
  const sourceTables = links?.source_tables?.[view === 'eod' ? 'eod' : 'live'] || null

  // Fetch NBA when a break is selected. Keyed on the trade+domain string so it
  // runs exactly once per break and never depends on its own loading state
  // (the old `nbaLoading` dependency could wedge the spinner on forever). A
  // failure records an explicit error so the UI shows a fallback, not an
  // eternal "Generating…". A 25s abort guarantees the spinner always resolves.
  const domain = selectedBreak?.domain
  useEffect(() => {
    if (!domain) return
    if (checkNba[domain] !== undefined) return   // already resolved (string, null, or error)
    setNbaLoading(prev => ({ ...prev, [domain]: true }))
    const ctrl = new AbortController()
    const timer = setTimeout(() => ctrl.abort(), 30000)
    // STREAM the recommendation as Server-Sent Events so text appears token-by-
    // token (feels far faster than waiting ~4.5s for the whole thing). Each SSE
    // 'data:' line is a JSON-encoded text delta; we accumulate and live-update.
    // The skeleton clears as soon as the first token lands.
    ;(async () => {
      try {
        const res = await fetch(`/data/next-best-action-stream/${trade.trade_id}/${domain}`, { signal: ctrl.signal })
        if (!res.ok || !res.body) throw new Error('HTTP ' + res.status)
        const reader = res.body.getReader()
        const dec = new TextDecoder()
        let buf = '', acc = '', firstTokenSeen = false
        for (;;) {
          const { done, value } = await reader.read()
          if (done) break
          buf += dec.decode(value, { stream: true })
          const lines = buf.split('\n')
          buf = lines.pop()   // keep the trailing partial line
          for (const ln of lines) {
            if (!ln.startsWith('data:')) continue
            const payload = ln.slice(5).trim()
            if (!payload || payload === '{}') continue
            try {
              const delta = JSON.parse(payload)
              if (typeof delta === 'string' && delta) {
                acc += delta
                if (!firstTokenSeen) { firstTokenSeen = true; setNbaLoading(prev => ({ ...prev, [domain]: false })) }
                setCheckNba(prev => ({ ...prev, [domain]: acc }))
              }
            } catch { /* ignore keepalive / non-JSON */ }
          }
        }
        // stream ended: if nothing arrived, mark none/error
        setCheckNba(prev => (prev[domain] ? prev : { ...prev, [domain]: '__none__' }))
      } catch (err) {
        if (err.name !== 'AbortError') {
          console.error('NBA stream error:', err)
          setCheckNba(prev => (prev[domain] ? prev : { ...prev, [domain]: '__error__' }))
        }
      } finally {
        clearTimeout(timer)
        setNbaLoading(prev => ({ ...prev, [domain]: false }))
      }
    })()
    return () => { clearTimeout(timer); ctrl.abort() }
  }, [domain, trade.trade_id])

  // On open (per trade), fetch remediations that have ALREADY landed in the pipeline,
  // so a break remediated in a prior session/tick shows as "Remediated ✓" immediately —
  // not just during an active remediation poll (remLanded was otherwise only populated
  // by the anyRemediating loop, so a re-opened remediated trade wrongly read as BREAK).
  useEffect(() => {
    if (!canRemediate) return   // EOD frozen book: never surface live remediations
    let alive = true
    fetch(`/data/remediations/${trade.trade_id}`)
      .then(res => res.ok ? res.json() : {})
      .then(landed => { if (alive && landed && typeof landed === 'object') setRemLanded(landed) })
      .catch(() => {})
    return () => { alive = false }
  }, [trade.trade_id, canRemediate])

  // Fetch workflow status when a break is selected. Skipped when the deployment has no
  // Lakebase (links.workflow_enabled false) and on the frozen EOD tab: the case strip
  // then simply doesn't render.
  useEffect(() => {
    if (!selectedBreak || workflowStatus[selectedBreak.domain] || !links || links.workflow_enabled === false || !canRemediate) return

    fetch(`/data/workflow/${trade.trade_id}/${selectedBreak.domain}`)
      .then(res => res.ok ? res.json() : Promise.reject('Failed'))
      .then(data => {
        setWorkflowStatus(prev => ({
          ...prev,
          // no case yet today → open
          [selectedBreak.domain]: (data && data.status) ? data : { status: 'open' }
        }))
      })
      .catch(err => console.error('Workflow fetch error:', err))
  }, [selectedBreak, trade.trade_id, workflowStatus, links, canRemediate])

  const handleWorkflowChange = async (newStatus) => {
    if (!selectedBreak) return
    try {
      const res = await fetch(`/data/workflow/${trade.trade_id}/${selectedBreak.domain}?status=${newStatus}&owner=mo-analyst`, {
        method: 'POST'
      })
      if (res.ok) {
        const data = await res.json()
        setWorkflowStatus(prev => ({
          ...prev,
          [selectedBreak.domain]: data
        }))
      }
    } catch (err) {
      console.error('Workflow update error:', err)
    }
  }

  const handleCheckClick = (check) => {
    // Any check is selectable now (breaks get field detail; pending/pass/na get a
    // status-appropriate pane), except NA which has nothing to show.
    if (check.status !== 'NA') {
      setSelectedBreak(check)
    }
  }

  // ---- Remediation round-trip ------------------------------------------------
  // On opening the composer, fetch the AI-prefilled resolution note (editable).
  const openRemediation = async (dom) => {
    setRemState(prev => ({ ...prev, [dom]: 'composing' }))
    if (remReason[dom] !== undefined) return   // already have a draft (kept if reopened)
    setRemReasonLoading(prev => ({ ...prev, [dom]: true }))
    try {
      const res = await fetch(`/data/remediation-reason/${trade.trade_id}/${dom}?order_id=${encodeURIComponent(trade.order_id || '')}`)
      const data = res.ok ? await res.json() : {}
      setRemReason(prev => ({ ...prev, [dom]: data.reason || '' }))
    } catch (err) {
      console.error('remediation reason error:', err)
      setRemReason(prev => ({ ...prev, [dom]: '' }))
    } finally {
      setRemReasonLoading(prev => ({ ...prev, [dom]: false }))
    }
  }

  const submitRemediation = async (dom) => {
    setRemState(prev => ({ ...prev, [dom]: 'submitting' }))
    try {
      const res = await fetch(`/data/remediate/${trade.trade_id}/${dom}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        // no remediated_by: the backend signs the event as the signed-in user
        body: JSON.stringify({ note: remReason[dom] }),
      })
      if (!res.ok) throw new Error('HTTP ' + res.status)
      // event is in flight — now waiting for it to bubble through the pipeline
      setRemState(prev => ({ ...prev, [dom]: 'remediating' }))
    } catch (err) {
      console.error('remediate error:', err)
      setRemState(prev => ({ ...prev, [dom]: 'composing' }))
    }
  }

  // While any domain is 'remediating', poll the pipeline until the event has landed
  // in the `remediations` table, then flip that domain to 'remediated' (break cleared).
  const anyRemediating = Object.values(remState).some(s => s === 'remediating')
  useEffect(() => {
    if (!anyRemediating) return
    let alive = true
    const poll = async () => {
      try {
        const res = await fetch(`/data/remediations/${trade.trade_id}`)
        const landed = res.ok ? await res.json() : {}
        if (alive && landed && typeof landed === 'object') {
          setRemLanded(landed)
          setRemState(prev => {
            const next = { ...prev }
            for (const dom of Object.keys(prev)) {
              if (prev[dom] === 'remediating' && landed[dom]) next[dom] = 'remediated'
            }
            return next
          })
        }
      } catch { /* transient — keep polling */ }
      if (alive) t = setTimeout(poll, 2000)
    }
    let t = setTimeout(poll, 1500)
    return () => { alive = false; clearTimeout(t) }
  }, [anyRemediating, trade.trade_id])

  const meta = (status) => {
    const s = (status || '').toUpperCase()
    if (s === 'PASS' || s === 'RECONCILED') return { color: 'var(--accent)', cls: 'pass', label: 'Pass' }
    if (s === 'BREAK') return { color: 'var(--bad)', cls: 'brk', label: 'Break' }
    if (s === 'AWAITING' || s === 'PENDING') return { color: 'var(--faint)', cls: '', label: 'Awaiting' }
    return { color: 'var(--muted)', cls: '', label: s || 'N/A' }
  }

  // "field = value" → {field, val}
  const splitFV = (v) => {
    const s = String(v ?? '')
    const i = s.indexOf(' = ')
    return i >= 0 ? { field: s.slice(0, i), val: s.slice(i + 3) } : { field: '', val: s }
  }

  const getBreakDetail = () => {
    if (!selectedBreak) return []
    // Prefer the real per-field break_detail rows if present…
    const rows = (break_detail || []).filter(d => d.domain === selectedBreak.domain && d.within_tolerance === false)
    if (rows.length) return rows
    // …otherwise derive the diff row from the check's own our/their values
    // (recon_results now carries the real figures per domain).
    const ours = splitFV(selectedBreak.our_value)
    const theirs = splitFV(selectedBreak.their_value)
    if (ours.val || theirs.val) {
      return [{
        field_name: ours.field || selectedBreak.domain_label,
        our_value: ours.val || '—',
        their_value: theirs.val || '—',
        tolerance: 'exact',
        within_tolerance: false,
      }]
    }
    return []
  }

  const renderBreakPlaceholder = () => (
    <div style={{ color: 'var(--faint)', fontSize: '12px', fontStyle: 'italic', padding: '6px 0' }}>
      Select a check on the left to see its detail.
    </div>
  )

  // Pending / Passed stages: no field-level break rows exist for them in the data,
  // so show an honest status pane — what a PENDING check is waiting on (from its
  // description) or a clean-match confirmation for PASS.
  const renderStageDetail = (check) => {
    const s = (check.status || '').toUpperCase()
    const isPending = s === 'AWAITING' || s === 'PENDING'
    const accent = isPending ? 'var(--faint)' : 'var(--accent)'
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span style={{ color: 'var(--txt)', fontWeight: 700, fontSize: '14px' }}>
            {check.domain_seq}. {check.domain_label}
          </span>
          <span className="status-pill" style={{
            color: accent, background: isPending ? 'transparent' : 'var(--okb)',
            borderColor: isPending ? 'var(--line-hi)' : 'rgba(109,179,242,.4)', marginLeft: 'auto'
          }}>{isPending ? 'Awaiting' : 'Passed'}</span>
        </div>

        {isPending ? (
          <>
            <div style={{ color: 'var(--muted)', fontSize: '12.5px', lineHeight: 1.5 }}>
              {check.break_description || 'Awaiting upstream feed.'}
            </div>
            {sourceRowsLink(check)}
          </>
        ) : (() => {
          // Show the ACTUAL matched values, not prose. our_value/their_value come
          // as "field = value"; split so we can show the field name + the figure
          // that agreed on both sides.
          const parse = (v) => {
            const s = String(v ?? '')
            const i = s.indexOf(' = ')
            return i >= 0 ? { field: s.slice(0, i), val: s.slice(i + 3) } : { field: '', val: s }
          }
          const source = SOURCE_LABEL[check.domain] || 'External source'
          // Prefer the stored "field = value" strings; fall back to the raw numeric
          // our_num/their_num which recon_results carries for EVERY check (pass or
          // break). So a passing check shows the SAME our/their table as a break —
          // the two figures that agreed, within tolerance.
          const psd = parse(check.our_value)
          const pst = parse(check.their_value)
          const fmtNum = (n) => {
            if (n == null || n === '') return null
            const v = Number(n)
            return isNaN(v) ? String(n) : v.toLocaleString(undefined, { maximumFractionDigits: 4 })
          }
          const field = psd.field || check.field_name || check.domain_label
          const ourVal = psd.val || fmtNum(check.our_num)
          const theirVal = pst.val || fmtNum(check.their_num)
          const hasVals = ourVal || theirVal
          return (
            <>
              {hasVals ? (
                <table className="cmp-table">
                  <thead>
                    <tr><th>Field</th><th>Our booking</th><th>{source}</th></tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td className="cmp-field">{field}</td>
                      <td className="cmp-val">{ourVal || '—'}</td>
                      <td className="cmp-val match">{theirVal || '—'}</td>
                    </tr>
                  </tbody>
                </table>
              ) : null}
              <div className="check-card pass" style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ width: '7px', height: '7px', borderRadius: '50%', background: 'var(--accent)' }} />
                <span style={{ color: 'var(--txt)', fontSize: '11.5px', fontWeight: 600 }}>
                  {hasVals ? 'Values agree — within tolerance' : 'Matched — within tolerance'}
                </span>
                {!hasVals && <span style={{ marginLeft: 'auto', color: 'var(--faint)', fontSize: '10.5px', fontFamily: 'var(--mono)' }}>{source}</span>}
              </div>
              {sourceRowsLink(check)}
            </>
          )
        })()}
      </div>
    )
  }

  // Open the raw rows behind a check in the Databricks SQL editor. Asks the
  // backend to upsert a saved query (the SELECT for this trade+domain) and returns
  // its /sql/editor/<id> deep-link; we open it in a new tab (routes to Arc on the
  // host). Guards against double-clicks with a per-button "opening…" state.
  const [sqlOpening, setSqlOpening] = useState(null)
  const openSourceSql = async (check) => {
    if (sqlOpening) return
    setSqlOpening(check.domain)
    try {
      const tab = view === 'eod' ? 'eod' : 'live'
      const res = await fetch(`/data/source-query?trade_id=${encodeURIComponent(trade.trade_id)}&domain=${encodeURIComponent(check.domain)}&view=${tab}`)
      const d = await res.json()
      if (d.url) window.open(d.url, '_blank', 'noopener')
      else console.error('source-query error:', d)
    } catch (err) { console.error('source-query fetch failed:', err) }
    finally { setSqlOpening(null) }
  }

  // "View source rows" — TWO ways into the raw data behind a check, shown on every
  // check (pass, break, pending) so every number traces to its data:
  //   • Genie   — seeds a natural-language question (in-app panel)
  //   • SQL     — opens the Databricks SQL editor prefilled with the SELECT
  const sourceRowsLink = (check) => {
    const srcFq = sourceTables?.feeds?.[check.domain]
      || (check.domain === 'settlement_readiness' ? sourceTables?.readiness : null)
    const src = srcFq ? srcFq.split('.').pop() : null
    return (
      <div className="source-rows-row">
        {onAskGenie && (
          <button className="source-rows-link" onClick={() => onAskGenie(sourceRowsGenie(trade, check, genieTables))}
            title="Ask Genie for the rows behind this check">
            <span className="srl-icon">✦</span> Ask Genie
          </button>
        )}
        <button className="source-rows-link" onClick={() => openSourceSql(check)}
          disabled={sqlOpening === check.domain}
          title={src ? `Open ${src} and our booking for this trade in the SQL editor` : 'Open the underlying rows in the SQL editor'}>
          <span className="srl-icon">⛃</span> {sqlOpening === check.domain ? 'Opening…' : 'View source rows'}
          {src && <span className="srl-tbl">{src}</span>}
        </button>
      </div>
    )
  }

  const renderBreakDetail = () => {
    if (!selectedBreak) return renderBreakPlaceholder()
    // pending / passed / other non-break → status pane
    if (selectedBreak.status !== 'BREAK') return renderStageDetail(selectedBreak)

    const pb = playbook ? parsePlaybook(playbook[selectedBreak.reason_code] || '') : parsePlaybook('')
    const detailRows = getBreakDetail()

    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
        {/* Header — the redundant top-right "Ask Genie" was removed; the source-rows
            row below carries the Ask Genie entry point. */}
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <span style={{ color: 'var(--txt)', fontWeight: 700, fontSize: '14px' }}>
            {selectedBreak.domain_seq}. {selectedBreak.domain_label}
          </span>
        </div>

        {/* Description */}
        {selectedBreak.break_description && (
          <div style={{ color: 'var(--muted)', fontSize: '12px' }}>
            {selectedBreak.break_description}
          </div>
        )}

        {/* Field-diff table */}
        {detailRows.length > 0 && (
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12px', fontFamily: 'var(--mono)', whiteSpace: 'normal', overflowWrap: 'anywhere' }}>
            <thead>
              <tr style={{ color: 'var(--muted)', fontSize: '10.5px', textTransform: 'uppercase', letterSpacing: '.4px' }}>
                <th style={{ textAlign: 'left', padding: '3px 6px', borderBottom: '1px solid var(--line)' }}>Field</th>
                <th style={{ textAlign: 'left', padding: '3px 6px', borderBottom: '1px solid var(--line)' }}>Our value</th>
                <th style={{ textAlign: 'left', padding: '3px 6px', borderBottom: '1px solid var(--line)' }}>Their value</th>
                <th style={{ textAlign: 'left', padding: '3px 6px', borderBottom: '1px solid var(--line)' }}>Tolerance</th>
              </tr>
            </thead>
            <tbody>
              {detailRows.map((d, i) => (
                <tr key={i} style={{ borderBottom: '1px solid var(--line)', backgroundColor: !d.within_tolerance ? 'rgba(255,93,108,.05)' : 'transparent' }}>
                  <td style={{ color: 'var(--txt)', fontWeight: 600, padding: '4px 6px' }}>{d.field_name}</td>
                  <td style={{ color: 'var(--txt)', padding: '4px 6px' }}>{d.our_value != null ? d.our_value : '—'}</td>
                  <td style={{ color: d.within_tolerance ? 'var(--txt)' : 'var(--bad)', padding: '4px 6px' }}>{d.their_value != null ? d.their_value : '—'}</td>
                  <td style={{ color: 'var(--muted)', padding: '4px 6px' }}>{d.tolerance || 'exact'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {/* Trace to the underlying rows */}
        {sourceRowsLink(selectedBreak)}

        {/* NBA */}
        <div style={{ marginTop: '4px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '7px', marginBottom: '7px' }}>
            <span style={{ color: 'var(--muted)', fontSize: '10px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.5px' }}>
              NEXT-BEST ACTION
            </span>
            <span style={{ color: 'var(--accent)', fontSize: '8.5px', fontWeight: 700, border: '1px solid var(--accent)', borderRadius: '3px', padding: '0 4px', letterSpacing: '.05em' }}>
              AI
            </span>
          </div>
          {(() => {
            const nba = checkNba[selectedBreak.domain]
            if (nbaLoading[selectedBreak.domain] && nba === undefined) {
              return (
                <div className="nba-skeleton" aria-label="Generating recommendation">
                  <div className="sk-line sk-shimmer" style={{ width: '94%' }} />
                  <div className="sk-line sk-shimmer" style={{ width: '88%' }} />
                  <div className="sk-line sk-shimmer" style={{ width: '58%' }} />
                  <div className="nba-skeleton-cap">
                    <span className="nba-skeleton-dot" /> Generating recommendation…
                  </div>
                </div>
              )
            }
            if (nba === '__error__') {
              return <div style={{ color: 'var(--muted)', fontSize: '12px', fontStyle: 'italic' }}>Recommendation unavailable — try again or switch the AI model in admin.</div>
            }
            if (nba === '__none__' || nba == null) {
              return <div style={{ color: 'var(--muted)', fontSize: '12px', fontStyle: 'italic' }}>No recommendation returned.</div>
            }
            return <div style={{ color: 'var(--txt)', fontSize: '12.5px', lineHeight: 1.5 }}>{nba}</div>
          })()}
        </div>

        {/* Chips — Owner / SLA / Executes in. Each sizes to its content and WRAPS
            its value (no ellipsis truncation): "Executes in" text can be a full
            sentence, so it must never clip. Grid with content-sized columns that
            wrap to the next line when they don't fit, so all text is always shown. */}
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
          gap: '10px 18px', marginTop: '12px', paddingTop: '11px',
          borderTop: '1px solid var(--line)',
        }}>
          {[
            { label: 'Owner', value: pb.owner },
            { label: 'SLA', value: pb.sla },
            { label: 'Executes in', value: pb.executes_in }
          ].map((chip, i) => (
            <div key={i} style={{ minWidth: 0 }}>
              <div style={{ color: 'var(--faint)', fontSize: '9px', textTransform: 'uppercase', letterSpacing: '.06em', marginBottom: '2px' }}>
                {chip.label}
              </div>
              <div style={{ color: 'var(--txt)', fontSize: '11.5px', fontWeight: 600,
                            whiteSpace: 'normal', overflowWrap: 'anywhere', lineHeight: 1.4 }}>
                {chip.value || '—'}
              </div>
            </div>
          ))}
        </div>

        {/* Workflow */}
        {workflowStatus[selectedBreak.domain] && (
          <div style={{ marginTop: '4px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '7px', marginBottom: '8px' }}>
              <span style={{ color: 'var(--muted)', fontSize: '10px', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.5px' }}>
                CASE WORKFLOW
              </span>
              <span style={{ color: 'var(--accent)', fontSize: '8.5px', fontWeight: 700, border: '1px solid var(--accent)', borderRadius: '3px', padding: '0 4px', letterSpacing: '.05em' }}>
                LIVE
              </span>
            </div>
            <div style={{ display: 'flex', gap: '3px' }}>
              {['open', 'investigating', 'actioned', 're-matched', 'closed'].map((status) => {
                const isCurrent = workflowStatus[selectedBreak.domain].status === status
                const isDone = ['open', 'investigating', 'actioned', 're-matched', 'closed'].indexOf(status) <= ['open', 'investigating', 'actioned', 're-matched', 'closed'].indexOf(workflowStatus[selectedBreak.domain].status)
                return (
                  <button
                    key={status}
                    onClick={() => handleWorkflowChange(status)}
                    style={{
                      flex: 1,
                      minWidth: 0,
                      fontSize: '10px',
                      fontWeight: isCurrent ? 700 : 500,
                      textTransform: 'uppercase',
                      letterSpacing: '.03em',
                      cursor: 'pointer',
                      padding: '6px 4px',
                      border: 'none',
                      borderBottom: `2px solid ${isCurrent ? 'var(--accent)' : (isDone ? 'var(--muted)' : 'var(--line)')}`,
                      background: isCurrent ? 'var(--accent-wash)' : 'transparent',
                      color: isDone ? 'var(--txt)' : 'var(--faint)',
                      borderRadius: '5px 5px 0 0',
                      fontFamily: 'var(--sans)'
                    }}
                  >
                    {status.replace('-', ' ')}
                  </button>
                )
              })}
            </div>
          </div>
        )}

        {/* ── Remediation: the human round-trip ────────────────────────────────
            Mark the break remediated → an event is appended and streamed through
            the pipeline; the break clears once it lands (a real round-trip, shown
            as "Remediating…" in between). LIVE-only — never on the frozen EOD book. */}
        {canRemediate && (() => {
          const dom = selectedBreak.domain
          const st = remState[dom] || 'idle'
          const landed = remLanded[dom]
          if (st === 'remediated' || landed) {
            return (
              <div className="rem-done">
                <span className="rem-done-check">✓</span>
                <div>
                  <div className="rem-done-title">Remediated</div>
                  <div className="rem-done-sub">
                    {(landed?.resolution_kind || 'resolved')}
                    {landed?.note ? ` · ${landed.note}` : (remReason[dom] ? ` · ${remReason[dom]}` : '')}
                  </div>
                </div>
              </div>
            )
          }
          if (st === 'remediating') {
            return (
              <div className="rem-progress">
                <span className="rem-spinner" />
                <div>
                  <div className="rem-progress-title">Remediating…</div>
                  <div className="rem-progress-sub">Resolution event streaming through the pipeline — clears when it lands.</div>
                </div>
              </div>
            )
          }
          if (st === 'composing' || st === 'submitting') {
            return (
              <div className="rem-composer">
                <div className="rem-composer-head">
                  <span className="rem-composer-label">RESOLUTION NOTE</span>
                  <span className="rem-ai-tag">AI</span>
                  {remReasonLoading[dom] && <span className="rem-composer-loading">drafting…</span>}
                </div>
                <textarea
                  className="rem-textarea"
                  value={remReason[dom] || ''}
                  disabled={st === 'submitting'}
                  placeholder={remReasonLoading[dom] ? 'Drafting a resolution…' : 'Describe how this break was resolved…'}
                  onChange={(e) => setRemReason(prev => ({ ...prev, [dom]: e.target.value }))}
                  rows={2}
                />
                <div className="rem-composer-actions">
                  <button className="rem-btn-cancel" disabled={st === 'submitting'}
                    onClick={() => setRemState(prev => ({ ...prev, [dom]: 'idle' }))}>
                    Cancel
                  </button>
                  <button className="rem-btn-confirm" disabled={st === 'submitting' || !(remReason[dom] || '').trim()}
                    onClick={() => submitRemediation(dom)}>
                    {st === 'submitting' ? 'Submitting…' : 'Confirm remediation'}
                  </button>
                </div>
              </div>
            )
          }
          // idle
          return (
            <button className="rem-mark-btn" onClick={() => openRemediation(dom)}>
              Mark remediated
            </button>
          )
        })()}
      </div>
    )
  }

  // Readiness check
  const readinessStatus = () => {
    if (!readiness) return null
    const st = (readiness.overall_readiness_status || 'READY').toUpperCase()
    const isShort = st === 'SHORTFALL'
    const dotColor = isShort ? 'var(--bad)' : (st === 'CURED' ? '#ffb84d' : 'var(--accent)')
    const label = { 'SHORTFALL': 'Shortfall', 'CURED': 'Cured', 'READY': 'Ready' }[st] || st
    return { label, isShort, dotColor, status: st }
  }

  const rs = readinessStatus()

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      {/* Meta row */}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '18px', paddingBottom: '14px', borderBottom: '1px solid var(--line)' }}>
        {[
          { label: 'Asset class', value: trade?.asset_class },
          { label: 'Executing broker', value: trade?.counterparty_id },
          { label: 'Clearing broker', value: trade?.clearing_broker_name || '—' },
          { label: 'Account / book', value: trade?.account_id && trade?.book ? `${trade.account_id} · ${trade.book}` : '—' },
          { label: 'Custodian', value: trade?.custodian_id || '—' },
          { label: 'Venue', value: trade?.venue },
          { label: 'Trade date', value: trade?.trade_date },
          { label: 'Settle date', value: trade?.settle_date },
          { label: 'Trader', value: trade?.trader },
          { label: 'Order ID', value: trade?.order_id }
        ].map((item, i) => (
          <div key={i}>
            <div style={{ color: 'var(--muted)', fontSize: '10px', textTransform: 'uppercase', letterSpacing: '.5px', marginBottom: '2px' }}>
              {item.label}
            </div>
            <div style={{ color: 'var(--txt)', fontSize: '12.5px', fontWeight: 600, marginTop: '2px' }}>
              {item.value || '—'}
            </div>
          </div>
        ))}
      </div>

      {/* Two-column layout */}
      <div style={{ display: 'flex', gap: '28px', flexWrap: 'wrap' }}>
        {/* LEFT: Reconciliation Checks */}
        <div style={{ flex: 1, minWidth: '360px' }}>
          <div style={{ color: 'var(--muted)', fontSize: '11px', letterSpacing: '1px', marginBottom: '10px', fontWeight: 600, textTransform: 'uppercase' }}>
            Reconciliation Checks
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {checks && checks.map((check) => {
              // A BREAK that's been remediated (event landed in the pipeline, OR the
              // operator just marked it this session) renders as RESOLVED — not red.
              // recon_results still carries status=BREAK (remediation clears at the
              // summary level), so the tile must consult remLanded/remState too.
              // The whole flip is PIPELINE-GATED: remLanded comes from the remediations
              // streaming table, and remState only reaches 'remediated' when that read
              // returns the row. In between (submit → event bubbling through) the tile
              // shows its own "Remediating…" state, so the left mirrors the right and
              // you watch the pipeline drive Break → Remediating… → Remediated.
              const remDone = check.status === 'BREAK' &&
                (!!remLanded[check.domain] || remState[check.domain] === 'remediated')
              const remInFlight = check.status === 'BREAK' && !remDone &&
                (remState[check.domain] === 'submitting' || remState[check.domain] === 'remediating')
              const m = remDone
                ? { color: 'var(--accent)', cls: 'reconciled', label: 'Remediated' }
                : remInFlight
                ? { color: 'var(--pending)', cls: 'pending', label: 'Remediating…' }
                : meta(check.status)
              const isBreakCard = check.status === 'BREAK' && !remDone && !remInFlight   // only OPEN breaks get the red treatment
              const isClickable = check.status !== 'NA'   // breaks + pending + pass are all clickable now
              const isSelected = selectedBreak && selectedBreak.domain === check.domain
              // Open breaks keep the red wash/border; remediated + other clickable cards
              // get a subtle accent border when selected, plain card otherwise. NA inert.
              const bg = isBreakCard
                ? 'var(--badb)'
                : (isSelected ? 'var(--accent-wash)' : 'var(--card)')
              const border = isBreakCard
                ? 'var(--bad)'
                : (isSelected ? 'var(--accent)' : 'var(--line)')
              return (
                <div
                  key={check.domain_seq}
                  onClick={() => handleCheckClick(check)}
                  style={{
                    padding: '10px 12px',
                    backgroundColor: bg,
                    border: `1px solid ${border}`,
                    borderRadius: '8px',
                    cursor: isClickable ? 'pointer' : 'default',
                    transition: 'all .15s'
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center' }}>
                    <span style={{ display: 'inline-block', width: '10px', height: '10px', borderRadius: '50%', backgroundColor: m.color, marginRight: '10px', flexShrink: 0 }} />
                    <span style={{ color: 'var(--txt)', fontWeight: 600, fontSize: '13px' }}>
                      {check.domain_seq}. {check.domain_label}
                    </span>
                    <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <span className="status-pill" style={{ color: m.color, background: m.color === 'var(--accent)' ? 'var(--okb)' : (m.color === 'var(--bad)' ? 'var(--badb)' : 'transparent'), borderColor: m.color === 'var(--accent)' ? 'rgba(109,179,242,.4)' : (m.color === 'var(--bad)' ? 'rgba(255,93,108,.45)' : 'var(--line-hi)') }}>
                        {m.label}
                      </span>
                      {isClickable && <span style={{ color: 'var(--bad)', fontSize: '18px', fontWeight: 700, lineHeight: 1 }}>›</span>}
                    </div>
                  </div>
                  {isBreakCard && (
                    <>
                      {check.break_description && (
                        <div style={{ color: 'var(--muted)', fontSize: '11.5px', marginLeft: '20px', marginTop: '3px' }}>
                          {check.break_description}
                        </div>
                      )}
                      <div style={{ marginLeft: '20px', marginTop: '2px' }}>
                        <span style={{ color: 'var(--muted)', fontSize: '10.5px' }}>root cause: </span>
                        <span style={{ color: 'var(--accent)', fontSize: '10.5px', fontWeight: 600 }}>
                          {check.root_cause || '—'}
                        </span>
                      </div>
                    </>
                  )}
                  {check.status === 'PENDING' && check.break_description && (
                    <div style={{ color: 'var(--muted)', fontSize: '11.5px', marginLeft: '20px', marginTop: '3px' }}>
                      {check.break_description}
                    </div>
                  )}
                </div>
              )
            })}
            {/* NOTE: Settlement Readiness is now the 9th row of `checks` itself
                (recon_results carries domain_seq 9 = settlement_readiness), so it
                renders in the list above like every other check — clickable, with
                its own detail pane. The old standalone readiness card here was a
                SECOND "9. Settlement Readiness" (sourced from the readiness view)
                that duplicated the row and disagreed on status; removed. */}
          </div>
        </div>

        {/* RIGHT: detail panel — the frame reflects the SELECTED check's state, not
            "break by default". Only an OPEN break is red; a passing or remediated check
            is accent, a still-awaiting one is neutral. */}
        {(() => {
          const selStatus = (selectedBreak?.status || '').toUpperCase()
          const selRemediated = selStatus === 'BREAK' &&
            (!!remLanded[selectedBreak.domain] || remState[selectedBreak.domain] === 'remediated')
          const openBreak = selStatus === 'BREAK' && !selRemediated
          const frame = openBreak
            ? { background: 'rgba(255,93,108,.06)', border: '1px solid rgba(255,93,108,.13)', borderLeft: '3px solid var(--bad)' }
            : (selStatus === 'PASS' || selStatus === 'RECONCILED' || selRemediated)
            ? { background: 'var(--okb)', border: '1px solid rgba(109,179,242,.2)', borderLeft: '3px solid var(--accent)' }
            : { background: 'var(--card)', border: '1px solid var(--line)', borderLeft: '3px solid var(--line-hi)' }
          const panelLabel = openBreak ? 'Break Detail'
            : (selStatus === 'PASS' || selStatus === 'RECONCILED') ? 'Check Detail'
            : selRemediated ? 'Remediation Detail'
            : selectedBreak ? 'Check Detail' : 'Break Detail'
          return (
            <div style={{ flex: 1.1, minWidth: '420px' }}>
              <div style={{ color: 'var(--muted)', fontSize: '11px', letterSpacing: '1px', marginBottom: '10px', fontWeight: 600, textTransform: 'uppercase' }}>
                {panelLabel}
              </div>
              <div style={{ padding: '14px 16px', borderRadius: '10px', ...frame }}>
                {renderBreakDetail()}
              </div>
            </div>
          )
        })()}
      </div>

      {/* FIX Provenance */}
      {fix_messages && fix_messages.length > 0 && (
        <div style={{ marginTop: '8px' }}>
          <div style={{ color: 'var(--muted)', fontSize: '11px', letterSpacing: '1px', marginBottom: '10px', fontWeight: 600, textTransform: 'uppercase' }}>
            NYFIX Provenance — Fix Execution Reports
          </div>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px', fontFamily: 'var(--mono)' }}>
            <thead>
              <tr style={{ color: 'var(--muted)', fontSize: '9.5px', textTransform: 'uppercase', letterSpacing: '.4px' }}>
                <th style={{ textAlign: 'left', padding: '4px 8px' }}>Seq</th>
                <th style={{ textAlign: 'left', padding: '4px 8px' }}>35=ExecType</th>
                <th style={{ textAlign: 'left', padding: '4px 8px' }}>39=OrdStatus</th>
                <th style={{ textAlign: 'left', padding: '4px 8px' }}>Sym</th>
                <th style={{ textAlign: 'left', padding: '4px 8px' }}>Side</th>
                <th style={{ textAlign: 'left', padding: '4px 8px' }}>LastQty</th>
                <th style={{ textAlign: 'left', padding: '4px 8px' }}>LastPx</th>
                <th style={{ textAlign: 'left', padding: '4px 8px' }}>LeavesQty</th>
                <th style={{ textAlign: 'left', padding: '4px 8px' }}>CumQty</th>
                <th style={{ textAlign: 'left', padding: '4px 8px' }}>TransactTime</th>
              </tr>
            </thead>
            <tbody>
              {fix_messages.map((msg, i) => (
                <tr key={i} style={{ borderBottom: '1px solid var(--line)' }}>
                  <td style={{ color: 'var(--txt)', padding: '3px 8px' }}>{msg.msg_seq_num}</td>
                  <td style={{ color: 'var(--txt)', padding: '3px 8px' }}>{msg.exec_type}</td>
                  <td style={{ color: 'var(--txt)', padding: '3px 8px' }}>{msg.ord_status}</td>
                  <td style={{ color: 'var(--txt)', padding: '3px 8px' }}>{msg.symbol}</td>
                  <td style={{ color: 'var(--txt)', padding: '3px 8px' }}>{msg.side === '1' ? 'Buy' : 'Sell'}</td>
                  <td style={{ color: 'var(--txt)', padding: '3px 8px' }}>{msg.last_qty ? Number(msg.last_qty).toLocaleString() : '—'}</td>
                  <td style={{ color: 'var(--txt)', padding: '3px 8px' }}>{msg.last_px || '—'}</td>
                  <td style={{ color: 'var(--txt)', padding: '3px 8px' }}>{msg.leaves_qty != null ? Number(msg.leaves_qty).toLocaleString() : '—'}</td>
                  <td style={{ color: 'var(--txt)', padding: '3px 8px' }}>{msg.cum_qty != null ? Number(msg.cum_qty).toLocaleString() : '—'}</td>
                  <td style={{ color: 'var(--txt)', padding: '3px 8px', fontSize: '10px' }}>{msg.transact_time}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
