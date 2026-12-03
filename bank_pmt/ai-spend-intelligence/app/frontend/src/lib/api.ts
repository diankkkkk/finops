import type { Dashboard } from "./types"

export async function fetchDashboard(): Promise<Dashboard> {
  const res = await fetch("/api/dashboard")
  if (!res.ok) throw new Error("Failed to fetch dashboard")
  return res.json()
}

export interface GenieResult {
  reply_text?: string
  sql?: string
  columns?: string[]
  rows?: Record<string, unknown>[]
  conversation_id?: string
  suggested_questions?: string[]
  error?: string
}

export async function askGenie(question: string, conversationId: string | null): Promise<GenieResult> {
  const res = await fetch("/api/genie/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, conversation_id: conversationId || undefined }),
  })
  const json = await res.json()
  if (!res.ok) throw new Error(json.error || "Genie request failed")
  return json
}
