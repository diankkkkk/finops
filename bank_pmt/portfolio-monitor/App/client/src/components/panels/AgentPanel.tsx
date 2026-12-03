import { useState, useRef, useEffect } from 'react'
import { Send, Loader2, Bot, User, RotateCcw, Search, Database, CheckCircle2, ChevronDown, Code2, FileText } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ResourceRow } from '@/components/shared/ResourceBadge'
import { useStreamingChat } from '@/hooks/useStreamingChat'
import type { ToolEvent } from '@/types'

const SUGGESTED_PROMPTS = [
  'Prepare IC meeting brief - which companies need attention?',
  'Extract EBITDA add-back definitions from Trident Industrial\'s latest compliance cert and compare to Q1 Scorecard.',
  'What caused Titan Aerospace\'s interest coverage decline in Q1? Check management commentary.',
  'Summarize Solaris Energy Components performance and draft a monitoring memo.',
  'What are the key themes from Q1 2026 management commentary?',
]

const TOOL_META: Record<string, { label: string; icon: typeof Search; color: string }> = {
  search_documents: { label: 'Knowledge Assistant', icon: Search, color: 'text-purple-400' },
  query_portfolio_data: { label: 'Genie SQL', icon: Database, color: 'text-cyan-400' },
}

/** Extract SQL from a Genie tool result_preview string */
function extractSQL(preview?: string): string | null {
  if (!preview) return null
  const match = preview.match(/SQL:\s*([\s\S]+?)(?:\n\n|$)/)
  return match ? match[1].trim() : null
}

/** Extract document source names from a KA tool result_preview string */
function extractSources(preview?: string): string[] {
  if (!preview) return []
  const match = preview.match(/Sources:\s*(.+)/)
  if (!match) return []
  return match[1].split(',').map((s) => s.trim()).filter(Boolean)
}

function ToolCallCard({ event }: { event: ToolEvent }) {
  const [expanded, setExpanded] = useState(false)
  const meta = TOOL_META[event.tool] || { label: event.tool, icon: Search, color: 'text-slate-400' }
  const Icon = meta.icon
  const isDone = event.status === 'done'
  const sql = event.tool === 'query_portfolio_data' ? extractSQL(event.result_preview) : null
  const sources = event.tool === 'search_documents' ? extractSources(event.result_preview) : []
  const hasDetail = (sql || sources.length > 0) && isDone

  return (
    <div className={`rounded-lg border text-xs transition-colors duration-500 ${
      isDone
        ? 'border-white/5 bg-white/[0.02] text-slate-500'
        : 'border-white/10 bg-white/5 text-slate-300'
    }`}>
      <div
        className={`flex items-center gap-2.5 px-3 py-2 ${hasDetail ? 'cursor-pointer hover:bg-white/[0.03] rounded-lg' : ''}`}
        onClick={() => hasDetail && setExpanded(!expanded)}
      >
        {isDone ? (
          <CheckCircle2 className="h-3.5 w-3.5 flex-shrink-0 text-green-400" />
        ) : (
          <Loader2 className="h-3.5 w-3.5 flex-shrink-0 animate-spin text-accent-400" />
        )}
        <Icon className={`h-3.5 w-3.5 flex-shrink-0 ${meta.color}`} />
        <span className="font-medium">{meta.label}</span>
        {event.args && !isDone && (
          <span className="truncate max-w-[300px] text-slate-500">
            {Object.values(event.args).join(' ').slice(0, 80)}
          </span>
        )}
        {sql && isDone && (
          <div className="ml-auto flex items-center gap-1 text-slate-500">
            <Code2 className="h-3 w-3" />
            <span className="text-[10px]">SQL</span>
            <ChevronDown className={`h-3 w-3 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`} />
          </div>
        )}
        {sources.length > 0 && isDone && (
          <div className="ml-auto flex items-center gap-1 text-slate-500">
            <FileText className="h-3 w-3" />
            <span className="text-[10px]">{sources.length} doc{sources.length !== 1 ? 's' : ''}</span>
            <ChevronDown className={`h-3 w-3 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`} />
          </div>
        )}
      </div>
      {expanded && sql && (
        <div className="border-t border-white/5 px-3 py-2">
          <pre className="whitespace-pre-wrap text-[11px] leading-relaxed text-cyan-300/80 font-mono">{sql}</pre>
        </div>
      )}
      {expanded && sources.length > 0 && (
        <div className="border-t border-white/5 px-3 py-2 flex flex-col gap-1">
          {sources.map((src, i) => (
            <div key={i} className="flex items-center gap-1.5 text-[11px] text-purple-300/80">
              <FileText className="h-3 w-3 flex-shrink-0 text-purple-400/60" />
              <span>{src}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function AgentPanel() {
  const [input, setInput] = useState('')
  const messagesEndRef = useRef<HTMLDivElement>(null)

  const { messages, isLoading, liveToolEvents, streamingContent, sendMessage, reset } =
    useStreamingChat({
      storageKey: 'ironshore_agent_chat_history',
      pageContext: 'AI Agent Chat — direct conversation with the Ironshore Portfolio Supervisor agent',
    })

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, liveToolEvents, streamingContent])

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!input.trim()) return
    sendMessage(input)
    setInput('')
  }

  return (
    <div className="flex h-full flex-col space-y-4 animate-fade-in">
      <ResourceRow types={['supervisor', 'ka', 'genie']} />

      {/* Chat Area */}
      <div className="glass-card flex flex-1 flex-col overflow-hidden">
        {/* Chat Header */}
        {messages.length > 0 && (
          <div className="flex items-center justify-between border-b border-white/5 px-5 py-2.5">
            <span className="text-xs font-medium text-slate-400">
              {messages.filter((m) => m.role === 'user').length} messages
            </span>
            <button
              onClick={reset}
              className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs text-slate-400 hover:bg-white/5 hover:text-white transition-colors"
            >
              <RotateCcw className="h-3 w-3" />
              New Conversation
            </button>
          </div>
        )}

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {messages.length === 0 && !isLoading && (
            <div className="flex flex-col items-center justify-center h-full space-y-6">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-accent-400/10">
                <Bot className="h-8 w-8 text-accent-400" />
              </div>
              <div className="text-center">
                <h3 className="text-lg font-semibold text-white">Ironshore Portfolio Supervisor</h3>
                <p className="mt-1 text-sm text-slate-400">
                  Ask about portfolio companies, covenants, risk scores, or request an IC meeting brief.
                  <br />
                  Powered by Opus 4.6 with Knowledge Assistant + Genie tools.
                </p>
              </div>
              <div className="flex flex-wrap justify-center gap-2 max-w-2xl">
                {SUGGESTED_PROMPTS.map((prompt, i) => (
                  <button
                    key={i}
                    onClick={() => sendMessage(prompt)}
                    className="rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-xs text-slate-300 hover:bg-white/10 hover:text-white transition-colors text-left"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, i) => (
            <div key={i} className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              {msg.role === 'assistant' && (
                <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg bg-accent-400/10">
                  <Bot className="h-4 w-4 text-accent-400" />
                </div>
              )}
              <div
                className={`max-w-[75%] rounded-xl px-4 py-3 text-sm ${
                  msg.role === 'user'
                    ? 'bg-accent-400/20 text-white'
                    : 'bg-surface-2 text-slate-200'
                }`}
              >
                {msg.role === 'assistant' && msg.toolEvents && msg.toolEvents.length > 0 && (
                  <div className="mb-3 flex flex-col gap-1.5">
                    {msg.toolEvents.map((te, j) => (
                      <ToolCallCard key={j} event={te} />
                    ))}
                  </div>
                )}
                {msg.role === 'user' ? (
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                ) : (
                  <div className="agent-prose max-w-none break-words text-sm text-slate-200">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                  </div>
                )}
              </div>
              {msg.role === 'user' && (
                <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg bg-navy-600">
                  <User className="h-4 w-4 text-white" />
                </div>
              )}
            </div>
          ))}

          {/* Live streaming area */}
          {isLoading && (
            <div className="flex gap-3 justify-start">
              <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg bg-accent-400/10">
                <Bot className="h-4 w-4 text-accent-400" />
              </div>
              <div className="max-w-[75%] rounded-xl bg-surface-2 px-4 py-3 text-sm text-slate-200">
                {liveToolEvents.length > 0 && (
                  <div className="mb-3 flex flex-col gap-1.5">
                    {liveToolEvents.map((te, j) => (
                      <ToolCallCard key={j} event={te} />
                    ))}
                  </div>
                )}
                {streamingContent ? (
                  <div className="agent-prose max-w-none break-words text-sm text-slate-200">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{streamingContent}</ReactMarkdown>
                  </div>
                ) : (
                  <div className="flex items-center gap-2">
                    <Loader2 className="h-4 w-4 animate-spin text-accent-400" />
                    <span className="text-xs text-slate-400">
                      {liveToolEvents.length > 0 && liveToolEvents.some(e => e.status === 'calling')
                        ? 'Running tools...'
                        : 'Thinking...'}
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input */}
        <form onSubmit={handleSubmit} className="border-t border-white/5 p-4">
          <div className="flex gap-3">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about portfolio companies, covenants, risk..."
              className="flex-1 rounded-xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-white placeholder-slate-500 focus:border-accent-400 focus:outline-none focus:ring-1 focus:ring-accent-400"
              disabled={isLoading}
            />
            <button
              type="submit"
              disabled={!input.trim() || isLoading}
              className="flex items-center justify-center rounded-xl bg-accent-400 px-4 text-white hover:bg-accent-500 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              <Send className="h-4 w-4" />
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
