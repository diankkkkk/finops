import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useBrand, brandSlug } from '../useAppConfig'
import type { GenieResponse } from '../types'
import { GenieResult } from './GenieResult'
import { downloadThreadPdf } from './geniePdf'

interface ChatMsg {
  role: 'user' | 'genie'
  text: string
  sql?: string | null
  columns?: string[] | null
  rows?: string[][] | null
}

const PLACEHOLDER = "What's the demand trend by asset class over the last 90 days?"

const SUGGESTIONS = [
  "What's the demand trend by asset class over the last 90 days?",
  'Top 10 clients by traded notional',
  'Which client segment drives the most Rates flow?',
  'Where is exchange-traded volume concentrated by region?',
  'Which hedge-fund clients have the highest cross-sell propensity?',
  'Demand by venue type',
]

/** Terminal-styled Genie agent. Reuses the existing Genie (BI text-to-SQL)
 *  endpoints; only the rendering is monospace/terminal. */
export function TerminalGenie({ onClose }: { onClose: () => void }) {
  const brand = useBrand()
  const [messages, setMessages] = useState<ChatMsg[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const convId = useRef<string | null>(null)
  const bodyRef = useRef<HTMLDivElement>(null)
  const inRef = useRef<HTMLInputElement>(null)

  useEffect(() => { inRef.current?.focus() }, [])
  const scroll = () =>
    setTimeout(() => bodyRef.current?.scrollTo({ top: 1e6, behavior: 'smooth' }), 50)

  async function send(text: string) {
    if (!text.trim() || busy) return
    setMessages((m) => [...m, { role: 'user', text }])
    setInput('')
    setBusy(true)
    scroll()
    try {
      const resp: GenieResponse = convId.current
        ? await api.genieAsk(convId.current, text)
        : await api.genieStart(text)
      convId.current = resp.conversation_id
      setMessages((m) => [
        ...m,
        {
          role: 'genie',
          text: resp.answer || '(no answer returned)',
          sql: resp.generated_sql,
          columns: resp.columns,
          rows: resp.rows,
        },
      ])
    } catch (e) {
      setMessages((m) => [...m, { role: 'genie', text: `ERROR: ${String(e)}` }])
    } finally {
      setBusy(false)
      scroll()
    }
  }

  function exportPdf() {
    const turns: { question: string; answer: string; sql?: string | null; columns?: string[] | null; rows?: string[][] | null }[] = []
    for (let i = 0; i < messages.length; i++) {
      const m = messages[i]
      if (m.role !== 'user') continue
      const a = messages[i + 1]
      turns.push({
        question: m.text,
        answer: a && a.role === 'genie' ? a.text : '',
        sql: a && a.role === 'genie' ? a.sql : null,
        columns: a && a.role === 'genie' ? a.columns : null,
        rows: a && a.role === 'genie' ? a.rows : null,
      })
    }
    if (turns.length === 0) return
    downloadThreadPdf(turns, `${brand} — Research Agent transcript`, `${brandSlug(brand)}-research-agent-transcript.pdf`)
  }

  const hasExchange = messages.some((m) => m.role === 'genie')

  return (
    <div className="term-genie-overlay" onClick={onClose}>
      <div className="term-genie" onClick={(e) => e.stopPropagation()}>
        <div className="term-genie-head">
          <span>RESEARCH AGENT // AI/BI GENIE — TEXT-TO-SQL</span>
          <div className="term-genie-head-actions">
            {hasExchange && (
              <button className="term-fn term-genie-pdf" onClick={exportPdf} type="button">DOWNLOAD PDF</button>
            )}
            <button className="term-alert-x" onClick={onClose} aria-label="Close">×</button>
          </div>
        </div>
        <div className="term-genie-body" ref={bodyRef}>
          {messages.length === 0 && (
            <div className="term-genie-empty">
              {'>_'} ASK IN PLAIN ENGLISH ACROSS DEMAND, FLOW, AND CLIENTS.
              <div className="term-genie-chips">
                {SUGGESTIONS.map((q) => (
                  <button key={q} className="term-genie-chip" onClick={() => send(q)} disabled={busy} type="button">
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`term-msg ${m.role}`}>
              <span className="term-msg-mark">{m.role === 'user' ? '>_' : 'AI'}</span>
              <div className="term-msg-content">
                <div className="term-msg-text">{m.text}</div>
                {m.sql && <pre className="term-sql">{m.sql}</pre>}
                {m.columns && m.rows && m.rows.length > 0 && (
                  <GenieResult columns={m.columns} rows={m.rows} variant="term" />
                )}
              </div>
            </div>
          ))}
          {busy && <div className="term-genie-thinking">GENIE IS THINKING…</div>}
        </div>
        {messages.length > 0 && (
          <div className="term-genie-suggest-row">
            {SUGGESTIONS.map((q) => (
              <button key={q} className="term-genie-chip sm" onClick={() => send(q)} disabled={busy} type="button" title={q}>
                {q}
              </button>
            ))}
          </div>
        )}
        <div className="term-genie-foot">
          <span className="term-prompt">{'>_'}</span>
          <input
            ref={inRef}
            value={input}
            spellCheck={false}
            autoComplete="off"
            placeholder={PLACEHOLDER}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && send(input)}
            disabled={busy}
          />
          <button className="term-fn" onClick={() => send(input)} disabled={busy}>ASK</button>
        </div>
      </div>
    </div>
  )
}
