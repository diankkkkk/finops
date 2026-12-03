/**
 * Server-side helper for calling Databricks Unity Catalog REST APIs.
 *
 * Mirrors the auth pattern in `databricks-sql.ts` but mints an `all-apis`-scoped
 * token (UC REST endpoints reject `sql`-scoped tokens). Auth precedence:
 *   1. Apps SP credentials (`DATABRICKS_M2M_CLIENT_ID` / `_SECRET`, or
 *      `DATABRICKS_CLIENT_ID` / `_SECRET` injected by the Apps runtime) — mint
 *      a fresh token with scope `all-apis`. The SP needs USE CATALOG / USE
 *      SCHEMA / BROWSE on the UC objects you want to enumerate.
 *   2. `X-Forwarded-Access-Token` (OBO) — viewer's on-behalf-of token.
 *   3. `DATABRICKS_TOKEN` (PAT) — local-dev fallback.
 */

function host(): string {
  const h = process.env.DATABRICKS_HOST;
  if (!h) throw new Error("DATABRICKS_HOST is not set");
  return h.startsWith("http") ? h.replace(/\/$/, "") : `https://${h.replace(/\/$/, "")}`;
}

let cachedSpToken: { token: string; expiresAt: number } | null = null;

async function mintSpAllApisToken(): Promise<string | null> {
  const cid = process.env.DATABRICKS_M2M_CLIENT_ID ?? process.env.DATABRICKS_CLIENT_ID;
  const secret = process.env.DATABRICKS_M2M_CLIENT_SECRET ?? process.env.DATABRICKS_CLIENT_SECRET;
  if (!cid || !secret) return null;

  const now = Date.now();
  if (cachedSpToken && cachedSpToken.expiresAt > now + 60_000) return cachedSpToken.token;

  const auth = Buffer.from(`${cid}:${secret}`).toString("base64");
  const res = await fetch(`${host()}/oidc/v1/token`, {
    method: "POST",
    headers: {
      Authorization: `Basic ${auth}`,
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: new URLSearchParams({ grant_type: "client_credentials", scope: "all-apis" }),
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`SP all-apis token mint failed (${res.status}): ${body}`);
  }
  const data = (await res.json()) as { access_token?: string; expires_in?: number };
  if (!data.access_token) throw new Error("No access_token in SP token response");
  cachedSpToken = { token: data.access_token, expiresAt: now + (data.expires_in ?? 3600) * 1000 };
  return data.access_token;
}

async function resolveToken(userToken: string | null): Promise<string> {
  const sp = await mintSpAllApisToken();
  if (sp) return sp;
  if (userToken) return userToken;
  const pat = process.env.DATABRICKS_TOKEN;
  if (pat) return pat;
  throw new Error(
    "No Databricks credentials available for Unity Catalog API. Set DATABRICKS_M2M_CLIENT_ID / _SECRET (or DATABRICKS_TOKEN) in .env.local.",
  );
}

export type UcApiOk<T> = { success: true; data: T; status: number };
export type UcApiErr = { success: false; error: string; status: number };
export type UcApiResult<T> = UcApiOk<T> | UcApiErr;

export async function callUcApi<T>(opts: {
  endpoint: string;
  queryParams?: Record<string, string>;
  userToken?: string | null;
}): Promise<UcApiResult<T>> {
  const token = await resolveToken(opts.userToken ?? null);
  const qs = opts.queryParams
    ? "?" + new URLSearchParams(opts.queryParams).toString()
    : "";
  const res = await fetch(`${host()}${opts.endpoint}${qs}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    return { success: false, error: text || `Request failed (${res.status})`, status: res.status };
  }
  const data = (await res.json()) as T;
  return { success: true, data, status: res.status };
}

export interface Catalog {
  name: string;
  comment?: string;
  owner?: string;
  catalog_type?: string;
  metastore_id?: string;
}

export interface Schema {
  name: string;
  catalog_name: string;
  full_name?: string;
  comment?: string;
  owner?: string;
}

export interface Table {
  name: string;
  catalog_name: string;
  schema_name: string;
  full_name?: string;
  table_type?: string;
  data_source_format?: string;
  comment?: string;
  owner?: string;
  columns?: Column[];
}

export interface Column {
  name: string;
  type_text: string;
  type_name?: string;
  position?: number;
  nullable?: boolean;
  comment?: string;
}
