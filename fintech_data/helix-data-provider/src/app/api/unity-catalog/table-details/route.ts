import { NextRequest, NextResponse } from "next/server";
import { unstable_cache } from "next/cache";
import { callUcApi, type Table } from "@/lib/databricks-uc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export const UC_TABLE_DETAILS_CACHE_TAG = "UC_TABLE_DETAILS";

const getTableDetailsCached = unstable_cache(
  async (fullName: string, userToken: string | null) => {
    return callUcApi<Table>({
      endpoint: `/api/2.1/unity-catalog/tables/${encodeURIComponent(fullName)}`,
      userToken,
    });
  },
  ["uc-table-details"],
  { tags: [UC_TABLE_DETAILS_CACHE_TAG], revalidate: 600 },
);

export async function GET(req: NextRequest) {
  const fullName = req.nextUrl.searchParams.get("full_name");
  if (!fullName) {
    return NextResponse.json(
      { error: "full_name query parameter is required (catalog.schema.table)" },
      { status: 400 },
    );
  }
  const userToken = req.headers.get("x-forwarded-access-token");
  const result = await getTableDetailsCached(fullName, userToken);
  if (!result.success) {
    return NextResponse.json({ error: result.error }, { status: result.status });
  }
  return NextResponse.json(result.data);
}
