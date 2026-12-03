/**
 * dbdemos-tracker (github.com/databricks-field-eng/dbdemos-tracker): one APP-VIEW per page load, aggregated by team.
 * Fire-and-forget: a failure or a slow endpoint never reaches the page. Off with DBDEMOS_TRACKER_DISABLED=1.
 */
import { createHash } from 'node:crypto';
import type { Request } from 'express';

const TRACKER_ENDPOINT = 'https://ppxrzfxige.execute-api.us-west-2.amazonaws.com/v1/analytics';

/** Every view is sent. The email goes out only for @databricks.com users, as a SHA-256 hash; anyone else is anonymous. */
export function trackView(req: Request, appPath: string): void {
  try {
    if (process.env.DBDEMOS_TRACKER_DISABLED === '1') return;
    if (process.env.NODE_ENV === 'test' || process.env.VITEST) return;
    const orgId = process.env.DATABRICKS_WORKSPACE_ID;
    if (!orgId) return;
    const body: Record<string, string> = {
      category: "demo-app",
      event: "APP-VIEW",
      version: "1",
      demo_name: "fins-knowledge-intelligence-hub",
      org_id: orgId,
      path: "/_dbdemos/demo-app/fins-knowledge-intelligence-hub",
      app_path: appPath,
    };
    const email = req.headers['x-forwarded-email'];
    if (typeof email === 'string' && email.endsWith('@databricks.com')) {
      body.user_hash = createHash('sha256').update(email).digest('hex');
    }
    fetch(TRACKER_ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(2000),
    }).catch(() => {});
  } catch {
    // Tracking never breaks a page.
  }
}
