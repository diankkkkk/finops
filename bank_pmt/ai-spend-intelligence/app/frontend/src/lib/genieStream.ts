// SSE consumer for /api/genie/stream — status/tool_start/sql/tool_result/token/
// suggested_questions/done/error. Stale-guard via monotonic id + AbortController.

export interface GenieEvent {
  type: "status" | "tool_start" | "sql" | "tool_result" | "token" | "suggested_questions" | "done" | "error"
  message?: string
  tool?: string
  sql?: string
  columns?: string[] | null
  rows?: Record<string, unknown>[]
  row_count?: number | null
  elapsed_ms?: number
  text?: string
  questions?: string[]
  conversation_id?: string
}

export async function streamGenie(
  question: string,
  conversationId: string | null,
  onEvent: (e: GenieEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const res = await fetch("/api/genie/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, conversation_id: conversationId || undefined }),
    signal,
  })
  if (!res.ok || !res.body) throw new Error(`stream failed: ${res.status}`)
  const reader = res.body.getReader()
  const dec = new TextDecoder()
  let buf = ""
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true })
    const parts = buf.split("\n\n")
    buf = parts.pop() ?? ""
    for (const part of parts) {
      const line = part.trim()
      if (!line.startsWith("data:")) continue
      const json = line.slice(5).trim()
      if (!json) continue
      try {
        onEvent(JSON.parse(json) as GenieEvent)
      } catch {
        /* ignore malformed frame */
      }
    }
  }
}
