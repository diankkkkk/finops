/**
 * Lakebase (Databricks Postgres) connection helper.
 *
 * Lakebase auth is short-lived OAuth tokens minted via the Databricks REST
 * API. We cache one token + connection pool at the module level and rotate
 * it when it nears expiry. All chat-history I/O goes through this.
 *
 * Env vars consumed:
 *   DATABRICKS_HOST            — workspace base URL (no trailing slash)
 *   DATABRICKS_TOKEN           — optional PAT override (local dev). On Apps,
 *                                leave unset: the auto-injected
 *                                DATABRICKS_CLIENT_ID / _SECRET mint an SP
 *                                `all-apis` token instead. The SP gets its
 *                                Postgres role from the app's `database`
 *                                resource, so LAKEBASE_USER = its client_id.
 *   LAKEBASE_INSTANCE_NAME     — instance to mint creds for (defaults to
 *                                "helix-chat-history").
 *   LAKEBASE_HOST              — PG hostname (read/write DNS from the
 *                                instance metadata).
 *   LAKEBASE_DATABASE          — PG database name (defaults to
 *                                "databricks_postgres").
 *   LAKEBASE_USER              — PG user (defaults to the workspace user
 *                                email — must match the principal that
 *                                minted the credential).
 */

import { Pool } from "pg";

type CachedCreds = {
  token: string;
  /** Epoch ms when this token expires. */
  expiresAt: number;
};

let cached: CachedCreds | null = null;
let pool: Pool | null = null;

const TOKEN_REFRESH_MARGIN_MS = 5 * 60 * 1000; // refresh 5min before expiry

function env(name: string, fallback?: string): string {
  const v = process.env[name];
  if (v) return v;
  if (fallback !== undefined) return fallback;
  throw new Error(`Missing env var: ${name}`);
}

// Same SP pattern as databricks-uc.ts: the credential mint API needs an
// `all-apis`-scoped token, which the Apps SP can mint for itself.
async function mintSpAllApisToken(host: string): Promise<string | null> {
  const cid = process.env.DATABRICKS_M2M_CLIENT_ID ?? process.env.DATABRICKS_CLIENT_ID;
  const secret = process.env.DATABRICKS_M2M_CLIENT_SECRET ?? process.env.DATABRICKS_CLIENT_SECRET;
  if (!cid || !secret) return null;
  const auth = Buffer.from(`${cid}:${secret}`).toString("base64");
  const res = await fetch(`${host}/oidc/v1/token`, {
    method: "POST",
    headers: { Authorization: `Basic ${auth}`, "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ grant_type: "client_credentials", scope: "all-apis" }),
  });
  if (!res.ok) throw new Error(`SP all-apis token mint failed (${res.status}): ${await res.text().catch(() => "")}`);
  const data = (await res.json()) as { access_token?: string };
  return data.access_token ?? null;
}

async function mintCredential(): Promise<CachedCreds> {
  const host = env("DATABRICKS_HOST").replace(/\/$/, "");
  const token = process.env.DATABRICKS_TOKEN || (await mintSpAllApisToken(host));
  if (!token) throw new Error("Missing env var: DATABRICKS_TOKEN (or DATABRICKS_CLIENT_ID / _SECRET)");
  const instance = env("LAKEBASE_INSTANCE_NAME", "helix-chat-history");

  // POST /api/2.0/database/credentials — mint a short-lived PG password
  // scoped to the given Lakebase instance.
  const res = await fetch(`${host}/api/2.0/database/credentials`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      instance_names: [instance],
      request_id: globalThis.crypto?.randomUUID?.() ?? `helix-${Date.now()}`,
    }),
  });
  if (!res.ok) {
    throw new Error(`Lakebase credential mint failed: ${res.status} ${await res.text().catch(() => "")}`);
  }
  const body = (await res.json()) as { token: string; expiration_time: string };
  return {
    token: body.token,
    expiresAt: new Date(body.expiration_time).getTime(),
  };
}

async function getToken(): Promise<string> {
  const now = Date.now();
  if (cached && cached.expiresAt - now > TOKEN_REFRESH_MARGIN_MS) {
    return cached.token;
  }
  cached = await mintCredential();
  return cached.token;
}

/**
 * Return a pg.Pool wired to the Lakebase instance. The pool uses a dynamic
 * `password` factory so each new connection picks up the freshest token
 * — pg.Pool calls this function whenever it needs to open a connection.
 */
export function getLakebasePool(): Pool {
  if (pool) return pool;

  const host = env("LAKEBASE_HOST");
  const database = env("LAKEBASE_DATABASE", "databricks_postgres");
  const user = env("LAKEBASE_USER");

  pool = new Pool({
    host,
    port: 5432,
    database,
    user,
    password: async () => getToken(),
    ssl: { rejectUnauthorized: false },
    max: 5,
    idleTimeoutMillis: 30_000,
    connectionTimeoutMillis: 10_000,
  });

  return pool;
}

/** Truth-y check used by the API routes — Lakebase is optional in dev. */
export function isLakebaseConfigured(): boolean {
  return Boolean(process.env.LAKEBASE_HOST && process.env.LAKEBASE_USER);
}
