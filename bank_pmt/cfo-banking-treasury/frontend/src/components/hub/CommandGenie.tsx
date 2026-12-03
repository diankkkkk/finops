import { useState, useRef, useEffect } from "react"
import { Sparkles, ArrowUp, Network, ExternalLink } from "lucide-react"
import { askGenie } from "../../lib/api"
import { cn } from "../../lib/utils"

interface OntologyEntity {
  table: string; fqn: string; url: string; label: string; layer: string
  grain: string; description: string; measures: string[]; dimensions?: string[]
  lineage?: { table: string; label: string; layer: string; url: string }[]
  lineage_source?: string
}

const LAYER_CHIP: Record<string, string> = {
  gold: "bg-amber-500/15 text-amber-700",
  silver: "bg-cyan-500/15 text-cyan-700",
  bronze: "bg-slate-500/15 text-slate-600",
}
interface Msg {
  role: "user" | "assistant"
  text: string
  sql?: string
  columns?: string[]
  rows?: Record<string, unknown>[]
  ontology?: OntologyEntity[]
  error?: boolean
}

const DEFAULT_SUGGESTIONS = [
  "Who are our top-20 depositors?",
  "Which of our top-20 depositors are overpriced relative to market?",
  "When did uninsured deposits cross the 40% ceiling?",
  "What actions have we taken on the uninsured breach?",
  "What is our current LCR, NSFR and CET1 ratio?",
  "Which ALCO limits are near or breaching their threshold?",
]

/** The embedded Genie One chat. Reused on every tab with tab-specific suggestions. */
export function CommandGenie({
  title = "Ask the Command Center — Genie One",
  suggestions = DEFAULT_SUGGESTIONS,
}: {
  title?: string
  suggestions?: string[]
}) {
  const [messages, setMessages] = useState<Msg[]>([])
  const [input, setInput] = useState("")
  const [loading, setLoading] = useState(false)
  const [convId, setConvId] = useState<string | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight
  }, [messages, loading])

  async function send(q: string) {
    const question = q.trim()
    if (!question || loading) return
    setMessages((m) => [...m, { role: "user", text: question }])
    setInput("")
    setLoading(true)
    try {
      const r = await askGenie(question, convId)
      if (r.conversation_id) setConvId(r.conversation_id)
      setMessages((m) => [...m, {
        role: "assistant",
        text: r.reply_text || r.error || "No response.",
        sql: r.sql, columns: r.columns, rows: r.rows, ontology: r.ontology,
        error: !r.reply_text && !!r.error,
      }])
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", text: `Sorry — ${(e as Error).message}`, error: true }])
    } finally {
      setLoading(false)
      setTimeout(() => inputRef.current?.focus(), 50)
    }
  }

  const empty = messages.length === 0

  return (
    <div className="bg-card rounded-lg border border-border overflow-hidden">
      {/* header */}
      <div className="flex items-center gap-3 px-5 py-3.5 border-b border-border"
        style={{ background: "linear-gradient(135deg, hsl(152 55% 41% / 0.10), hsl(215 28% 28% / 0.06))" }}>
        <div className="w-9 h-9 rounded-xl bg-primary/15 text-primary flex items-center justify-center shrink-0">
          <Sparkles className="w-5 h-5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="text-sm font-semibold text-foreground flex items-center gap-2">
            {title}
          </div>
          <div className="text-[11px] text-muted-foreground">Natural language over the live governed Gold tables — ask about any tab, no analyst, no batch.</div>
        </div>
        <span className="hidden sm:inline-flex items-center gap-1.5 text-[10px] font-semibold text-status-green shrink-0">
          <span className="w-1.5 h-1.5 rounded-full bg-status-green" /> LIVE
        </span>
      </div>

      {/* transcript */}
      <div ref={scrollRef} className="px-5 py-4 max-h-[420px] overflow-y-auto flex flex-col gap-3">
        {empty && (
          <div className="py-4">
            <p className="text-xs text-muted-foreground mb-3">Try one of these, or ask your own:</p>
            <div className="flex flex-col gap-2">
              {suggestions.map((s) => (
                <button key={s} type="button" onClick={() => send(s)}
                  className="text-left text-[13px] rounded-lg border border-border bg-muted/40 hover:bg-primary/5 hover:border-primary/40 transition-colors px-3.5 py-2.5 text-foreground flex items-center gap-2.5">
                  <span className="text-primary shrink-0">✦</span>
                  <span className="italic">"{s}"</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => (
          <div key={i} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
            <div className={cn("genie-msg", m.role, m.error && "!bg-status-red/10 !border-status-red/30")}>
              <div className="whitespace-pre-wrap text-sm leading-relaxed">{m.text.replace(/\*\*/g, "")}</div>
              {m.rows && m.rows.length > 0 && (
                <div className="overflow-x-auto">
                  <table className="genie-table">
                    <thead>
                      <tr>{(m.columns ?? Object.keys(m.rows[0])).map((c) => <th key={c}>{c}</th>)}</tr>
                    </thead>
                    <tbody>
                      {m.rows.slice(0, 8).map((row, ri) => (
                        <tr key={ri}>
                          {(m.columns ?? Object.keys(row)).map((c) => <td key={c}>{String(row[c] ?? "")}</td>)}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {m.ontology && m.ontology.length > 0 && (
                <div className="mt-2.5 rounded-md border border-primary/20 bg-primary/[0.03] p-2.5">
                  <div className="flex items-center gap-1.5 mb-2">
                    <Network className="h-3 w-3 text-primary" />
                    <span className="text-[10px] font-bold uppercase tracking-[0.12em] text-primary">Ontology · grounded in</span>
                  </div>
                  <div className="space-y-2">
                    {m.ontology.map((e) => (
                      <div key={e.table} className="rounded border border-border bg-card px-2.5 py-2">
                        <div className="flex items-center gap-2 flex-wrap">
                          <a href={e.url} target="_blank" rel="noopener noreferrer"
                            className="text-[11.5px] font-semibold text-foreground hover:text-primary inline-flex items-center gap-1">
                            {e.label}<ExternalLink className="h-2.5 w-2.5 opacity-60" />
                          </a>
                          <span className={cn("text-[8.5px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded", LAYER_CHIP[e.layer] ?? LAYER_CHIP.gold)}>{e.layer}</span>
                          <span className="text-[9.5px] text-muted-foreground">· {e.grain}</span>
                        </div>
                        <div className="text-[10.5px] text-muted-foreground leading-snug mt-0.5">{e.description}</div>
                        <div className="mt-1 font-mono text-[9px] text-muted-foreground/80">{e.fqn}</div>
                        {(e.dimensions?.length || e.measures.length) > 0 && (
                          <div className="flex flex-wrap gap-1 mt-1.5">
                            {(e.dimensions ?? []).map((d) => (
                              <a key={d} href={e.url} target="_blank" rel="noopener noreferrer" title={`Open ${d} lineage`}
                                className="font-mono text-[9px] px-1.5 py-0.5 rounded border border-cyan-500/30 bg-cyan-500/[0.06] text-cyan-700 hover:bg-cyan-500/[0.16]">{d}</a>
                            ))}
                            {e.measures.map((mn) => (
                              <a key={mn} href={e.url} target="_blank" rel="noopener noreferrer" title={`Open ${mn} column lineage`}
                                className={cn("font-mono text-[9px] px-1.5 py-0.5 rounded border hover:opacity-80 transition-opacity",
                                (m.columns ?? []).includes(mn)
                                  ? "border-primary/50 bg-primary/10 text-primary font-semibold"
                                  : "border-border bg-muted text-muted-foreground")}>{mn}</a>
                            ))}
                          </div>
                        )}
                        {e.lineage && e.lineage.length > 0 && (
                          <div className="flex items-center gap-1.5 flex-wrap mt-2 pt-2 border-t border-border/60">
                            <span className="text-[9px] font-semibold uppercase tracking-wide text-muted-foreground">← derived from</span>
                            {e.lineage_source === "unity_catalog" && (
                              <span className="text-[8px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded bg-primary/10 text-primary">UC lineage</span>
                            )}
                            {e.lineage.map((u) => (
                              <a key={u.table} href={u.url} target="_blank" rel="noopener noreferrer"
                                className="inline-flex items-center gap-1 font-mono text-[9px] px-1.5 py-0.5 rounded border border-border bg-muted/60 text-muted-foreground hover:text-primary hover:border-primary/40">
                                <span className={cn("w-1.5 h-1.5 rounded-full", u.layer === "silver" ? "bg-cyan-500" : "bg-slate-400")} />
                                {u.table}
                              </a>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {m.sql && (
                <details className="mt-2 group">
                  <summary className="text-[10.5px] uppercase tracking-wide text-muted-foreground cursor-pointer hover:text-primary select-none">
                    View generated SQL
                  </summary>
                  <pre className="mt-1.5 text-[10.5px] leading-snug bg-muted/60 border border-border rounded-md p-2.5 overflow-x-auto font-mono text-foreground/80 whitespace-pre-wrap">{m.sql}</pre>
                </details>
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div className="flex justify-start">
            <div className="genie-msg assistant">
              <div className="genie-typing"><span /><span /><span /></div>
            </div>
          </div>
        )}
      </div>

      {/* input */}
      <div className="border-t border-border p-3">
        <div className="flex items-end gap-2 rounded-xl border border-border bg-background focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/20 transition-shadow px-3 py-1.5">
          <textarea
            ref={inputRef}
            rows={1}
            value={input}
            placeholder="Ask about liquidity, ALM, capital, CCAR, ALCO…"
            className="flex-1 min-w-0 bg-transparent py-1.5 text-sm text-foreground outline-none resize-none max-h-[120px] leading-snug placeholder:text-muted-foreground"
            onChange={(e) => {
              setInput(e.target.value)
              e.target.style.height = "auto"
              e.target.style.height = `${Math.min(e.target.scrollHeight, 120)}px`
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input) }
            }}
          />
          <button type="button" onClick={() => send(input)} disabled={!input.trim() || loading}
            className={cn("h-8 w-8 shrink-0 rounded-lg flex items-center justify-center transition-all mb-0.5",
              input.trim() && !loading ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground opacity-50")}
            aria-label="Send">
            <ArrowUp className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  )
}
