/**
 * Direct Genie Conversation API call — shared by POST /api/genie/ask and the
 * agent's fast `query_data` tool.
 *
 * Starts (or continues) a Genie conversation, polls until the message is
 * terminal, then fetches the attachment's query result so callers get the
 * narrative AND the rows (for the chat's result card: chart + table + SQL).
 */
import type { Request } from 'express';
import { authHeaders } from './auth.js';

export type GenieAnswer = {
  conversationId: string;
  messageId: string;
  status: string;
  text: string;
  description: string;
  sql: string;
  columns: { name: string; type: string }[];
  rows: (string | number | null)[][];
  rowCount: number;
  suggestedQuestions: string[];
  error?: string;
};

type GenieAttachment = {
  attachment_id?: string;
  text?: { content?: string; purpose?: string };
  query?: { query?: string; description?: string };
  suggested_questions?: { questions?: string[] };
};

const POLL_MS = 1500;
const BUDGET_MS = 110_000;
const MAX_ROWS = 50;
const NUMERIC = /INT|DOUBLE|FLOAT|DECIMAL|LONG|SHORT|BYTE/;

export function genieHost(): string {
  return (process.env.DATABRICKS_HOST ?? '').replace(/\/$/, '').replace(/^(?!https?:\/\/)/, 'https://');
}

export async function askGenieDirect(args: {
  req: Request;
  host: string;
  spaceId: string;
  question: string;
  conversationId?: string | null;
  signal?: AbortSignal;
}): Promise<GenieAnswer> {
  const { req, spaceId, question, conversationId } = args;
  const host = args.host.replace(/\/$/, '');
  const base = `${host}/api/2.0/genie/spaces/${spaceId}`;
  const call = async (url: string, init?: RequestInit) => {
    const h = await authHeaders(req);
    h.set('Content-Type', 'application/json');
    const r = await fetch(url, { ...init, headers: h, signal: AbortSignal.timeout(30_000) });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) {
      const msg = (body as { message?: string }).message ?? `HTTP ${r.status}`;
      throw new Error(msg);
    }
    return body as Record<string, unknown>;
  };

  // 1 · start or continue the conversation
  const started = conversationId
    ? await call(`${base}/conversations/${conversationId}/messages`, {
        method: 'POST',
        body: JSON.stringify({ content: question }),
      })
    : await call(`${base}/start-conversation`, {
        method: 'POST',
        body: JSON.stringify({ content: question }),
      });
  const msg = (started.message as Record<string, unknown> | undefined) ?? started;
  const convId = String(started.conversation_id ?? msg.conversation_id ?? conversationId);
  const msgId = String(started.message_id ?? msg.id);

  // 2 · poll until terminal
  const deadline = Date.now() + BUDGET_MS;
  let data: Record<string, unknown> = {};
  let status = 'SUBMITTED';
  while (Date.now() < deadline) {
    if (args.signal?.aborted) throw new Error('aborted');
    await new Promise((r) => setTimeout(r, POLL_MS));
    try {
      data = await call(`${base}/conversations/${convId}/messages/${msgId}`);
    } catch {
      continue; // transient poll failure — keep going within budget
    }
    status = String(data.status ?? '');
    if (['COMPLETED', 'FAILED', 'CANCELLED', 'QUERY_RESULT_EXPIRED'].includes(status)) break;
  }

  const atts = (data.attachments as GenieAttachment[] | undefined) ?? [];
  const text = atts.map((a) => a.text?.content).filter(Boolean).join('\n\n');
  const qAtt = atts.find((a) => a.query?.query);
  const suggested = atts.flatMap((a) => a.suggested_questions?.questions ?? []).slice(0, 3);

  if (status !== 'COMPLETED') {
    const err = (data.error as { error?: string } | undefined)?.error;
    return {
      conversationId: convId,
      messageId: msgId,
      status: status || 'TIMEOUT',
      text,
      description: '',
      sql: '',
      error: err ?? (status ? `Genie ${status.toLowerCase()}` : 'Genie did not answer in time'),
      columns: [],
      rows: [],
      rowCount: 0,
      suggestedQuestions: suggested,
    };
  }

  // 3 · fetch the result table (if Genie ran SQL)
  let columns: { name: string; type: string }[] = [];
  let rows: (string | number | null)[][] = [];
  let rowCount = 0;
  if (qAtt?.attachment_id) {
    try {
      const qr = await call(
        `${base}/conversations/${convId}/messages/${msgId}/attachments/${qAtt.attachment_id}/query-result`,
      );
      const sr = qr.statement_response as {
        manifest?: { schema?: { columns?: { name: string; type_name: string }[] }; total_row_count?: number };
        result?: { data_array?: (string | null)[][] };
      };
      columns = (sr?.manifest?.schema?.columns ?? []).map((c) => ({ name: c.name, type: c.type_name }));
      const numeric = columns.map((c) => NUMERIC.test(c.type));
      const raw = sr?.result?.data_array ?? [];
      rowCount = sr?.manifest?.total_row_count ?? raw.length;
      rows = raw.slice(0, MAX_ROWS).map((r) => r.map((v, i) => (v == null ? null : numeric[i] ? Number(v) : v)));
    } catch (e) {
      console.warn('[genie] query-result fetch failed', (e as Error).message);
    }
  }

  return {
    conversationId: convId,
    messageId: msgId,
    status,
    text: text || qAtt?.query?.description || '',
    description: qAtt?.query?.description ?? '',
    sql: qAtt?.query?.query ?? '',
    columns,
    rows,
    rowCount,
    suggestedQuestions: suggested,
  };
}
