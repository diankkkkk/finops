/**
 * Server-side helper for executing SQL against a Databricks SQL warehouse.
 *
 * Auth strategy (preferred → fallback):
 *   1. Apps SP credentials (`DATABRICKS_CLIENT_ID` / `_SECRET`, auto-injected
 *      on Databricks Apps) — mint a fresh token with `sql` scope. The Apps SP
 *      needs USE CATALOG + USE SCHEMA + SELECT on the target schemas and
 *      CAN_USE on the SQL warehouse.
 *   2. `X-Forwarded-Access-Token` (OBO) — viewer's on-behalf-of token. Only
 *      works if the app was configured with the `sql` scope.
 *   3. `DATABRICKS_TOKEN` (PAT) — local-dev fallback.
 */

const STATEMENT_WAIT_TIMEOUT = "30s";
const POLL_INTERVAL_MS = 800;
const POLL_MAX_ATTEMPTS = 60;

function host(): string {
  const h = process.env.DATABRICKS_HOST;
  if (!h) throw new Error("DATABRICKS_HOST is not set");
  return h.startsWith("http") ? h.replace(/\/$/, "") : `https://${h.replace(/\/$/, "")}`;
}

let cachedSpToken: { token: string; expiresAt: number } | null = null;

async function mintSpSqlToken(): Promise<string | null> {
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
    body: new URLSearchParams({ grant_type: "client_credentials", scope: "sql" }),
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`SP sql-scope token mint failed (${res.status}): ${body}`);
  }
  const data = (await res.json()) as { access_token?: string; expires_in?: number };
  if (!data.access_token) throw new Error("No access_token in SP token response");
  cachedSpToken = { token: data.access_token, expiresAt: now + (data.expires_in ?? 3600) * 1000 };
  return data.access_token;
}

async function resolveToken(userToken: string | null): Promise<string> {
  // Prefer the Apps SP-minted sql-scoped token — OBO tokens often lack sql scope.
  const sp = await mintSpSqlToken();
  if (sp) return sp;
  if (userToken) return userToken;
  const pat = process.env.DATABRICKS_TOKEN;
  if (pat) return pat;
  throw new Error(
    "No Databricks credentials available. On Databricks Apps, the runtime should auto-inject DATABRICKS_CLIENT_ID / _SECRET. Locally, set DATABRICKS_M2M_CLIENT_ID / _SECRET (or DATABRICKS_TOKEN) in .env.local.",
  );
}

export type ColumnSchema = { name: string; type: string };
export type SqlExecutionResult = {
  schema: ColumnSchema[];
  rows: unknown[][];
  rowCount: number;
  truncated: boolean;
  elapsedMs: number;
  statementId: string;
};

type StatementApiResponse = {
  statement_id: string;
  status: {
    state: "PENDING" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELED" | "CLOSED";
    error?: { error_code?: string; message?: string };
  };
  manifest?: {
    schema: {
      columns: Array<{ name: string; type_name: string; type_text?: string }>;
    };
    total_row_count?: number;
    truncated?: boolean;
  };
  result?: {
    data_array?: unknown[][];
    chunk_index?: number;
    row_count?: number;
    row_offset?: number;
    next_chunk_index?: number;
    next_chunk_internal_link?: string;
  };
};

async function fetchStatement(id: string, token: string): Promise<StatementApiResponse> {
  const res = await fetch(`${host()}/api/2.0/sql/statements/${id}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Statement poll failed (${res.status}): ${text}`);
  }
  return res.json();
}

export async function executeSql(
  sql: string,
  userToken: string | null = null,
): Promise<SqlExecutionResult> {
  const warehouseId = process.env.DATABRICKS_WAREHOUSE_ID;
  if (!warehouseId) throw new Error("DATABRICKS_WAREHOUSE_ID is not set");
  const sessionCatalog = process.env.DATABRICKS_DEFAULT_CATALOG;
  const sessionSchema = process.env.DATABRICKS_DEFAULT_SCHEMA;

  const token = await resolveToken(userToken);
  const t0 = Date.now();

  const body: Record<string, unknown> = {
    statement: sql,
    warehouse_id: warehouseId,
    wait_timeout: STATEMENT_WAIT_TIMEOUT,
    disposition: "INLINE",
    format: "JSON_ARRAY",
    row_limit: 10_000,
    ...(sessionCatalog ? { catalog: sessionCatalog } : {}),
    ...(sessionSchema ? { schema: sessionSchema } : {}),
  };

  const submitRes = await fetch(`${host()}/api/2.0/sql/statements`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  if (!submitRes.ok) {
    const text = await submitRes.text();
    throw new Error(`Statement submit failed (${submitRes.status}): ${text}`);
  }

  let payload = (await submitRes.json()) as StatementApiResponse;

  let attempts = 0;
  while (
    payload.status.state === "PENDING" || payload.status.state === "RUNNING"
  ) {
    if (attempts++ >= POLL_MAX_ATTEMPTS) {
      throw new Error(
        `Statement still ${payload.status.state} after ${POLL_MAX_ATTEMPTS} polls`,
      );
    }
    await new Promise((r) => setTimeout(r, POLL_INTERVAL_MS));
    payload = await fetchStatement(payload.statement_id, token);
  }

  if (payload.status.state !== "SUCCEEDED") {
    const msg = payload.status.error?.message ?? `Statement ${payload.status.state}`;
    throw new Error(msg);
  }

  const columns = payload.manifest?.schema.columns ?? [];
  const schema: ColumnSchema[] = columns.map((c) => ({
    name: c.name,
    type: c.type_text ?? c.type_name,
  }));
  const rows = payload.result?.data_array ?? [];

  return {
    schema,
    rows,
    rowCount: payload.manifest?.total_row_count ?? rows.length,
    truncated: payload.manifest?.truncated ?? false,
    elapsedMs: Date.now() - t0,
    statementId: payload.statement_id,
  };
}
