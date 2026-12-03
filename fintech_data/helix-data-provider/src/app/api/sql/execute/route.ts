import { NextResponse } from "next/server";
import { executeSql } from "@/lib/databricks-sql";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(req: Request) {
  let body: { sql?: unknown };
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON body" }, { status: 400 });
  }
  const sql = typeof body.sql === "string" ? body.sql.trim() : "";
  if (!sql) {
    return NextResponse.json({ error: "Missing `sql` string" }, { status: 400 });
  }

  // Databricks Apps inject the viewer's OBO token via X-Forwarded-Access-Token.
  // Locally, this header is absent and the executeSql helper falls back to the
  // PAT in DATABRICKS_TOKEN.
  const userToken = req.headers.get("x-forwarded-access-token");

  try {
    const result = await executeSql(sql, userToken);
    return NextResponse.json(result);
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json({ error: message }, { status: 400 });
  }
}
