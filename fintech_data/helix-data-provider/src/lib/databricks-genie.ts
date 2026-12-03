/**
 * Server-side helper for Databricks Genie REST API.
 *
 * Mirrors the auth pattern in `databricks-uc.ts`: mints an `all-apis`-scoped
 * SP token (Genie REST rejects `sql`-scoped tokens) with OBO + PAT fallbacks.
 *
 * The shape we care about for the publisher-side conversational UI:
 *   1. GET space (with serialized_space) — curation surface (instructions,
 *      certified Q→SQL, joins, snippets, attached tables).
 *   2. start-conversation / poll message / query-result — single-turn chat.
 *
 * We intentionally do NOT cache via unstable_cache here — conversation state
 * is per-user/per-turn, and space config changes when a curator edits the
 * space. If we later want to cache space metadata, do it per spaceId with a
 * short revalidate window.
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
    "No Databricks credentials available for Genie API. Set DATABRICKS_M2M_CLIENT_ID/_SECRET (or DATABRICKS_TOKEN) in .env.local.",
  );
}

export type GenieApiOk<T> = { success: true; data: T; status: number };
export type GenieApiErr = { success: false; error: string; status: number };
export type GenieApiResult<T> = GenieApiOk<T> | GenieApiErr;

async function genieFetch<T>(
  path: string,
  init: RequestInit,
  userToken: string | null = null,
): Promise<GenieApiResult<T>> {
  const token = await resolveToken(userToken);
  const res = await fetch(`${host()}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      ...(init.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    return { success: false, error: text || `Request failed (${res.status})`, status: res.status };
  }
  const data = (await res.json()) as T;
  return { success: true, data, status: res.status };
}

/* ── Types — partial, only what the UI actually consumes ──────────── */

export type GenieSpaceMetadata = {
  space_id: string;
  title: string;
  description?: string;
  warehouse_id?: string;
  /** Stringified JSON — parse before consuming. */
  serialized_space?: string;
};

export type SerializedSpaceColumnConfig = {
  column_name: string;
  description?: string[];
  synonyms?: string[];
  exclude?: boolean;
  enable_entity_matching?: boolean;
  enable_format_assistance?: boolean;
};

export type SerializedSpaceTable = {
  identifier: string;
  description?: string[];
  column_configs?: SerializedSpaceColumnConfig[];
};

export type SerializedSpaceTextInstruction = {
  id: string;
  content: string[];
};

export type SerializedSpaceExampleQuerySql = {
  id: string;
  question: string[];
  sql: string[];
  parameters?: Array<{
    name: string;
    type_hint?: string;
    description?: string[];
    default_value?: { values?: string[] };
  }>;
  usage_guidance?: string[];
};

export type SerializedSpaceJoinSpec = {
  id: string;
  left: { identifier: string; alias?: string };
  right: { identifier: string; alias?: string };
  sql: string[];
  comment?: string[];
  instruction?: string[];
};

export type SerializedSpaceSnippet = {
  id: string;
  sql: string[];
  display_name?: string;
  alias?: string;
  synonyms?: string[];
  comment?: string[];
  instruction?: string[];
};

export type SerializedSpace = {
  version?: number;
  config?: {
    sample_questions?: Array<{ id: string; question: string[] }>;
  };
  data_sources?: {
    tables?: SerializedSpaceTable[];
    metric_views?: SerializedSpaceTable[];
  };
  instructions?: {
    text_instructions?: SerializedSpaceTextInstruction[];
    example_question_sqls?: SerializedSpaceExampleQuerySql[];
    sql_functions?: Array<{ id: string; identifier: string }>;
    join_specs?: SerializedSpaceJoinSpec[];
    sql_snippets?: {
      filters?: SerializedSpaceSnippet[];
      expressions?: SerializedSpaceSnippet[];
      measures?: SerializedSpaceSnippet[];
    };
  };
  benchmarks?: {
    questions?: Array<{
      id: string;
      question: string[];
      answer?: Array<{ format: string; content: string[] }>;
    }>;
  };
};

export type GenieMessageStatus =
  | "SUBMITTED"
  | "IN_PROGRESS"
  | "FETCHING_METADATA"
  | "ASKING_AI"
  | "PENDING_WAREHOUSE"
  | "EXECUTING_QUERY"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export type GenieThought = {
  thought_type?: string;
  content?: string;
};

export type GenieSuggestedQuestionsBlock = {
  questions?: Array<{ id?: string; content?: string } | string>;
};

export type GenieAttachment = {
  attachment_id?: string;
  /** Plain text response from Genie (clarification requests / chat answers). */
  text?: { content?: string };
  query?: {
    query?: string;
    /** Natural-language description Genie generates alongside the SQL. */
    description?: string;
    statement_id?: string;
    /** Reasoning trace: typed steps (THOUGHT_TYPE_DESCRIPTION, _DATA_SOURCING, _STEPS, …). */
    thoughts?: GenieThought[];
    /** Presence indicates the answer used a certified Q→SQL pair. */
    parameters?: Record<string, unknown>;
    query_attachments?: Record<string, unknown>;
    query_result_metadata?: { row_count?: number };
  };
  /** Some attachments carry suggested follow-ups instead of a query. */
  suggested_questions?: GenieSuggestedQuestionsBlock;
};

export type GenieMessage = {
  id: string;
  conversation_id: string;
  space_id: string;
  status: GenieMessageStatus;
  content?: string;
  attachments?: GenieAttachment[];
  error?: { error_code?: string; message?: string } | null;
  query_result?: unknown;
  created_timestamp?: number;
  last_updated_timestamp?: number;
};

export type GenieConversation = {
  id: string;
  space_id: string;
  title?: string;
  created_timestamp?: number;
  last_updated_timestamp?: number;
};

export type GenieStartConversationResponse = {
  conversation: GenieConversation;
  message: GenieMessage;
};

export type GenieQueryResultRow = unknown[];
export type GenieQueryResult = {
  statement_response?: {
    manifest?: {
      schema?: { columns?: Array<{ name: string; type_text?: string; type_name?: string }> };
      total_row_count?: number;
      truncated?: boolean;
    };
    result?: { data_array?: GenieQueryResultRow[] };
  };
};

/* ── Endpoints ───────────────────────────────────────────────────── */

export function getSpace(spaceId: string, userToken: string | null = null) {
  return genieFetch<GenieSpaceMetadata>(
    `/api/2.0/genie/spaces/${encodeURIComponent(spaceId)}?include_serialized_space=true`,
    { method: "GET" },
    userToken,
  );
}

export function startConversation(
  spaceId: string,
  content: string,
  userToken: string | null = null,
) {
  return genieFetch<GenieStartConversationResponse>(
    `/api/2.0/genie/spaces/${encodeURIComponent(spaceId)}/start-conversation`,
    { method: "POST", body: JSON.stringify({ content }) },
    userToken,
  );
}

/** Add a follow-up message to an existing conversation. Returns the newly
 *  created message (status=SUBMITTED) which the client then polls until
 *  COMPLETED, just like the first turn. */
export function addMessage(
  spaceId: string,
  conversationId: string,
  content: string,
  userToken: string | null = null,
) {
  return genieFetch<GenieMessage>(
    `/api/2.0/genie/spaces/${encodeURIComponent(spaceId)}/conversations/${encodeURIComponent(
      conversationId,
    )}/messages`,
    { method: "POST", body: JSON.stringify({ content }) },
    userToken,
  );
}

export function getMessage(
  spaceId: string,
  conversationId: string,
  messageId: string,
  userToken: string | null = null,
) {
  return genieFetch<GenieMessage>(
    `/api/2.0/genie/spaces/${encodeURIComponent(spaceId)}/conversations/${encodeURIComponent(
      conversationId,
    )}/messages/${encodeURIComponent(messageId)}`,
    { method: "GET" },
    userToken,
  );
}

export function getAttachmentQueryResult(
  spaceId: string,
  conversationId: string,
  messageId: string,
  attachmentId: string,
  userToken: string | null = null,
) {
  return genieFetch<GenieQueryResult>(
    `/api/2.0/genie/spaces/${encodeURIComponent(spaceId)}/conversations/${encodeURIComponent(
      conversationId,
    )}/messages/${encodeURIComponent(messageId)}/attachments/${encodeURIComponent(
      attachmentId,
    )}/query-result`,
    { method: "GET" },
    userToken,
  );
}

/** Best-effort parse of the serialized_space JSON string. Returns null on
 *  parse failure or when the field isn't present. */
export function parseSerializedSpace(s: GenieSpaceMetadata): SerializedSpace | null {
  if (!s.serialized_space) return null;
  try {
    return JSON.parse(s.serialized_space) as SerializedSpace;
  } catch {
    return null;
  }
}
