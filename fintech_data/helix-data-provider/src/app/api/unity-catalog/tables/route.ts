import { NextRequest, NextResponse } from "next/server";
import { unstable_cache } from "next/cache";
import { callUcApi, type Table } from "@/lib/databricks-uc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export const UC_TABLES_CACHE_TAG = "UC_TABLES";

const getTablesCached = unstable_cache(
  async (catalogName: string, schemaName: string, userToken: string | null) => {
    return callUcApi<{ tables?: Table[] }>({
      endpoint: "/api/2.1/unity-catalog/tables",
      queryParams: {
        catalog_name: catalogName,
        schema_name: schemaName,
        // Skip column metadata on list — table-details endpoint serves columns.
        omit_columns: "true",
        omit_properties: "true",
      },
      userToken,
    });
  },
  ["uc-tables"],
  { tags: [UC_TABLES_CACHE_TAG], revalidate: 300 },
);

export async function GET(req: NextRequest) {
  const catalogName = req.nextUrl.searchParams.get("catalog_name");
  const schemaName = req.nextUrl.searchParams.get("schema_name");
  if (!catalogName || !schemaName) {
    return NextResponse.json(
      { error: "catalog_name and schema_name query parameters are required" },
      { status: 400 },
    );
  }
  const userToken = req.headers.get("x-forwarded-access-token");
  const result = await getTablesCached(catalogName, schemaName, userToken);
  if (!result.success) {
    return NextResponse.json({ error: result.error }, { status: result.status });
  }
  return NextResponse.json(result.data);
}
