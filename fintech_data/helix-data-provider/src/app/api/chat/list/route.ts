/**
 * GET /api/chat/list?persona=<id>&limit=<n>
 *
 * Returns the most recent conversations for the given persona. Used by the
 * dock to backfill cross-device when localStorage is empty.
 */

import { NextRequest, NextResponse } from "next/server";
import { getLakebasePool, isLakebaseConfigured } from "@/lib/lakebase";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  if (!isLakebaseConfigured()) {
    return NextResponse.json({ conversations: [] });
  }

  const personaId = req.nextUrl.searchParams.get("persona");
  const limit = Math.min(50, Math.max(1, Number(req.nextUrl.searchParams.get("limit") ?? 20)));
  if (!personaId) {
    return NextResponse.json({ error: "missing persona" }, { status: 400 });
  }

  try {
    const pool = getLakebasePool();
    const { rows } = await pool.query(
      `SELECT id, persona_id, user_email, title, created_at, last_message_at, message_count
         FROM helix_chat.conversations
        WHERE persona_id = $1
        ORDER BY last_message_at DESC
        LIMIT $2`,
      [personaId, limit],
    );
    return NextResponse.json({ conversations: rows });
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: msg, conversations: [] }, { status: 500 });
  }
}
