import { NextRequest, NextResponse } from "next/server";
import { getAttachmentQueryResult } from "@/lib/databricks-genie";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(
  req: NextRequest,
  {
    params,
  }: {
    params: Promise<{
      spaceId: string;
      conversationId: string;
      messageId: string;
      attachmentId: string;
    }>;
  },
) {
  const { spaceId, conversationId, messageId, attachmentId } = await params;
  const userToken = req.headers.get("x-forwarded-access-token");
  const result = await getAttachmentQueryResult(
    spaceId,
    conversationId,
    messageId,
    attachmentId,
    userToken,
  );
  if (!result.success) {
    return NextResponse.json({ error: result.error }, { status: result.status });
  }
  return NextResponse.json(result.data);
}
