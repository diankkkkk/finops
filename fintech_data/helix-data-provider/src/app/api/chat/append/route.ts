/**
 * POST /api/chat/append
 *
 * Fire-and-forget endpoint the dock calls after each turn to persist the
 * conversation to Lakebase. The dock keeps localStorage as the fast UI
 * cache; this route makes the conversation durable + visible to the
 * governance dashboard.
 *
 * Body:
 *   {
 *     conversation_id: string,
 *     persona_id: string,
 *     user_email?: string,
 *     title?: string,
 *     messages: Array<{
 *       role: "user" | "assistant",
 *       content: string,
 *       pathname?: string,
 *       mas_route?: string,
 *       latency_ms?: number,
 *       error?: string | null
 *     }>
 *   }
 *
 * If Lakebase isn't configured (LAKEBASE_HOST not set), returns 204 silently
 * — the dock keeps working off localStorage.
 */

import { NextRequest, NextResponse } from "next/server";
import { getLakebasePool, isLakebaseConfigured } from "@/lib/lakebase";

export const dynamic = "force-dynamic";

type AppendBody = {
  conversation_id: string;
  persona_id: string;
  user_email?: string | null;
  title?: string | null;
  messages: Array<{
    role: "user" | "assistant";
    content: string;
    pathname?: string | null;
    mas_route?: string | null;
    latency_ms?: number | null;
    error?: string | null;
  }>;
};

export async function POST(req: NextRequest) {
  if (!isLakebaseConfigured()) {
    return new NextResponse(null, { status: 204 });
  }

  let body: AppendBody;
  try {
    body = (await req.json()) as AppendBody;
  } catch {
    return NextResponse.json({ error: "invalid JSON" }, { status: 400 });
  }

  const { conversation_id, persona_id, user_email, title, messages } = body;
  if (!conversation_id || !persona_id || !Array.isArray(messages)) {
    return NextResponse.json({ error: "missing required fields" }, { status: 400 });
  }

  const pool = getLakebasePool();
  const client = await pool.connect();
  try {
    await client.query("BEGIN");

    // Upsert the conversation row. The message_count + last_message_at are
    // computed by counting + selecting MAX(created_at) at the end.
    await client.query(
      `INSERT INTO helix_chat.conversations (id, persona_id, user_email, title)
       VALUES ($1, $2, $3, $4)
       ON CONFLICT (id) DO UPDATE
         SET persona_id = EXCLUDED.persona_id,
             user_email = COALESCE(EXCLUDED.user_email, helix_chat.conversations.user_email),
             title      = COALESCE(EXCLUDED.title, helix_chat.conversations.title)`,
      [conversation_id, persona_id, user_email ?? null, title ?? null],
    );

    for (const m of messages) {
      await client.query(
        `INSERT INTO helix_chat.messages
           (conversation_id, role, content, persona_id, pathname, mas_route, latency_ms, error)
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8)`,
        [
          conversation_id,
          m.role,
          m.content,
          persona_id,
          m.pathname ?? null,
          m.mas_route ?? null,
          m.latency_ms ?? null,
          m.error ?? null,
        ],
      );
    }

    // Refresh the denormalized counters on the parent conversation.
    await client.query(
      `UPDATE helix_chat.conversations c
         SET message_count   = (SELECT COUNT(*) FROM helix_chat.messages WHERE conversation_id = c.id),
             last_message_at = COALESCE(
               (SELECT MAX(created_at) FROM helix_chat.messages WHERE conversation_id = c.id),
               c.last_message_at
             )
       WHERE c.id = $1`,
      [conversation_id],
    );

    await client.query("COMMIT");
    return NextResponse.json({ ok: true, persisted: messages.length });
  } catch (err) {
    try { await client.query("ROLLBACK"); } catch { /* ignore */ }
    const msg = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: msg }, { status: 500 });
  } finally {
    client.release();
  }
}
