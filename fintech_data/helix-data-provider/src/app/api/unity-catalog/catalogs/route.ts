import { NextRequest, NextResponse } from "next/server";
import { unstable_cache } from "next/cache";
import { callUcApi, type Catalog } from "@/lib/databricks-uc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export const UC_CATALOGS_CACHE_TAG = "UC_CATALOGS";

const getCatalogs = unstable_cache(
  async (userToken: string | null) => {
    return callUcApi<{ catalogs?: Catalog[] }>({
      endpoint: "/api/2.1/unity-catalog/catalogs",
      userToken,
    });
  },
  ["uc-catalogs"],
  { tags: [UC_CATALOGS_CACHE_TAG], revalidate: 300 },
);

export async function GET(req: NextRequest) {
  const userToken = req.headers.get("x-forwarded-access-token");
  const result = await getCatalogs(userToken);
  if (!result.success) {
    return NextResponse.json({ error: result.error }, { status: result.status });
  }
  return NextResponse.json(result.data);
}
