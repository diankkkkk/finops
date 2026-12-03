import { useState, useRef, useEffect } from 'react'
import { useFund } from '@/context/FundContext'
import { postApi } from '@/lib/api'
import { Bot, User, SendHorizonal, Sparkles, AlertCircle } from 'lucide-react'

interface Message {
  role: 'user' | 'assistant'
  content: string
  error?: boolean
}

const SUGGESTED = [
  'What is the current VaR for this fund?',
  'Which positions have the highest risk concentration?',
  'Are there any active risk limit breaches?',
  'How is the portfolio positioned relative to market sentiment?',
  'What is the worst performing asset class today?',
  'Summarise the top 5 positions and their P&L.',
]

export default function Chat() {
  const { selectedFund } = useFund()
  const [messages, setMessages] = useState<Message[]>([
    {
      role: 'assistant',
      content: `Hello! I'm your AI risk analyst for **${selectedFund}**. I have live access to the fund's positions, VaR, alerts, risk limits, and market news.\n\nAsk me anything about the portfolio.`,
    },
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const bottomRef = useRef<HTMLDivElement>(null)

  // Reset conversation when fund changes
  useEffect(() => {
    setMessages([
      {
        role: 'assistant',
        content: `Hello! I'm your AI risk analyst for **${selectedFund}**. I have live access to the fund's positions, VaR, alerts, risk limits, and market news.\n\nAsk me anything about the portfolio.`,
      },
    ])
  }, [selectedFund])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  const send = async (text?: string) => {
    const msg = (text ?? input).trim()
    if (!msg || loading) return
    setInput('')

    const userMsg: Message = { role: 'user', content: msg }
    setMessages((prev) => [...prev, userMsg])
    setLoading(true)

    try {
      const history = messages.map((m) => ({ role: m.role, content: m.content }))
      const res = await postApi<{ reply: string; error: boolean }>('/api/chat', {
        message: msg,
        fund_id: selectedFund,
        history,
      })
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: res.reply, error: res.error },
      ])
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: 'Sorry, the chat service is unavailable.', error: true },
      ])
    }
    setLoading(false)
  }

  const handleKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send()
    }
  }

  return (
    <div className="flex flex-col h-[calc(100vh-120px)]">
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div>
          <h2 className="text-lg font-semibold text-white flex items-center gap-2">
            <Bot className="w-5 h-5 text-databricks-red" />
            Portfolio AI Assistant
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Powered by Databricks Genie · Fund: {selectedFund}
          </p>
        </div>
        <div className="flex items-center gap-1.5 text-xs text-databricks-red bg-blue-500/10 px-3 py-1.5 rounded-full">
          <Sparkles className="w-3.5 h-3.5" />
          Live portfolio context
        </div>
      </div>

      {/* Chat window */}
      <div className="flex-1 overflow-y-auto bg-[#0B1220] rounded-xl border border-[#1E3A5F]  p-4 space-y-4">
        {messages.map((m, i) => (
          <div key={i} className={`flex gap-3 ${m.role === 'user' ? 'flex-row-reverse' : 'flex-row'}`}>
            {/* Avatar */}
            <div
              className={`flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center ${
                m.role === 'user' ? 'bg-brand-primary' : 'bg-[#143460]'
              }`}
            >
              {m.role === 'user' ? (
                <User className="w-4 h-4 text-white" />
              ) : (
                <Bot className="w-4 h-4 text-slate-300" />
              )}
            </div>
            {/* Bubble */}
            <div
              className={`max-w-[75%] px-4 py-3 rounded-2xl text-sm leading-relaxed whitespace-pre-wrap ${
                m.role === 'user'
                  ? 'bg-brand-primary text-white rounded-tr-sm'
                  : m.error
                  ? 'bg-red-500/10 text-red-300 border border-red-500/30 rounded-tl-sm'
                  : 'bg-white/[0.03] text-white rounded-tl-sm'
              }`}
            >
              {m.error && (
                <div className="flex items-center gap-1 mb-1 font-medium text-xs text-red-600">
                  <AlertCircle className="w-3 h-3" /> Service notice
                </div>
              )}
              {formatMarkdown(m.content)}
            </div>
          </div>
        ))}

        {loading && (
          <div className="flex gap-3">
            <div className="flex-shrink-0 w-8 h-8 rounded-full bg-[#143460] flex items-center justify-center">
              <Bot className="w-4 h-4 text-slate-300" />
            </div>
            <div className="bg-white/[0.03] px-4 py-3 rounded-2xl rounded-tl-sm flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 bg-gray-400 rounded-full animate-bounce [animation-delay:-0.3s]" />
              <span className="w-1.5 h-1.5 bg-gray-400 rounded-full animate-bounce [animation-delay:-0.15s]" />
              <span className="w-1.5 h-1.5 bg-gray-400 rounded-full animate-bounce" />
            </div>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Suggested prompts — show only when conversation is fresh */}
      {messages.length <= 1 && (
        <div className="flex flex-wrap gap-2 mt-3">
          {SUGGESTED.map((s) => (
            <button
              key={s}
              onClick={() => send(s)}
              className="text-xs px-3 py-1.5 bg-[#0B1220] border border-[#1E3A5F] rounded-full text-slate-300 hover:border-brand-primary hover:text-databricks-red transition-colors "
            >
              {s}
            </button>
          ))}
        </div>
      )}

      {/* Input bar */}
      <div className="mt-3 flex gap-2">
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKey}
          placeholder="Ask about positions, VaR, alerts, stress test results…"
          rows={1}
          className="flex-1 resize-none px-4 py-3 text-sm bg-[#0B1220] border border-[#1E3A5F] rounded-xl focus:outline-none focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary placeholder:text-slate-500"
          style={{ minHeight: '48px', maxHeight: '120px' }}
          onInput={(e) => {
            const t = e.currentTarget
            t.style.height = 'auto'
            t.style.height = Math.min(t.scrollHeight, 120) + 'px'
          }}
        />
        <button
          onClick={() => send()}
          disabled={!input.trim() || loading}
          className="flex-shrink-0 w-12 h-12 rounded-xl bg-brand-primary text-white flex items-center justify-center disabled:opacity-40 hover:bg-brand-primary/90 transition-colors"
        >
          <SendHorizonal className="w-5 h-5" />
        </button>
      </div>
    </div>
  )
}

/** Minimal markdown renderer — bold, inline code */
function formatMarkdown(text: string) {
  const parts: React.ReactNode[] = []
  const regex = /\*\*(.+?)\*\*|`(.+?)`/g
  let last = 0
  let match: RegExpExecArray | null
  let key = 0
  while ((match = regex.exec(text)) !== null) {
    if (match.index > last) parts.push(text.slice(last, match.index))
    if (match[1]) parts.push(<strong key={key++}>{match[1]}</strong>)
    if (match[2]) parts.push(<code key={key++} className="px-1 py-0.5 bg-[#143460] rounded text-xs font-mono">{match[2]}</code>)
    last = regex.lastIndex
  }
  if (last < text.length) parts.push(text.slice(last))
  return <>{parts}</>
}
