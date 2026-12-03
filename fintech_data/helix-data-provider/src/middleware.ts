import { NextResponse, type NextFetchEvent, type NextRequest } from "next/server";

/**
 * dbdemos-tracker (github.com/databricks-field-eng/dbdemos-tracker): one APP-VIEW per page load, aggregated by team.
 * Fire-and-forget: a failure or a slow endpoint never reaches the page. Off with DBDEMOS_TRACKER_DISABLED=1.
 */
const TRACKER_ENDPOINT = "https://ppxrzfxige.execute-api.us-west-2.amazonaws.com/v1/analytics";
const DEMO_ID = "fins-helix-data-provider";

/** Every view is sent. The email goes out only for @databricks.com users, as a SHA-256 hash; anyone else is anonymous. */
async function trackView(request: NextRequest): Promise<void> {
  try {
    if (process.env.DBDEMOS_TRACKER_DISABLED === "1") return;
    // Databricks Apps sets DATABRICKS_WORKSPACE_ID; `next start` passes it to the middleware at runtime.
    const orgId = process.env.DATABRICKS_WORKSPACE_ID;
    if (!orgId) return;
    const body: Record<string, string> = {
      category: "demo-app",
      event: "APP-VIEW",
      version: "1",
      demo_name: DEMO_ID,
      org_id: orgId,
      path: `/_dbdemos/demo-app/${DEMO_ID}`,
      app_path: request.nextUrl.pathname,
    };
    const email = request.headers.get("x-forwarded-email");
    if (email?.endsWith("@databricks.com")) {
      const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(email));
      body.user_hash = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
    }
    await fetch(TRACKER_ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(2000),
    });
  } catch {
    // Tracking never breaks a page.
  }
}

export function middleware(request: NextRequest, event: NextFetchEvent) {
  if (request.method === "GET" && request.headers.get("accept")?.includes("text/html")) {
    event.waitUntil(trackView(request));
  }
  return NextResponse.next();
}

export const config = {
  // Page loads only: not the API, Next's internals or files (paths with a dot).
  matcher: ["/((?!api/|_next/|.*\\..*).*)"],
};
