/**
 * Diagnostic endpoint — answers "what does the running app actually see?"
 *
 * No application-level auth check. Databricks Apps gates the entire URL
 * behind workspace SSO before any request reaches this route, so anyone
 * who can hit this endpoint is already authenticated against the
 * workspace. The endpoint NEVER returns secret values — only booleans,
 * lengths, and identifiers safe to log.
 *
 * Usage (in a browser, signed into the workspace):
 *   https://<app-url>/api/debug/diag
 * Or via the /debug page which fetches this and pretty-prints it.
 *
 * For local-dev access (no SSO gate locally):
 *   curl http://localhost:3000/api/debug/diag
 */
import { NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function maskedLength(s: string | undefined | null): number | null {
  return s ? s.length : null;
}

export async function GET(req: Request) {
  const pat = process.env.DATABRICKS_TOKEN;
  const obo = req.headers.get("x-forwarded-access-token");
  const oboPresent = !!obo;
  // Mirror the resolveToken priority used by /api/ai/product-qa.
  const whichWins: "pat" | "obo" | "none" = pat ? "pat" : oboPresent ? "obo" : "none";

  return NextResponse.json({
    buildSha: process.env.NEXT_PUBLIC_BUILD_SHA ?? "unknown",
    nodeEnv: process.env.NODE_ENV ?? null,
    runtime: "nodejs",
    auth: {
      hasPat: !!pat,
      patLength: maskedLength(pat),
      hasObo: oboPresent,
      oboLength: maskedLength(obo),
      whichWins,
    },
    mas: {
      hasAgentEndpoint: !!process.env.HELIX_AGENT_ENDPOINT,
      agentEndpoint: process.env.HELIX_AGENT_ENDPOINT ?? null,
      agentHost: process.env.HELIX_AGENT_HOST ?? null,
    },
    sql: {
      hasHost: !!process.env.DATABRICKS_HOST,
      hasWarehouse: !!process.env.DATABRICKS_WAREHOUSE_ID,
      defaultCatalog: process.env.DATABRICKS_DEFAULT_CATALOG ?? null,
    },
    lakebase: {
      hasInstance: !!process.env.LAKEBASE_INSTANCE_NAME,
      hasHost: !!process.env.LAKEBASE_HOST,
      hasDatabase: !!process.env.LAKEBASE_DATABASE,
      hasUser: !!process.env.LAKEBASE_USER,
    },
    serverTime: new Date().toISOString(),
  });
}
