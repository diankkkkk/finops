/**
 * GET /api/chat/recent?persona=<id>&limit=<n>&org=<name>
 *
 * Recent messages joined with their parent conversation. Used by the
 * /agents Live Activity feed and the /audit page to surface real Helix
 * AI interactions captured in Lakebase — same source of truth as the
 * underlying chat history.
 *
 * Query params (all optional):
 *  - persona: filter to messages produced under this persona id
 *  - org:     reserved for future use (Lakebase doesn't currently store
 *             org explicitly; the dock writes persona_id + user_email)
 *  - limit:   default 25, max 100
 *
 * Returns 200 with `{messages: []}` when Lakebase isn't configured —
 * the consuming UI just shows zero rows instead of erroring.
 */

import { NextRequest, NextResponse } from "next/server";
import { getLakebasePool, isLakebaseConfigured } from "@/lib/lakebase";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  if (!isLakebaseConfigured()) {
    return NextResponse.json({ messages: [] });
  }

  const personaId = req.nextUrl.searchParams.get("persona");
  const limit = Math.min(
    100,
    Math.max(1, Number(req.nextUrl.searchParams.get("limit") ?? 25)),
  );

  try {
    const pool = getLakebasePool();
    const { rows } = await pool.query(
      `SELECT
         m.id,
         m.conversation_id,
         m.role,
         m.content,
         m.persona_id,
         m.pathname,
         m.mas_route,
         m.latency_ms,
         m.error,
         m.created_at,
         c.user_email,
         c.title
       FROM helix_chat.messages m
       JOIN helix_chat.conversations c ON c.id = m.conversation_id
       WHERE ($1::text IS NULL OR m.persona_id = $1)
       ORDER BY m.created_at DESC
       LIMIT $2`,
      [personaId, limit],
    );
    return NextResponse.json({ messages: rows });
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return NextResponse.json(
      { error: msg, messages: [] },
      { status: 500 },
    );
  }
}
