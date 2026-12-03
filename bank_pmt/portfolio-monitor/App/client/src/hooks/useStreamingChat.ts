import { useState, useRef, useCallback } from 'react'
import type { ChatMessage, ToolEvent } from '@/types'

interface UseStreamingChatOptions {
  storageKey?: string
  /** System context injected as the first user message preamble */
  pageContext?: string
}

export function useStreamingChat({ storageKey, pageContext }: UseStreamingChatOptions = {}) {
  const [messages, setMessages] = useState<ChatMessage[]>(() => {
    if (!storageKey) return []
    try {
      const saved = localStorage.getItem(storageKey)
      return saved ? JSON.parse(saved) : []
    } catch {
      return []
    }
  })
  const [isLoading, setIsLoading] = useState(false)
  const [liveToolEvents, setLiveToolEvents] = useState<ToolEvent[]>([])
  const [streamingContent, setStreamingContent] = useState('')
  const abortRef = useRef<AbortController | null>(null)

  const persist = useCallback(
    (msgs: ChatMessage[]) => {
      if (storageKey) localStorage.setItem(storageKey, JSON.stringify(msgs))
    },
    [storageKey],
  )

  const sendMessage = useCallback(
    async (text: string) => {
      if (!text.trim() || isLoading) return

      const userMsg: ChatMessage = { role: 'user', content: text.trim() }
      const allMessages = [...messages, userMsg]
      const apiMessages = allMessages.filter(
        (message) => message.role === 'user' || (message.role === 'assistant' && !message.toolEvents?.length),
      )
      setMessages(allMessages)
      persist(allMessages)
      setIsLoading(true)
      setLiveToolEvents([])
      setStreamingContent('')

      const toolEvents: ToolEvent[] = []
      let fullContent = ''

      // Build the payload — inject page context as a system preamble in the first user message
      const payload = apiMessages.map((m, i) => {
        if (i === apiMessages.length - 1 && pageContext) {
          return {
            role: m.role,
            content: `[Context: The user is currently viewing the "${pageContext}" page in the Ironshore Portfolio Monitor application.]\n\n${m.content}`,
          }
        }
        return { role: m.role, content: m.content }
      })

      try {
        abortRef.current = new AbortController()
        const resp = await fetch('/api/agent/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ messages: payload }),
          signal: abortRef.current.signal,
        })

        if (!resp.ok) {
          const errText = await resp.text()
          const errMsg: ChatMessage = { role: 'assistant', content: `**Error:** ${errText}` }
          const updated = [...allMessages, errMsg]
          setMessages(updated)
          persist(updated)
          return
        }

        const reader = resp.body?.getReader()
        if (!reader) {
          const errMsg: ChatMessage = { role: 'assistant', content: '**Error:** No stream available.' }
          const updated = [...allMessages, errMsg]
          setMessages(updated)
          persist(updated)
          return
        }

        const decoder = new TextDecoder()
        let buffer = ''

        while (true) {
          const { done, value } = await reader.read()
          if (done) break

          buffer += decoder.decode(value, { stream: true })

          while (buffer.includes('\n\n')) {
            const idx = buffer.indexOf('\n\n')
            const block = buffer.slice(0, idx)
            buffer = buffer.slice(idx + 2)

            for (const line of block.split('\n')) {
              if (!line.startsWith('data: ')) continue
              const data = line.slice(6)
              if (data.trim() === '[DONE]') continue

              try {
                const event = JSON.parse(data)
                if (event.__event__ === 'tool_call') {
                  toolEvents.push({ tool: event.tool, status: 'calling', args: event.args })
                  setLiveToolEvents([...toolEvents])
                } else if (event.__event__ === 'tool_result') {
                  for (let i = toolEvents.length - 1; i >= 0; i--) {
                    if (toolEvents[i].tool === event.tool && toolEvents[i].status === 'calling') {
                      toolEvents[i] = { ...toolEvents[i], status: 'done', result_preview: event.result_preview }
                      break
                    }
                  }
                  setLiveToolEvents([...toolEvents])
                } else if (event.__event__ === 'text') {
                  fullContent += event.content
                  setStreamingContent(fullContent)
                } else if (event.__event__ === 'error') {
                  fullContent += `\n\n**Error:** ${event.message}`
                  setStreamingContent(fullContent)
                }
              } catch {
                // ignore non-JSON
              }
            }
          }
        }

        const assistantMsg: ChatMessage = {
          role: 'assistant',
          content: fullContent || 'I was unable to generate a response.',
          toolEvents: toolEvents.length > 0 ? toolEvents : undefined,
        }
        const updated = [...allMessages, assistantMsg]
        setMessages(updated)
        persist(updated)
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === 'AbortError') return
        const message = err instanceof Error ? err.message : String(err)
        const errMsg: ChatMessage = { role: 'assistant', content: `**Network error:** ${message}` }
        const updated = [...allMessages, errMsg]
        setMessages(updated)
        persist(updated)
      } finally {
        setIsLoading(false)
        setLiveToolEvents([])
        setStreamingContent('')
        abortRef.current = null
      }
    },
    [messages, isLoading, pageContext, persist],
  )

  const reset = useCallback(() => {
    abortRef.current?.abort()
    setMessages([])
    setIsLoading(false)
    setLiveToolEvents([])
    setStreamingContent('')
    if (storageKey) localStorage.removeItem(storageKey)
  }, [storageKey])

  return { messages, isLoading, liveToolEvents, streamingContent, sendMessage, reset }
}
