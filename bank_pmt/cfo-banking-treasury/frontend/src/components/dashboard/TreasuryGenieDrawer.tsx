import { useState, useRef, useEffect, useCallback } from "react"
import { Sparkles, X } from "lucide-react"
import {
  getTreasuryGenieScript,
  getTreasuryGenieSurfaceTitle,
  type GenieScriptMsg,
  type GenieTable,
} from "../../lib/treasury_genie_scripts"

export interface TreasuryGenieDrawerProps {
  open: boolean
  onClose: () => void
  /** Script key from tile / panel; drives scripted conversation */
  scriptId: string | null
}

/**
 * Genie-style drawer — same interaction pattern as Harbor Sentinel GenieFloatingChat:
 * click empty transcript to reveal the next scripted prompt, Send advances the script with typing delay.
 */
export function TreasuryGenieDrawer({ open, onClose, scriptId }: TreasuryGenieDrawerProps) {
  const [messages, setMsgs] = useState<GenieScriptMsg[]>([])
  const [scriptIdx, setSIdx] = useState(0)
  const [isTyping, setTyping] = useState(false)
  const [hasActed, setActed] = useState(false)
  const [input, setInput] = useState("")
  const [waiting, setWaiting] = useState(false)
  const panelRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const prevOpen = useRef(false)
  const prevScript = useRef<string | null>(null)

  const script = getTreasuryGenieScript(scriptId ?? undefined)
  const surfaceTitle = getTreasuryGenieSurfaceTitle(scriptId ?? undefined)
  const scriptKey = `${scriptId ?? "none"}`

  const reset = useCallback(() => {
    setMsgs([])
    setSIdx(0)
    setTyping(false)
    setActed(false)
    setInput("")
    setWaiting(false)
  }, [])

  useEffect(() => {
    if (open && (!prevOpen.current || prevScript.current !== scriptKey)) {
      reset()
      prevScript.current = scriptKey
    }
    prevOpen.current = open
  }, [open, scriptKey, reset])

  function revealPrompt() {
    if (waiting || isTyping) return
    if (input.trim()) return
    let idx = scriptIdx
    while (idx < script.length && script[idx].r !== "user") idx++
    if (idx >= script.length) return
    setInput(script[idx].t)
    setWaiting(true)
    setTimeout(() => inputRef.current?.focus(), 80)
  }

  function handleSend() {
    if (!waiting || !input.trim()) return
    const userMsg: GenieScriptMsg = { r: "user", t: input }
    setMsgs((prev) => [...prev, userMsg])
    setInput("")
    setWaiting(false)

    let userIdx = scriptIdx
    while (userIdx < script.length && script[userIdx].r !== "user") userIdx++
    const nextIdx = userIdx + 1

    if (nextIdx < script.length && script[nextIdx].r === "assistant") {
      const assistantMsg = script[nextIdx]
      const typingDelay = 800
      const responseDelay = typingDelay + 2200 + Math.random() * 1400
      setTimeout(() => setTyping(true), typingDelay)
      setTimeout(() => {
        setTyping(false)
        setMsgs((prev) => [...prev, assistantMsg])
        setSIdx(nextIdx + 1)
      }, responseDelay)
    } else {
      setSIdx(nextIdx)
    }
  }

  useEffect(() => {
    if (panelRef.current) panelRef.current.scrollTop = panelRef.current.scrollHeight
  }, [messages, isTyping, open])

  useEffect(() => {
    const el = inputRef.current
    if (!el) return
    el.style.height = "auto"
    el.style.height = `${Math.min(el.scrollHeight, 120)}px`
  }, [input])

  function handleAction() {
    setActed(true)
  }

  function renderTable(tbl: GenieTable) {
    return (
      <table className="genie-table">
        <thead>
          <tr>
            {tbl.cols.map((c, i) => (
              <th key={i}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tbl.rows.map((row, ri) => (
            <tr key={ri}>
              {row.map((cell, ci) => (
                <td key={ci}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    )
  }

  function renderMsgText(text: string) {
    return String(text).replace(/\*\*/g, "")
  }

  const allDone = scriptIdx >= script.length && messages.length > 0 && !isTyping && !waiting

  if (!open) return null

  return (
    <>
      <button
        type="button"
        className="fixed inset-0 z-[1098] bg-black/40 backdrop-blur-[2px]"
        aria-label="Close Genie"
        onClick={onClose}
      />
      <aside
        className="fixed top-0 right-0 bottom-0 z-[1099] w-full max-w-[min(100vw,460px)] bg-card shadow-[-8px_0_40px_rgba(0,0,0,0.12)] border-l border-border flex flex-col"
        role="dialog"
        aria-modal="true"
        aria-labelledby="treasury-genie-title"
      >
        <div
          className="shrink-0 px-5 py-4 text-primary-foreground flex items-start justify-between gap-3"
          style={{
            background:
              "linear-gradient(135deg, hsl(152 55% 24%) 0%, hsl(152 55% 36%) 50%, hsl(215 28% 28%) 100%)",
          }}
        >
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-white/15 flex items-center justify-center shrink-0">
              <Sparkles className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <h2 id="treasury-genie-title" className="text-[15px] font-bold leading-tight truncate">
                Genie Assistant
              </h2>
              <p className="text-[11px] opacity-85 mt-0.5 truncate">{surfaceTitle}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-lg bg-white/10 hover:bg-white/20 transition-colors shrink-0"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div
          ref={panelRef}
          role="log"
          onClick={revealPrompt}
          className="flex-1 overflow-y-auto px-4 py-4 flex flex-col gap-3.5"
          style={{
            cursor: !waiting && !isTyping && input === "" ? "pointer" : "default",
          }}
        >
          {messages.length === 0 && !isTyping && !waiting && (
            <div className="flex-1 flex flex-col items-center justify-center py-12 px-4 text-muted-foreground text-sm min-h-[200px]">
              <Sparkles className="w-10 h-10 mb-3 opacity-50 text-primary" strokeWidth={1.25} />
              <p className="text-center font-medium text-foreground/80">Click to continue</p>
              <p className="text-center text-xs mt-1 text-muted-foreground max-w-[280px]">
                Conversation for <span className="font-semibold text-foreground">{surfaceTitle}</span>.
              </p>
            </div>
          )}

          {messages.map((msg, i) => {
            const isLast = i === messages.length - 1 && allDone
            return (
              <div
                key={`${i}-${msg.t.slice(0, 12)}`}
                className={`flex ${msg.r === "user" ? "justify-end" : "justify-start"}`}
              >
                <div className={`genie-msg ${msg.r}`}>
                  <div className="whitespace-pre-wrap text-sm leading-relaxed">{renderMsgText(msg.t)}</div>
                  {msg.tbl ? renderTable(msg.tbl) : null}
                  {isLast && msg.act ? (
                    <div className="mt-2">
                      {hasActed ? (
                        <div className="genie-action-done">
                          <span className="inline-flex items-center gap-1.5">
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                              <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                            </svg>
                            {msg.act} — Done
                          </span>
                        </div>
                      ) : (
                        <button type="button" className="genie-action-btn" onClick={handleAction}>
                          {msg.act}
                        </button>
                      )}
                    </div>
                  ) : null}
                </div>
              </div>
            )
          })}

          {isTyping && (
            <div className="flex justify-start">
              <div className="genie-msg assistant">
                <div className="genie-typing">
                  <span />
                  <span />
                  <span />
                </div>
              </div>
            </div>
          )}
        </div>

        <div className="shrink-0 border-t border-border p-4 bg-background/95 backdrop-blur-sm">
          <div className="flex items-end gap-2">
            <textarea
              ref={inputRef}
              rows={1}
              readOnly
              value={input}
              placeholder={allDone ? "Done" : "Send"}
              className={`flex-1 min-w-0 rounded-xl border bg-card px-3 py-2.5 text-sm text-foreground outline-none transition-shadow resize-none min-h-[44px] max-h-[120px] leading-snug ${
                waiting ? "border-primary ring-2 ring-primary/20" : "border-border"
              }`}
              onClick={() => {
                if (!waiting && !isTyping && input === "") revealPrompt()
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault()
                  handleSend()
                }
              }}
              onInput={(e) => {
                const el = e.currentTarget
                el.style.height = "auto"
                el.style.height = `${Math.min(el.scrollHeight, 120)}px`
              }}
            />
            <button
              type="button"
              onClick={handleSend}
              disabled={!waiting}
              className={`h-11 w-11 shrink-0 rounded-xl flex items-center justify-center transition-all ${
                waiting
                  ? "bg-primary text-primary-foreground shadow-sm scale-100"
                  : "bg-muted text-muted-foreground scale-95 opacity-50"
              }`}
              aria-label="Send"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M6 12L3.269 3.126A59.768 59.768 0 0121.485 12 59.77 59.77 0 013.27 20.876L5.999 12zm0 0h7.5"
                />
              </svg>
            </button>
          </div>
        </div>
      </aside>
    </>
  )
}
