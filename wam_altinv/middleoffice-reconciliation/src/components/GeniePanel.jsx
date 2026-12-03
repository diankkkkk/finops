import { useState, useEffect, useRef } from 'react'

/**
 * Slide-in Genie panel. Opened from any "Ask Genie" entry point with an optional
 * seed question (pre-filled and auto-asked). Proxies the Conversation API through
 * the backend and renders the answer inline: natural-language text, the generated
 * SQL (collapsible), and a compact result grid. Follow-up questions continue the
 * same conversation.
 */
export default function GeniePanel({ open, onClose, seedQuestion, seedSuggestions, seedTitle, seedKey }) {
  const [input, setInput] = useState('')
  const [turns, setTurns] = useState([])   // [{q, payload|null, loading, error}]
  const [convId, setConvId] = useState(null)
  const [busy, setBusy] = useState(false)
  const scrollRef = useRef(null)
  const inputRef = useRef(null)

  // Update the most-recent loading turn in place.
  const patchLoadingTurn = (patch) => setTurns(prev => {
    const copy = [...prev]
    for (let i = copy.length - 1; i >= 0; i--) {
      if (copy[i].loading) { copy[i] = { ...copy[i], ...patch }; break }
    }
    return copy
  })

  // Human labels for Genie's internal statuses, so the wait feels alive.
  const statusLabel = (s) => ({
    SUBMITTED: 'Sending…', FILTERING_CONTEXT: 'Understanding the question…',
    ASKING_AI: 'Generating the query…', PENDING_WAREHOUSE: 'Running the query…',
    EXECUTING_QUERY: 'Running the query…', COMPLETED: 'Summarizing…',
  }[s] || 'Querying reconciliation data…')

  const ask = async (question) => {
    const q = (question ?? input).trim()
    if (!q || busy) return
    setBusy(true)
    setInput('')
    setTurns(prev => [...prev, { q, payload: null, loading: true, error: null, statusText: 'Sending…' }])
    try {
      // 1) kick off — returns ids immediately (no long server-side block)
      const startRes = await fetch('/data/genie/start', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q, conversation_id: convId }),
      })
      const start = await startRes.json()
      if (start.error) throw new Error(start.error)
      const { conversation_id, message_id } = start
      if (conversation_id) setConvId(conversation_id)
      if (!message_id) throw new Error('Genie did not start')

      // 2) poll every 2s until done (or ~3 min safety cap)
      const deadline = Date.now() + 185000
      // eslint-disable-next-line no-constant-condition
      while (true) {
        await new Promise(r => setTimeout(r, 2000))
        if (Date.now() > deadline) throw new Error('Timed out')
        const pollRes = await fetch('/data/genie/poll', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ conversation_id, message_id }),
        })
        const data = await pollRes.json()
        if (data.status === 'pending') { patchLoadingTurn({ statusText: statusLabel(data.genie_status) }); continue }
        if (data.status === 'error') throw new Error(data.error || 'Genie failed')
        // done
        patchLoadingTurn({ payload: data, loading: false })
        break
      }
    } catch (err) {
      patchLoadingTurn({ loading: false, error: err.message })
    } finally {
      setBusy(false)
    }
  }

  // On open: reset the conversation. Auto-ask ONLY when given a single seed
  // question (e.g. a panel-level "summarize X" entry). When given seed
  // SUGGESTIONS (e.g. a specific break), show them as options to pick from
  // instead of firing one canned question. Otherwise just focus the input.
  useEffect(() => {
    if (!open) return
    setTurns([]); setConvId(null)
    if (seedQuestion && !seedSuggestions) {
      ask(seedQuestion)
    } else {
      setTimeout(() => inputRef.current?.focus(), 300)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, seedKey])

  // Auto-scroll to the newest turn.
  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [turns])

  return (
    <>
      {open && <div className="genie-scrim" onClick={onClose} />}
      <div className={`genie-panel ${open ? 'open' : ''}`} role="dialog" aria-label="Ask Genie">
        <div className="genie-head">
          <div className="genie-head-title">
            <span className="genie-spark" aria-hidden="true">✦</span>
            Ask Genie
            <span className="genie-sub">Reconciliation data</span>
          </div>
          <button className="genie-close" onClick={onClose} aria-label="Close">✕</button>
        </div>

        <div className="genie-body" ref={scrollRef}>
          {turns.length === 0 && (
            <div className="genie-empty">
              <div className="genie-empty-spark">✦</div>
              <div className="genie-empty-title">{seedTitle || "Ask about today's book"}</div>
              <div className="genie-empty-hint">
                {seedSuggestions
                  ? 'Pick a question about this break, or type your own below.'
                  : 'Breaks, root causes, settlement readiness, pods, counterparties, netting, failure-rate trends.'}
              </div>
              <div className="genie-suggestions">
                {(seedSuggestions || [
                  'How many breaks are there and what are the top root causes?',
                  'Which source pods have the highest break rate?',
                  'Which currencies are short on settlement readiness?',
                  'Show breaking notional by counterparty',
                ]).map((s, i) => (
                  <button key={i} className="genie-suggestion" onClick={() => ask(s)}>{s}</button>
                ))}
              </div>
            </div>
          )}

          {turns.map((t, i) => (
            <GenieTurn key={i} turn={t} />
          ))}
        </div>

        <form className="genie-input-row" onSubmit={(e) => { e.preventDefault(); ask() }}>
          <input
            ref={inputRef}
            className="genie-input"
            placeholder={busy ? 'Genie is thinking…' : 'Ask a follow-up…'}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={busy}
          />
          <button className="genie-send" type="submit" disabled={busy || !input.trim()}>Ask</button>
        </form>
      </div>
    </>
  )
}

function GenieTurn({ turn }) {
  const [showSql, setShowSql] = useState(false)
  const { q, payload, loading, error, statusText } = turn
  return (
    <div className="genie-turn">
      <div className="genie-q"><span className="genie-q-badge">You</span>{q}</div>
      <div className="genie-a">
        {loading ? (
          <div className="genie-thinking">
            <span className="genie-thinking-dot" /><span className="genie-thinking-dot" /><span className="genie-thinking-dot" />
            <span className="genie-thinking-lbl">{statusText || 'Querying reconciliation data…'}</span>
          </div>
        ) : error ? (
          <div className="genie-error">Couldn't answer: {error}</div>
        ) : payload ? (
          <>
            {payload.answer_text && <div className="genie-answer">{renderAnswer(payload.answer_text)}</div>}
            {payload.columns?.length > 0 && payload.rows?.length > 0 && (
              <div className="genie-table-wrap">
                <table className="genie-table">
                  <thead><tr>{payload.columns.map((c, i) => <th key={i}>{c}</th>)}</tr></thead>
                  <tbody>
                    {payload.rows.map((r, ri) => (
                      <tr key={ri}>{r.map((cell, ci) => <td key={ci}>{fmtCell(cell)}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
                {payload.row_count > payload.rows.length && (
                  <div className="genie-table-more">Showing {payload.rows.length} of {payload.row_count} rows</div>
                )}
              </div>
            )}
            {payload.sql && (
              <div className="genie-sql">
                <button className="genie-sql-toggle" onClick={() => setShowSql(v => !v)}>
                  {showSql ? '▾' : '▸'} SQL
                </button>
                {showSql && <pre className="genie-sql-code">{payload.sql}</pre>}
              </div>
            )}
            {!payload.answer_text && !payload.rows?.length && (
              <div className="genie-error">No answer returned.</div>
            )}
          </>
        ) : null}
      </div>
    </div>
  )
}

// Light markdown: **bold** and simple line breaks (Genie returns markdown-ish text).
function renderAnswer(text) {
  const lines = text.split('\n')
  return lines.map((line, li) => {
    const parts = line.split(/(\*\*[^*]+\*\*)/g).map((p, pi) =>
      p.startsWith('**') && p.endsWith('**')
        ? <strong key={pi}>{p.slice(2, -2)}</strong>
        : <span key={pi}>{p}</span>
    )
    return <div key={li} className="genie-answer-line">{parts}</div>
  })
}

function fmtCell(v) {
  if (v == null) return '—'
  const n = Number(v)
  if (!isNaN(n) && v !== '' && String(v).trim() !== '') {
    // rate-looking fractions → %, big numbers → grouped
    if (n > 0 && n < 1) return (n * 100).toFixed(1) + '%'
    if (Math.abs(n) >= 1000) return n.toLocaleString()
    return String(v)
  }
  return String(v)
}
