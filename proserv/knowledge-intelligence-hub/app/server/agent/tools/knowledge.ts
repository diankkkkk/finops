/**
 * `search_knowledge` — semantic search over the firm's full document corpus
 * via Databricks Vector Search.
 *
 * Backed by the Delta-Sync index `…​.kb_index` (managed embeddings over the
 * meridian document corpus: engagement deliverables, case studies, proposals,
 * points of view, methods — and anything else synced into `kb_chunks`). This is
 * the tool that lets the agent "research across the knowledge base" over actual
 * document content, not just the Lakebase metadata tables.
 *
 * Query is a single REST POST (no polling), authenticated as the app service
 * principal (the SP holds SELECT on the index + USE on the VS endpoint).
 */
import { loggedTool as tool } from './logged-tool.js';
import * as mlflow from 'mlflow-tracing';
import { z } from 'zod';
import { appSpHeaders } from '../../lib/auth.js';
import type { DataToolContext, DataCallResult, ToolProgressEvent } from './types.js';

const COLUMNS = ['title', 'content', 'client_name', 'practice', 'industry', 'region', 'content_type'];

export async function searchKnowledge(
  ctx: DataToolContext,
  indexName: string,
  query: string,
  numResults = 6,
): Promise<DataCallResult> {
  function emit(ev: ToolProgressEvent) {
    try { ctx.onToolProgress?.(ev); } catch { /* never let progress fail the tool */ }
  }

  const headers = await appSpHeaders();
  headers.set('Content-Type', 'application/json');
  emit({ kind: 'mas_narration', text: `Searching the knowledge base: "${query.slice(0, 80)}"`, subAgent: 'knowledge' });

  const url = `${ctx.databricksHost}/api/2.0/vector-search/indexes/${indexName}/query`;
  const resp = await fetch(url, {
    method: 'POST',
    headers,
    signal: AbortSignal.timeout(60 * 1000),
    body: JSON.stringify({ query_text: query, columns: COLUMNS, num_results: numResults }),
  }).catch((e) => {
    console.error('[search_knowledge] request threw', (e as Error).message);
    return null;
  });

  if (!resp || !resp.ok) {
    const t = resp ? await resp.text().catch(() => '') : '(no response)';
    console.error('[search_knowledge] query failed', { status: resp?.status, body: t.slice(0, 500) });
    return { answer: `Knowledge-base search failed: ${resp?.status ?? 'network'} ${t.slice(0, 200)}`, trace_id: null };
  }

  const data = (await resp.json()) as {
    manifest?: { columns?: Array<{ name: string }> };
    result?: { data_array?: unknown[][] };
  };
  const cols = data.manifest?.columns?.map((c) => c.name) ?? [...COLUMNS, 'score'];
  const rows = data.result?.data_array ?? [];
  if (rows.length === 0) {
    return { answer: `No documents in the knowledge base matched "${query}".`, trace_id: null };
  }

  const col = (r: unknown[], name: string) => {
    const i = cols.indexOf(name);
    return i >= 0 ? String(r[i] ?? '') : '';
  };
  const parts = rows.map((r, i) => {
    const meta = [col(r, 'client_name') || '—', col(r, 'practice'), col(r, 'industry'), col(r, 'region'), col(r, 'content_type')]
      .filter(Boolean)
      .join(' · ');
    const content = col(r, 'content').replace(/\s+/g, ' ').slice(0, 900);
    return `[${i + 1}] ${col(r, 'title')}\n    ${meta}\n    ${content}`;
  });
  return {
    answer: `Top ${rows.length} knowledge-base matches for "${query}":\n\n${parts.join('\n\n')}`,
    trace_id: null,
  };
}

/** OpenAI Agents SDK tool wrapper. Closes over `ctx` + the index name. */
export function searchKnowledgeTool(ctx: DataToolContext, indexName: string) {
  return tool({
    name: 'search_knowledge',
    description:
      "Semantic search over the firm's full DOCUMENT knowledge base via Vector Search — engagement deliverables, case studies, proposals, points of view, methods, and uploaded documents. Use for ANY question about what work the firm has done (for a specific client, in an industry / practice / region), to find reusable material, frameworks, or precedents, or to ground an answer in actual document content. Returns the most relevant document excerpts with their title and classification. Prefer this over the analytics tools when the question is about documents/content rather than aggregate counts.",
    parameters: z.object({
      query: z
        .string()
        .describe(
          'A focused natural-language search query, e.g. "post-merger integration for consumer goods in EMEA" or "engagements for Caldera Therapeutics".',
        ),
    }),
    execute: async ({ query }) =>
      mlflow.withSpan(async () => searchKnowledge(ctx, indexName, query), {
        name: 'search_knowledge',
        spanType: mlflow.SpanType.TOOL,
        inputs: { query },
      }),
  });
}
