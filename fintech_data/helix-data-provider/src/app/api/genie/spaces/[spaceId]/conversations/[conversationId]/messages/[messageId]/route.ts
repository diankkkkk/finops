import { NextRequest, NextResponse } from "next/server";
import { getMessage } from "@/lib/databricks-genie";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(
  req: NextRequest,
  {
    params,
  }: {
    params: Promise<{ spaceId: string; conversationId: string; messageId: string }>;
  },
) {
  const { spaceId, conversationId, messageId } = await params;
  const userToken = req.headers.get("x-forwarded-access-token");
  const result = await getMessage(spaceId, conversationId, messageId, userToken);
  if (!result.success) {
    return NextResponse.json({ error: result.error }, { status: result.status });
  }
  return NextResponse.json(result.data);
}
