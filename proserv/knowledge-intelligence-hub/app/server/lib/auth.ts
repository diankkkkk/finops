import type { Request } from 'express';
import { getExecutionContext } from '@databricks/appkit';
import { WorkspaceClient } from '@databricks/sdk-experimental';

/**
 * Build the Authorization header for an outbound Databricks call.
 *
 * - Prod: Databricks Apps injects `x-forwarded-access-token` for OBO — use it
 *   so the call is attributed to the viewing user (MLflow traces, audit logs,
 *   UC permissions).
 * - Dev / no forwarded token: delegate to the SDK's auth chain via the
 *   current WorkspaceClient. This picks up the CLI profile, handles OAuth
 *   refresh automatically (no more 1-hour token expiry), works with service
 *   principal creds, Azure CLI, etc. — whatever the user's local config is.
 *
 * Callers do `const headers = await authHeaders(req); h.set('Content-Type', ...)`
 * and pass `headers` straight to `fetch()`.
 */
export async function authHeaders(req: Request): Promise<Headers> {
  const h = new Headers();
  const userToken = req.headers['x-forwarded-access-token'] as string | undefined;
  if (userToken) {
    h.set('Authorization', `Bearer ${userToken}`);
    return h;
  }
  const { client } = getExecutionContext();
  await client.config.authenticate(h);
  return h;
}

/**
 * Always authenticate as the App's service principal (never OBO). Use this for
 * non-sensitive resources the SP is granted directly — e.g. the preview-image
 * volume proxy: the forwarded user token is scope-limited and 403s on the Files
 * API, whereas the SP holds READ VOLUME on the raw_data volume.
 *
 * CAVEAT: inside an appkit `asUser` scope (e.g. the agent request), the
 * execution context's client is the USER's OBO client — so this returns the
 * user token there, NOT the SP. For calls that must always run as the SP
 * regardless of context (model serving), use `appSpHeaders()`.
 */
export async function spHeaders(): Promise<Headers> {
  const h = new Headers();
  const { client } = getExecutionContext();
  await client.config.authenticate(h);
  return h;
}

// Service-principal auth for model-serving calls.
//
// The forwarded user (OBO) token lacks the `model-serving` / `model-serving-
// inference` scopes and 403s; the app SP's `all-apis` token is accepted
// (verified — 200 on /serving-endpoints/responses).
//
// Subtlety: the SDK's `config.authenticate()` re-resolves the token on EACH
// call through appkit's ambient (AsyncLocalStorage) execution context — so
// calling it inside the agent's `asUser` scope yields the USER token, not the
// SP. We therefore mint the SP token STRING in the service context (module load
// at boot, and a timer) and just reuse that string on request — never calling
// authenticate() from inside a user-scoped request.
let spTokenStr = '';
let spTokenRefreshedAt = 0;

async function refreshSpToken(): Promise<void> {
  // A NEW client each time: a long-lived client can keep handing back a cached
  // token that model serving later rejects ("403 Invalid Token" after the app
  // has been up for hours). A fresh client always mints a fresh token.
  const spClient = new WorkspaceClient({});
  const h = new Headers();
  await spClient.config.authenticate(h);
  const t = h.get('Authorization')?.replace(/^Bearer /, '') ?? '';
  if (t) {
    spTokenStr = t;
    spTokenRefreshedAt = Date.now();
  }
}

// Warm up at module load (boot = service context) and refresh every 30 min
// (tokens live ~1h). Timer callbacks run outside any request's ALS store, so
// they resolve as the SP too.
refreshSpToken().catch((e) => console.error('[auth] SP token warmup failed:', e));
setInterval(() => {
  refreshSpToken().catch((e) => console.error('[auth] SP token refresh failed:', e));
}, 30 * 60 * 1000).unref?.();

/**
 * Authorization header carrying the APP SERVICE PRINCIPAL token (see above).
 * Use for model-serving calls, which the OBO token can't satisfy.
 */
/** Force a fresh SP token now (e.g. after a 403 Invalid Token) and return it. */
export async function forceRefreshSpToken(): Promise<string> {
  await refreshSpToken();
  return spTokenStr;
}

export async function appSpHeaders(): Promise<Headers> {
  // Fallback: if the boot warmup hasn't landed yet, refresh once. This runs at
  // most on the very first request after boot, before any user scope is active.
  if (!spTokenStr || Date.now() - spTokenRefreshedAt > 55 * 60 * 1000) {
    await refreshSpToken();
  }
  const h = new Headers();
  h.set('Authorization', `Bearer ${spTokenStr}`);
  return h;
}
