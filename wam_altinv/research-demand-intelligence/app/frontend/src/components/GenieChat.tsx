import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { api } from '../api'
import { useBrand, brandSlug } from '../useAppConfig'
import type { GenieResponse } from '../types'
import { InfoButton } from './InfoButton'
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

interface GenieProps {
  open: boolean
  onOpen: () => void
  onClose: () => void
  /**
   * A contextual question to auto-send once when the sheet opens. Each distinct
   * seed value fires exactly once (guarded below), so the same name asked again
   * after a manual close re-asks, while manual use is never disturbed.
   */
  seed?: string | null
}

const ChatIcon = () => (
  <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
    <path
      d="M2.5 3.5h11v7h-7l-2.5 2.5v-2.5h-1.5z"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.3"
      strokeLinejoin="round"
    />
  </svg>
)

export function GenieChat({ open, onOpen, onClose, seed }: GenieProps) {
  const brand = useBrand()
  const [messages, setMessages] = useState<ChatMsg[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const convId = useRef<string | null>(null)
  const bodyRef = useRef<HTMLDivElement>(null)
  const sentSeed = useRef<string | null>(null)
  const sendRef = useRef<(text: string) => void>(() => {})

  const scroll = () => setTimeout(() => bodyRef.current?.scrollTo({ top: 1e6, behavior: 'smooth' }), 50)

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
      setMessages((m) => [...m, { role: 'genie', text: `Error contacting Genie: ${String(e)}` }])
    } finally {
      setBusy(false)
      scroll()
    }
  }

  // Keep a stable reference to the latest `send` so the seed effect can fire it
  // without re-running on every render.
  sendRef.current = send

  // Lock background page scroll while the sheet is open, so the wheel acts on the
  // sheet body (with overscroll-behavior: contain) instead of the page behind it.
  useEffect(() => {
    if (!open) return
    const root = document.documentElement
    const prevRoot = root.style.overflow
    const prevBody = document.body.style.overflow
    root.style.overflow = 'hidden'
    document.body.style.overflow = 'hidden'
    return () => {
      root.style.overflow = prevRoot
      document.body.style.overflow = prevBody
    }
  }, [open])

  // Auto-send a contextual seed question once per distinct seed value, but only
  // while the sheet is open. Manual Genie use (no seed) is never affected.
  useEffect(() => {
    if (!open || !seed) return
    if (sentSeed.current === seed) return
    sentSeed.current = seed
    sendRef.current(seed)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, seed])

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

  if (!open) {
    return (
      <button className="genie-launcher" onClick={onOpen} aria-label="Open Research Agent">
        <span className="genie-launcher-icon"><ChatIcon /></span>
        <span className="genie-launcher-label">Ask the Research Agent</span>
        <span className="genie-launcher-hint">Ask the data</span>
      </button>
    )
  }

  return (
    <div className="genie-sheet-scrim" onClick={onClose}>
      <div className="genie genie-sheet" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Research Agent">
      <div className="genie-head">
        <div className="t">
          Research Agent
          <InfoButton feature="genie" />
          <div className="genie-head-actions">
            {hasExchange && (
              <button className="genie-pdf" onClick={exportPdf} type="button" aria-label="Download conversation as PDF">
                Download PDF
              </button>
            )}
            <button className="genie-collapse" onClick={onClose} aria-label="Close Research Agent">
              ⌄
            </button>
          </div>
        </div>
        <div className="s">Ask in plain English across demand, flow, and clients.</div>
      </div>
      <div className="genie-body" ref={bodyRef}>
        {messages.length === 0 && (
          <div className="empty">
            <div className="empty-lead">Try one of these — they run instantly.</div>
            <div className="genie-chips">
              {SUGGESTIONS.map((q) => (
                <button key={q} className="genie-chip" onClick={() => send(q)} disabled={busy} type="button">
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            {m.role === 'genie' ? (
              <div className="md"><ReactMarkdown>{m.text}</ReactMarkdown></div>
            ) : (
              <div>{m.text}</div>
            )}
            {m.sql && (
              <details className="genie-sql">
                <summary>Show query</summary>
                <div className="sql">{m.sql}</div>
              </details>
            )}
            {m.columns && m.rows && m.rows.length > 0 && (
              <GenieResult columns={m.columns} rows={m.rows} variant="rail" />
            )}
          </div>
        ))}
        {busy && <div className="thinking"><span className="spinner" /> Genie is thinking…</div>}
      </div>
      {messages.length > 0 && (
        <div className="genie-suggest-row">
          {SUGGESTIONS.map((q) => (
            <button key={q} className="genie-chip sm" onClick={() => send(q)} disabled={busy} type="button" title={q}>
              {q}
            </button>
          ))}
        </div>
      )}
      <div className="genie-foot">
        <input
          value={input}
          placeholder={PLACEHOLDER}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && send(input)}
          disabled={busy}
        />
        <button className="btn primary sm" onClick={() => send(input)} disabled={busy}>
          Ask
        </button>
      </div>
      </div>
    </div>
  )
}
