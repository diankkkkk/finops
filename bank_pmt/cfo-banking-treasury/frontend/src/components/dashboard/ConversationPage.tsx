import { useState, useRef, useEffect } from "react"
import { Send, Bot, User, Sparkles, Loader2, Table2, Code2 } from "lucide-react"
import { askGenie } from "../../lib/api"

interface Message {
  id: number
  role: "user" | "assistant"
  content: string
  timestamp: string
  sql?: string
  columns?: string[]
  rows?: Record<string, unknown>[]
  suggestedQuestions?: string[]
}

const suggestedPrompts = [
  "What is the distribution of alert severities in mv_fibo_alerts?",
  "Show comfort_zone_high by as_of_date",
  "What is the distribution of Fed Balance (EOD) including min, max, average, and median?",
  "What tables are there and how are they connected? Give me a short summary.",
  "What is the monthly trend of total cash (USD) in mv_fibo_cash_position?",
]

function formatNow(): string {
  return new Date().toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit", hour12: false })
}

function ResultTable({ columns, rows }: { columns: string[]; rows: Record<string, unknown>[] }) {
  if (!columns.length || !rows.length) return null
  const displayRows = rows.slice(0, 50)
  return (
    <div className="mt-3 overflow-x-auto rounded-lg border border-border">
      <table className="w-full text-xs">
        <thead>
          <tr className="bg-muted/60">
            {columns.map((col) => (
              <th key={col} className="text-left px-3 py-2 font-semibold text-muted-foreground whitespace-nowrap">{col}</th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {displayRows.map((row, i) => (
            <tr key={i} className="hover:bg-muted/30">
              {columns.map((col) => (
                <td key={col} className="px-3 py-1.5 text-foreground whitespace-nowrap">{String(row[col] ?? "")}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > 50 && (
        <div className="px-3 py-2 text-xs text-muted-foreground bg-muted/30 border-t border-border">
          Showing 50 of {rows.length} rows
        </div>
      )}
    </div>
  )
}

function SqlBlock({ sql }: { sql: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="mt-2">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1.5 text-xs text-primary font-medium hover:underline"
      >
        <Code2 className="w-3 h-3" />
        {open ? "Hide SQL" : "Show SQL"}
      </button>
      {open && (
        <pre className="mt-1.5 bg-foreground/5 text-xs text-foreground rounded-md px-3 py-2 overflow-x-auto whitespace-pre-wrap font-mono border border-border">
          {sql}
        </pre>
      )}
    </div>
  )
}

export function ConversationPage() {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 1,
      role: "assistant",
      content: "Welcome to Treasury Smart Assist. I'm connected to your Genie space and can query your treasury data — deposits, liquidity, regulatory metrics, and more. What would you like to explore?",
      timestamp: formatNow(),
    },
  ])
  const [input, setInput] = useState("")
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const [dynamicSuggestions, setDynamicSuggestions] = useState<string[]>([])
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages])

  const handleSend = async (text?: string) => {
    const question = (text ?? input).trim()
    if (!question || sending) return

    const userMsg: Message = { id: Date.now(), role: "user", content: question, timestamp: formatNow() }
    setMessages((prev) => [...prev, userMsg])
    setInput("")
    setSending(true)
    setDynamicSuggestions([])

    try {
      const result = await askGenie(question, conversationId)
      if (result.conversation_id) setConversationId(result.conversation_id)

      let reply = result.reply_text ?? ""
      if (result.error && !reply) reply = `Error: ${result.error}`
      if (!reply && !result.sql && !result.rows?.length) reply = "I couldn't generate a response. Please try rephrasing your question."

      const assistantMsg: Message = {
        id: Date.now() + 1,
        role: "assistant",
        content: reply,
        timestamp: formatNow(),
        sql: result.sql ?? undefined,
        columns: result.columns ?? undefined,
        rows: result.rows ?? undefined,
        suggestedQuestions: result.suggested_questions,
      }
      setMessages((prev) => [...prev, assistantMsg])

      if (result.suggested_questions?.length) {
        setDynamicSuggestions(result.suggested_questions)
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now() + 1,
          role: "assistant",
          content: `Request failed: ${err instanceof Error ? err.message : String(err)}`,
          timestamp: formatNow(),
        },
      ])
    } finally {
      setSending(false)
    }
  }

  const handlePromptClick = (prompt: string) => {
    handleSend(prompt)
  }

  const showInitialPrompts = messages.length <= 1 && !sending

  return (
    <div className="flex flex-col h-[calc(100vh-120px)]">
      {/* Messages */}
      <div className="flex-1 overflow-y-auto space-y-4 pb-4">
        {messages.map((msg) => (
          <div key={msg.id} className={`flex gap-3 ${msg.role === "user" ? "justify-end" : ""}`}>
            {msg.role === "assistant" && (
              <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center shrink-0 mt-0.5">
                <Bot className="w-4 h-4 text-primary" />
              </div>
            )}
            <div
              className={`rounded-lg px-4 py-3 ${
                msg.role === "user"
                  ? "max-w-[600px] bg-primary text-primary-foreground"
                  : "max-w-[800px] bg-card border border-border text-foreground"
              }`}
            >
              <p className="text-sm leading-relaxed whitespace-pre-wrap">{msg.content}</p>
              {msg.sql && <SqlBlock sql={msg.sql} />}
              {msg.columns && msg.rows && msg.rows.length > 0 && (
                <div className="mt-2">
                  <div className="flex items-center gap-1.5 text-xs text-muted-foreground mb-1">
                    <Table2 className="w-3 h-3" />
                    {msg.rows.length} row{msg.rows.length !== 1 ? "s" : ""}
                  </div>
                  <ResultTable columns={msg.columns} rows={msg.rows} />
                </div>
              )}
              <span
                className={`text-[11px] mt-1.5 block ${
                  msg.role === "user" ? "text-primary-foreground/60" : "text-muted-foreground"
                }`}
              >
                {msg.timestamp}
              </span>
            </div>
            {msg.role === "user" && (
              <div className="w-8 h-8 rounded-full bg-muted flex items-center justify-center shrink-0 mt-0.5">
                <User className="w-4 h-4 text-muted-foreground" />
              </div>
            )}
          </div>
        ))}

        {/* Typing indicator */}
        {sending && (
          <div className="flex gap-3">
            <div className="w-8 h-8 rounded-full bg-primary/10 flex items-center justify-center shrink-0">
              <Bot className="w-4 h-4 text-primary" />
            </div>
            <div className="bg-card border border-border rounded-lg px-4 py-3 flex items-center gap-2">
              <Loader2 className="w-4 h-4 text-primary animate-spin" />
              <span className="text-sm text-muted-foreground">Querying treasury data...</span>
            </div>
          </div>
        )}

        {/* Suggested prompts — initial */}
        {showInitialPrompts && (
          <div className="pt-4">
            <div className="flex items-center gap-2 mb-3">
              <Sparkles className="w-4 h-4 text-primary" />
              <span className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
                Suggested Questions
              </span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {suggestedPrompts.map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => handlePromptClick(prompt)}
                  className="text-left bg-card border border-border rounded-lg px-4 py-3 text-sm text-foreground hover:border-primary/30 hover:bg-primary/5 transition-colors"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Dynamic follow-up suggestions from Genie */}
        {!sending && dynamicSuggestions.length > 0 && (
          <div className="pt-2">
            <div className="flex items-center gap-2 mb-2">
              <Sparkles className="w-3.5 h-3.5 text-primary" />
              <span className="text-xs font-medium text-muted-foreground">Follow-up questions</span>
            </div>
            <div className="flex flex-wrap gap-2">
              {dynamicSuggestions.map((q) => (
                <button
                  key={q}
                  onClick={() => handlePromptClick(q)}
                  className="text-left bg-card border border-border rounded-full px-3.5 py-1.5 text-xs text-foreground hover:border-primary/30 hover:bg-primary/5 transition-colors"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="border-t border-border pt-4">
        <div className="flex items-center gap-3">
          <div className="flex-1">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && handleSend()}
              placeholder="Ask about deposits, liquidity, regulatory metrics, alerts..."
              className="w-full bg-card border border-border rounded-lg px-4 py-3 text-sm text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary/40 transition-colors"
              disabled={sending}
            />
          </div>
          <button
            onClick={() => handleSend()}
            disabled={!input.trim() || sending}
            className="bg-primary text-primary-foreground px-4 py-3 rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
          >
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            Send
          </button>
        </div>
        <p className="text-[11px] text-muted-foreground mt-2 text-center">
          Powered by Databricks Genie (space 01f107a...1504). Results may be approximate — verify with source data.
        </p>
      </div>
    </div>
  )
}
