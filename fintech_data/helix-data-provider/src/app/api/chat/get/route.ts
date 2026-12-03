/**
 * GET /api/chat/get?id=<conversation_id>
 *
 * Returns all messages for a conversation, in order. Used by the dock to
 * restore a thread from Lakebase when localStorage doesn't have it.
 */

import { NextRequest, NextResponse } from "next/server";
import { getLakebasePool, isLakebaseConfigured } from "@/lib/lakebase";

export const dynamic = "force-dynamic";

export async function GET(req: NextRequest) {
  if (!isLakebaseConfigured()) {
    return NextResponse.json({ messages: [] });
  }

  const id = req.nextUrl.searchParams.get("id");
  if (!id) {
    return NextResponse.json({ error: "missing id" }, { status: 400 });
  }

  try {
    const pool = getLakebasePool();
    const { rows } = await pool.query(
      `SELECT id, role, content, pathname, mas_route, latency_ms, error, created_at
         FROM helix_chat.messages
        WHERE conversation_id = $1
        ORDER BY created_at ASC, id ASC`,
      [id],
    );
    return NextResponse.json({ messages: rows });
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: msg, messages: [] }, { status: 500 });
  }
}
