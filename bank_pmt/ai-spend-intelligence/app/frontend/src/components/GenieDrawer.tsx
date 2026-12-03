import { useCallback, useEffect, useRef, useState } from "react"
import { Sparkles, X, Send, Check, Loader2, ChevronRight } from "lucide-react"
import { streamGenie, type GenieEvent } from "../lib/genieStream"

interface Step { label: string; done: boolean }
interface Msg {
  role: "user" | "assistant"
  text: string
  sql?: string
  columns?: string[] | null
  rows?: Record<string, unknown>[]
  steps?: Step[]
  suggested?: string[]
  streaming?: boolean
}

export function GenieDrawer({
  open, onClose, seedQuestions, pendingQuestion, onConsumed,
}: {
  open: boolean
  onClose: () => void
  seedQuestions: string[]
  pendingQuestion: string | null
  onConsumed: () => void
}) {
  const [messages, setMessages] = useState<Msg[]>([])
  const [input, setInput] = useState("")
  const [busy, setBusy] = useState(false)
  const [convId, setConvId] = useState<string | null>(null)
  const logRef = useRef<HTMLDivElement>(null)
  const reqSeq = useRef(0)
  const abortRef = useRef<AbortController | null>(null)

  const send = useCallback(async (question: string) => {
    const q = question.trim()
    if (!q || busy) return
    // stale-guard: bump id, abort any in-flight stream
    reqSeq.current += 1
    const myReq = reqSeq.current
    abortRef.current?.abort()
    const ctrl = new AbortController()
    abortRef.current = ctrl

    setInput("")
    setBusy(true)
    setMessages((m) => [
      ...m.slice(-11),
      { role: "user", text: q },
      { role: "assistant", text: "", steps: [], streaming: true },
    ])
    const idx = () => -1 // assistant is always last

    const patchAssistant = (fn: (a: Msg) => Msg) => {
      setMessages((m) => {
        const copy = [...m]
        for (let i = copy.length - 1; i >= 0; i--) {
          if (copy[i].role === "assistant") { copy[i] = fn(copy[i]); break }
        }
        return copy
      })
    }

    try {
      await streamGenie(q, convId, (e: GenieEvent) => {
        if (myReq !== reqSeq.current) return // stale
        if (e.type === "status" || e.type === "tool_start") {
          patchAssistant((a) => ({ ...a, steps: [...(a.steps || []).map((s) => ({ ...s, done: true })), { label: e.message || e.tool || "…", done: false }] }))
        } else if (e.type === "sql") {
          patchAssistant((a) => ({ ...a, sql: e.sql }))
        } else if (e.type === "tool_result") {
          patchAssistant((a) => ({ ...a, columns: e.columns, rows: e.rows, steps: (a.steps || []).map((s) => ({ ...s, done: true })) }))
        } else if (e.type === "token") {
          patchAssistant((a) => ({ ...a, text: a.text + (e.text || "") }))
        } else if (e.type === "suggested_questions") {
          patchAssistant((a) => ({ ...a, suggested: e.questions }))
        } else if (e.type === "done") {
          if (e.conversation_id) setConvId(e.conversation_id)
          patchAssistant((a) => ({ ...a, streaming: false, steps: (a.steps || []).map((s) => ({ ...s, done: true })) }))
        } else if (e.type === "error") {
          patchAssistant((a) => ({ ...a, text: a.text || `Sorry — ${e.message}`, streaming: false }))
        }
      }, ctrl.signal)
    } catch (err) {
      if ((err as Error).name !== "AbortError" && myReq === reqSeq.current) {
        patchAssistant((a) => ({ ...a, text: a.text || `Error: ${(err as Error).message}`, streaming: false }))
      }
    } finally {
      if (myReq === reqSeq.current) setBusy(false)
    }
  }, [busy, convId])

  useEffect(() => {
    if (open && pendingQuestion) {
      onConsumed()
      void send(pendingQuestion)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, pendingQuestion])

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight
  }, [messages])

  useEffect(() => () => abortRef.current?.abort(), [])

  if (!open) return null

  return (
    <>
      <button className="drawer-scrim" aria-label="Close" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="true" aria-label="Genie Assistant">
        <div className="drawer-head">
          <div style={{ display: "flex", alignItems: "center", gap: 12, minWidth: 0 }}>
            <div className="ico"><Sparkles size={20} /></div>
            <div style={{ minWidth: 0 }}>
              <h2>Genie · AI Spend Intelligence</h2>
              <p>Query against the governed Genie space</p>
            </div>
          </div>
          <button onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>

        <div className="drawer-log" ref={logRef}>
          {messages.length === 0 && (
            <div style={{ margin: "auto", textAlign: "center", color: "var(--muted)", padding: 24 }}>
              <Sparkles size={38} strokeWidth={1.2} style={{ color: "var(--nav-active-ink)", opacity: .6 }} />
              <p style={{ fontWeight: 600, color: "var(--ink)", marginTop: 10 }}>Ask the cockpit a question</p>
              <p style={{ fontSize: 12, marginTop: 4 }}>Watch it plan, query the governed tables, and stream the answer.</p>
              <div className="gsug" style={{ justifyContent: "center", marginTop: 14 }}>
                {seedQuestions.map((qq) => <button key={qq} onClick={() => void send(qq)}>{qq}</button>)}
              </div>
            </div>
          )}

          {messages.map((m, i) => (
            <div key={i} className={`gmsg ${m.role}`}>
              {m.role === "assistant" && m.steps && m.steps.length > 0 && (
                <div className="gsteps">
                  {m.steps.map((s, si) => (
                    <div className="gstep" key={si}>
                      {s.done ? <Check size={13} className="ok" /> : <Loader2 size={13} className="spin" />}
                      <span style={{ opacity: s.done ? 0.75 : 1 }}>{s.label}</span>
                    </div>
                  ))}
                </div>
              )}
              {m.sql && (
                <details className="sqlwrap">
                  <summary><ChevronRight size={13} className="chev" /> View SQL query</summary>
                  <div className="sqlbox">{m.sql}</div>
                </details>
              )}
              {m.columns && m.rows && m.rows.length > 0 && (
                <table className="gtable">
                  <thead><tr>{m.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
                  <tbody>
                    {m.rows.slice(0, 8).map((row, ri) => (
                      <tr key={ri}>{m.columns!.map((c) => <td key={c}>{String((row as Record<string, unknown>)[c] ?? "")}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
              )}
              {m.text && <div style={{ whiteSpace: "pre-wrap", marginTop: m.sql || m.steps?.length ? 8 : 0 }}>{m.text}{m.streaming && <span className="cursor">▋</span>}</div>}
              {m.suggested && m.suggested.length > 0 && !m.streaming && (
                <div className="gsug" style={{ marginTop: 10 }}>
                  {m.suggested.map((s) => <button key={s} onClick={() => void send(s)}>{s}</button>)}
                </div>
              )}
            </div>
          ))}
        </div>

        <div className="drawer-foot">
          <textarea
            rows={1}
            value={input}
            placeholder="Ask Genie…"
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(input) } }}
          />
          <button onClick={() => void send(input)} disabled={busy || !input.trim()} aria-label="Send"><Send size={18} /></button>
        </div>
      </aside>
    </>
  )
}
