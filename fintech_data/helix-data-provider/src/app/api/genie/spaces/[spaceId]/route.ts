import { NextRequest, NextResponse } from "next/server";
import { getSpace, parseSerializedSpace } from "@/lib/databricks-genie";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(
  req: NextRequest,
  { params }: { params: Promise<{ spaceId: string }> },
) {
  const { spaceId } = await params;
  const userToken = req.headers.get("x-forwarded-access-token");
  const result = await getSpace(spaceId, userToken);
  if (!result.success) {
    return NextResponse.json({ error: result.error }, { status: result.status });
  }
  // Parse + return the curation surface alongside the raw metadata so the
  // client doesn't have to re-parse the (potentially large) JSON string.
  const parsed = parseSerializedSpace(result.data);
  return NextResponse.json({
    space_id: result.data.space_id,
    title: result.data.title,
    description: result.data.description,
    warehouse_id: result.data.warehouse_id,
    serialized: parsed,
  });
}
