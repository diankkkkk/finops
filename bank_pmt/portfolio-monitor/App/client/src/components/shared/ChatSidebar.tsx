import { useState, useRef, useEffect } from 'react'
import {
  MessageSquare,
  X,
  Send,
  Loader2,
  Bot,
  User,
  RotateCcw,
  Search,
  Database,
  CheckCircle2,
  Code2,
  ChevronDown,
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { useStreamingChat } from '@/hooks/useStreamingChat'
import type { ToolEvent } from '@/types'

const TOOL_META: Record<string, { label: string; icon: typeof Search; color: string }> = {
  search_documents: { label: 'Knowledge Assistant', icon: Search, color: 'text-purple-400' },
  query_portfolio_data: { label: 'Genie SQL', icon: Database, color: 'text-cyan-400' },
}

function extractSQL(preview?: string): string | null {
  if (!preview) return null
  const match = preview.match(/SQL:\s*([\s\S]+?)(?:\n\n|$)/)
  return match ? match[1].trim() : null
}

function ToolCallCard({ event }: { event: ToolEvent }) {
  const [expanded, setExpanded] = useState(false)
  const meta = TOOL_META[event.tool] || { label: event.tool, icon: Search, color: 'text-slate-400' }
  const Icon = meta.icon
  const isDone = event.status === 'done'
  const sql = event.tool === 'query_portfolio_data' ? extractSQL(event.result_preview) : null

  return (
    <div
      className={`rounded-md border text-[11px] transition-colors duration-500 ${
        isDone
          ? 'border-white/5 bg-white/[0.02] text-slate-500'
          : 'border-white/10 bg-white/5 text-slate-300'
      }`}
    >
      <div
        className={`flex items-center gap-2 px-2 py-1.5 ${sql && isDone ? 'cursor-pointer hover:bg-white/[0.03] rounded-md' : ''}`}
        onClick={() => sql && isDone && setExpanded(!expanded)}
      >
        {isDone ? (
          <CheckCircle2 className="h-3 w-3 flex-shrink-0 text-green-400" />
        ) : (
          <Loader2 className="h-3 w-3 flex-shrink-0 animate-spin text-accent-400" />
        )}
        <Icon className={`h-3 w-3 flex-shrink-0 ${meta.color}`} />
        <span className="font-medium">{meta.label}</span>
        {sql && isDone && (
          <div className="ml-auto flex items-center gap-1 text-slate-500">
            <Code2 className="h-2.5 w-2.5" />
            <ChevronDown className={`h-2.5 w-2.5 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`} />
          </div>
        )}
      </div>
      {expanded && sql && (
        <div className="border-t border-white/5 px-2 py-1.5">
          <pre className="whitespace-pre-wrap text-[10px] leading-relaxed text-cyan-300/80 font-mono">{sql}</pre>
        </div>
      )}
    </div>
  )
}

interface ChatSidebarProps {
  isOpen: boolean
  onClose: () => void
  pageContext: string
}

const MIN_WIDTH = 320
const MAX_WIDTH = 720
const DEFAULT_WIDTH = 420

export default function ChatSidebar({ isOpen, onClose, pageContext }: ChatSidebarProps) {
  const [input, setInput] = useState('')
  const [width, setWidth] = useState(DEFAULT_WIDTH)
  const isResizing = useRef(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
      if (!isResizing.current) return
      const newWidth = window.innerWidth - e.clientX
      setWidth(Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, newWidth)))
    }
    const handleMouseUp = () => {
      if (isResizing.current) {
        isResizing.current = false
        document.body.style.cursor = ''
        document.body.style.userSelect = ''
      }
    }
    window.addEventListener('mousemove', handleMouseMove)
    window.addEventListener('mouseup', handleMouseUp)
    return () => {
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
    }
  }, [])

  const { messages, isLoading, liveToolEvents, streamingContent, sendMessage, reset } =
    useStreamingChat({
      storageKey: 'ironshore_sidebar_chat',
      pageContext,
    })

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, liveToolEvents, streamingContent])

  useEffect(() => {
    if (isOpen) inputRef.current?.focus()
  }, [isOpen])

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (!input.trim()) return
    sendMessage(input)
    setInput('')
  }

  return (
    <>
      {/* Backdrop */}
      {isOpen && (
        <div className="fixed inset-0 z-40 bg-black/10" onClick={onClose} />
      )}

      {/* Sidebar panel */}
      <div
        style={{ width: `${width}px` }}
        className={`fixed right-0 top-0 z-50 flex h-full flex-col border-l border-white/10 bg-surface-1 shadow-2xl transition-transform duration-300 ease-out ${
          isOpen ? 'translate-x-0' : 'translate-x-full'
        }`}
      >
        {/* Resize handle */}
        <div
          className="absolute left-0 top-0 h-full w-1.5 cursor-col-resize hover:bg-accent-400/30 active:bg-accent-400/50 transition-colors z-10"
          onMouseDown={(e) => {
            e.preventDefault()
            isResizing.current = true
            document.body.style.cursor = 'col-resize'
            document.body.style.userSelect = 'none'
          }}
        />
        {/* Header */}
        <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-accent-400/15">
              <MessageSquare className="h-3.5 w-3.5 text-accent-400" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-white">Ironshore Assistant</h3>
              <p className="text-[10px] text-slate-500 truncate max-w-[240px]">
                Viewing: {pageContext}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-1">
            {messages.length > 0 && (
              <button
                onClick={reset}
                className="rounded-md p-1.5 text-slate-400 hover:bg-white/5 hover:text-white transition-colors"
                title="New conversation"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            )}
            <button
              onClick={onClose}
              className="rounded-md p-1.5 text-slate-400 hover:bg-white/5 hover:text-white transition-colors"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto p-3 space-y-3">
          {messages.length === 0 && !isLoading && (
            <div className="flex flex-col items-center justify-center h-full space-y-4 px-4">
              <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-accent-400/10">
                <Bot className="h-6 w-6 text-accent-400" />
              </div>
              <div className="text-center">
                <p className="text-sm font-medium text-white">Ask about this page</p>
                <p className="mt-1 text-xs text-slate-400">
                  I can see you're on <span className="text-accent-400">{pageContext}</span>. Ask me
                  anything about the data, trends, or portfolio companies.
                </p>
              </div>
              <div className="flex flex-col gap-1.5 w-full">
                {[
                  'Summarize what I\'m looking at',
                  'Any red flags I should know about?',
                  'Compare this to last quarter',
                ].map((q, i) => (
                  <button
                    key={i}
                    onClick={() => {
                      sendMessage(q)
                    }}
                    className="rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-xs text-slate-300 hover:bg-white/10 hover:text-white transition-colors text-left"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, i) => (
            <div key={i} className={`flex gap-2 ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              {msg.role === 'assistant' && (
                <div className="flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-md bg-accent-400/10">
                  <Bot className="h-3 w-3 text-accent-400" />
                </div>
              )}
              <div
                className={`max-w-[85%] rounded-lg px-3 py-2 text-xs ${
                  msg.role === 'user' ? 'bg-accent-400/20 text-white' : 'bg-surface-2 text-slate-200'
                }`}
              >
                {msg.role === 'assistant' && msg.toolEvents && msg.toolEvents.length > 0 && (
                  <div className="mb-2 flex flex-col gap-1">
                    {msg.toolEvents.map((te, j) => (
                      <ToolCallCard key={j} event={te} />
                    ))}
                  </div>
                )}
                {msg.role === 'user' ? (
                  <p className="whitespace-pre-wrap">{msg.content}</p>
                ) : (
                  <div className="agent-prose max-w-none break-words text-xs text-slate-200">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                  </div>
                )}
              </div>
              {msg.role === 'user' && (
                <div className="flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-md bg-navy-600">
                  <User className="h-3 w-3 text-white" />
                </div>
              )}
            </div>
          ))}

          {/* Live streaming */}
          {isLoading && (
            <div className="flex gap-2 justify-start">
              <div className="flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-md bg-accent-400/10">
                <Bot className="h-3 w-3 text-accent-400" />
              </div>
              <div className="max-w-[85%] rounded-lg bg-surface-2 px-3 py-2 text-xs text-slate-200">
                {liveToolEvents.length > 0 && (
                  <div className="mb-2 flex flex-col gap-1">
                    {liveToolEvents.map((te, j) => (
                      <ToolCallCard key={j} event={te} />
                    ))}
                  </div>
                )}
                {streamingContent ? (
                  <div className="agent-prose max-w-none break-words text-xs text-slate-200">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{streamingContent}</ReactMarkdown>
                  </div>
                ) : (
                  <div className="flex items-center gap-1.5">
                    <Loader2 className="h-3 w-3 animate-spin text-accent-400" />
                    <span className="text-[11px] text-slate-400">
                      {liveToolEvents.some((e) => e.status === 'calling') ? 'Running tools...' : 'Thinking...'}
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input */}
        <form onSubmit={handleSubmit} className="border-t border-white/10 p-3">
          <div className="flex gap-2">
            <input
              ref={inputRef}
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about this page..."
              className="flex-1 rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-accent-400 focus:outline-none focus:ring-1 focus:ring-accent-400"
              disabled={isLoading}
            />
            <button
              type="submit"
              disabled={!input.trim() || isLoading}
              className="flex items-center justify-center rounded-lg bg-accent-400 px-3 text-white hover:bg-accent-500 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </div>
        </form>
      </div>
    </>
  )
}
