import { NextRequest, NextResponse } from "next/server";
import { addMessage } from "@/lib/databricks-genie";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(
  req: NextRequest,
  { params }: { params: Promise<{ spaceId: string; conversationId: string }> },
) {
  const { spaceId, conversationId } = await params;
  let body: { content?: unknown };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }
  const content = typeof body.content === "string" ? body.content.trim() : "";
  if (!content) {
    return NextResponse.json({ error: "Missing `content` string" }, { status: 400 });
  }
  const userToken = req.headers.get("x-forwarded-access-token");
  const result = await addMessage(spaceId, conversationId, content, userToken);
  if (!result.success) {
    return NextResponse.json({ error: result.error }, { status: result.status });
  }
  return NextResponse.json(result.data);
}
