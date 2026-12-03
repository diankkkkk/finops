import { NextRequest, NextResponse } from "next/server";
import { unstable_cache } from "next/cache";
import { callUcApi, type Schema } from "@/lib/databricks-uc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export const UC_SCHEMAS_CACHE_TAG = "UC_SCHEMAS";

const getSchemasCached = unstable_cache(
  async (catalogName: string, userToken: string | null) => {
    return callUcApi<{ schemas?: Schema[] }>({
      endpoint: "/api/2.1/unity-catalog/schemas",
      queryParams: { catalog_name: catalogName },
      userToken,
    });
  },
  ["uc-schemas"],
  { tags: [UC_SCHEMAS_CACHE_TAG], revalidate: 300 },
);

export async function GET(req: NextRequest) {
  const catalogName = req.nextUrl.searchParams.get("catalog_name");
  if (!catalogName) {
    return NextResponse.json(
      { error: "catalog_name query parameter is required" },
      { status: 400 },
    );
  }
  const userToken = req.headers.get("x-forwarded-access-token");
  const result = await getSchemasCached(catalogName, userToken);
  if (!result.success) {
    return NextResponse.json({ error: result.error }, { status: result.status });
  }
  return NextResponse.json(result.data);
}
