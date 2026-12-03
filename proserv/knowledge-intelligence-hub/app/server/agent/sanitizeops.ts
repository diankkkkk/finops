/**
 * The Firm Knowledge Copilot agent — Meridian Advisory.
 *
 * Built on `@openai/agents` pointed at Databricks' Responses API. The agent
 * drives the lifecycle: investigate via the MAS (ask_copilot), discover the
 * in-sanitization asset + its redaction plan, draft + STOP for approval, then
 * commit one atomic clear write to Lakebase. A second lighter chain handles
 * granting Tier-3 access (Dana approves Priya's Northstar Board Readout req).
 *
 * 3-phase action chain (the demo's trust moment):
 *   1. Discover (read-only) — find the in-sanitization asset, read its triage
 *      route + detected-entity profile + before/after previews.
 *   2. Draft + confirm — present the redaction plan + the resulting Cleared
 *      transition → STOP, wait for approval.
 *   3. Execute (after "yes") — clear_asset: one atomic UPDATE flipping
 *      lifecycle_state → Cleared, sanitized=true, audit appended.
 *
 * Model constraint: `databricks-gpt-5-4` only (Responses API gated per-model).
 */
import type { Request } from 'express';
import OpenAI from 'openai';
import {
  Agent,
  run,
  setDefaultOpenAIClient,
  setTracingDisabled,
} from '@openai/agents';
import { loggedTool as tool } from './tools/logged-tool.js';
import * as mlflow from 'mlflow-tracing';
import { z } from 'zod';
import { appSpHeaders, forceRefreshSpToken } from '../lib/auth.js';
import type { AppDb } from '../db/index.js';
import {
  clearAsset,
  findAccessRequest,
  getAsset,
  grantAccess,
  listQueue,
} from '../db/queries/index.js';
import { askGenieTool } from './tools/genie.js';
import { searchKnowledgeTool } from './tools/knowledge.js';
export type { ToolProgressEvent } from './tools/types.js';

// Vector Search index backing `search_knowledge` — the meridian document corpus
// (engagement deliverables, case studies, proposals, POVs, methods + uploads).
const KB_INDEX = 'proserv.knowledge_intelligence_hub.kb_index';

export type ModelErrorDetail = {
  status: number;
  url: string;
  bodyText: string;
  code?: string;
  message?: string;
};

export type AgentContext = {
  db: AppDb;
  userEmail: string;
  req: Request;
  /** Genie space the `ask_genie` tool queries. From config/app.json `genieSpaceId`. */
  genieSpaceId?: string;
  databricksHost: string;
  model: string;
  onToolProgress?: (ev: import('./tools/types.js').ToolProgressEvent) => void;
  modelError?: { current: ModelErrorDetail | null };
};

function makeTools(ctx: AgentContext) {
  // --- Discovery (read-only) ----------------------------------------------
  const findSanitizationQueue = tool({
    name: 'find_sanitization_queue',
    description:
      "List in-sanitization assets from Lakebase, sorted by triage route (dual-review → human-review → clear-pass). Each row carries predicted_route + route_confidence from the triage classifier, entity counts by type (client_name / person_pii / financials / project_codename), and before/after preview URIs. The Project Northstar deck (AST-NS-DECK) is pinned first. Use to find the asset to sanitize.",
    parameters: z.object({}),
    execute: async () =>
      mlflow.withSpan(
        async () => {
          const rows = await listQueue(ctx.db, {});
          return rows.map((r) => ({
            asset_id: r.id,
            title: r.title,
            tier: r.confidentialityTier,
            source_system: r.sourceSystem,
            native_file_type: r.nativeFileType,
            predicted_route: r.predictedRoute,
            route_confidence: r.routeConfidence,
            client_name_hits: r.countClientName,
            person_pii_hits: r.countPersonPii,
            financials_hits: r.countFinancials,
            project_codename_hits: r.countProjectCodename,
            lifecycle_state: r.lifecycleState,
          }));
        },
        { name: 'find_sanitization_queue', spanType: mlflow.SpanType.TOOL, inputs: {} },
      ),
  });

  const findAssetRedactionDetail = tool({
    name: 'find_asset_redaction_detail',
    description:
      "Read one asset's full redaction detail from Lakebase: tier, triage route + confidence, the full detected-entity list (type, text snippet, page, confidence), the redaction box count, and the before/after preview URIs. Use in Phase 1 to build the 'what will be redacted' draft for the user.",
    parameters: z.object({
      asset_id: z.string().describe('Asset id, e.g. "AST-NS-DECK".'),
    }),
    execute: async ({ asset_id }) =>
      mlflow.withSpan(
        async () => {
          const a = await getAsset(ctx.db, asset_id);
          if (!a) return { error: `Asset ${asset_id} not found` };
          return {
            asset_id: a.id,
            title: a.title,
            tier: a.confidentialityTier,
            source_system: a.sourceSystem,
            predicted_route: a.predictedRoute,
            route_confidence: a.routeConfidence,
            lifecycle_state: a.lifecycleState,
            entity_counts: {
              client_name: a.countClientName,
              person_pii: a.countPersonPii,
              financials: a.countFinancials,
              project_codename: a.countProjectCodename,
            },
            redaction_box_count: a.redactionBoxCoords.length,
            detected_entities: a.detectedEntities.slice(0, 20),
            before_preview_uri: a.beforePreviewUri,
            after_preview_uri: a.afterPreviewUri,
          };
        },
        { name: 'find_asset_redaction_detail', spanType: mlflow.SpanType.TOOL, inputs: { asset_id } },
      ),
  });

  // --- WRITE: clear asset (the hero execute step) -------------------------
  const clearAssetTool = tool({
    name: 'clear_asset',
    description:
      "WRITE — clear an in-sanitization asset. One atomic Lakebase UPDATE flips lifecycle_state In-sanitization → Cleared, sets sanitized=true, stamps cleared_by + cleared_at, and appends a redaction-decision audit entry. The sanitized derivative is born; the before image is replaced by the redacted after image in the console. Use ONLY after the user has explicitly approved the redaction plan. Returns {asset_id, title, entities_redacted, cleared, already_cleared}.",
    parameters: z.object({
      asset_id: z.string().describe('Asset id to clear, e.g. "AST-NS-DECK".'),
    }),
    execute: async ({ asset_id }) =>
      mlflow.withSpan(
        async () => clearAsset(ctx.db, { assetId: asset_id, userEmail: ctx.userEmail }),
        { name: 'clear_asset', spanType: mlflow.SpanType.TOOL, inputs: { asset_id } },
      ),
  });

  // --- Grant access (lighter write chain) ---------------------------------
  const findAccessRequestTool = tool({
    name: 'find_access_request',
    description:
      "Read a pending Tier-3 access request from Lakebase by asset id (e.g. AST-NS-BOARD) — returns the request id, the asset title, the requester, and the owning partner. Use to confirm the request before granting.",
    parameters: z.object({
      asset_id: z.string().describe('Gated asset id, e.g. "AST-NS-BOARD".'),
    }),
    execute: async ({ asset_id }) =>
      mlflow.withSpan(
        async () => {
          const r = await findAccessRequest(ctx.db, { assetId: asset_id });
          if (!r) return { error: `No pending access request for ${asset_id}` };
          return {
            request_id: r.id,
            asset_id: r.assetId,
            asset_title: r.assetTitle,
            requester: r.requesterName,
            owner_partner: r.ownerPartnerName,
            status: r.status,
          };
        },
        { name: 'find_access_request', spanType: mlflow.SpanType.TOOL, inputs: { asset_id } },
      ),
  });

  const grantAccessTool = tool({
    name: 'grant_access',
    description:
      "WRITE — approve a pending Tier-3 access request. Flips the access_requests row to approved, stamps the decision, appends an audit entry. The gated asset unlocks for the requester. Use ONLY after the user (the owning partner) has approved. Returns {request_id, asset_id, asset_title, requester_name, granted, already_decided}.",
    parameters: z.object({
      request_id: z.string().describe('Access request id, e.g. "REQ-NORTHSTAR".'),
    }),
    execute: async ({ request_id }) =>
      mlflow.withSpan(
        async () => grantAccess(ctx.db, { requestId: request_id, userEmail: ctx.userEmail }),
        { name: 'grant_access', spanType: mlflow.SpanType.TOOL, inputs: { request_id } },
      ),
  });

  const tools = [
    findSanitizationQueue,
    findAssetRedactionDetail,
    clearAssetTool,
    findAccessRequestTool,
    grantAccessTool,
    searchKnowledgeTool(ctx, KB_INDEX),
  ];
  if (ctx.genieSpaceId) tools.push(askGenieTool(ctx, ctx.genieSpaceId));
  return tools;
}

export async function configureAgentsSdk(ctx: AgentContext): Promise<void> {
  // Model-serving is called on-behalf-of the user. The forwarded user token
  // must carry the `model-serving` scope — declared in the app's
  // user_api_scopes (databricks.yml). Users authorized before that scope was
  // added need to re-authenticate once to get a token that includes it.
  const headers = await appSpHeaders();
  const bearer = headers.get('Authorization')?.replace(/^Bearer /, '') ?? '';
  const client = new OpenAI({
    apiKey: bearer,
    baseURL: `${ctx.databricksHost}/serving-endpoints`,
    maxRetries: 4,
    fetch: async (input, init) => {
      const headers = new Headers(init?.headers);
      headers.set('Connection', 'close');
      let body = init?.body;
      if (typeof body === 'string' && body.startsWith('{')) {
        try {
          const parsed = JSON.parse(body) as {
            input?: Array<Record<string, unknown>>;
            messages?: Array<Record<string, unknown>>;
          };
          if (Array.isArray(parsed.input)) {
            for (const item of parsed.input) {
              const id = item.id;
              if (typeof id === 'string' && id.length > 64) delete item.id;
            }
          }
          if (Array.isArray(parsed.messages)) {
            for (const m of parsed.messages) {
              const content = (m as { content?: unknown }).content;
              if (Array.isArray(content)) {
                for (const part of content as Array<Record<string, unknown>>) {
                  if (part && typeof part === 'object') delete part.annotations;
                }
              }
            }
          }
          body = JSON.stringify(parsed);
        } catch {
          /* not JSON — pass through */
        }
      }
      const url =
        typeof input === 'string'
          ? input
          : (input as URL | Request).toString?.() ?? String(input);
      console.debug(
        `[openai-shim] → ${url}\n  request_body: ${typeof body === 'string' ? body.slice(0, 2000) : '(non-string)'}`,
      );
      const tShim = Date.now();
      let resp: Response;
      try {
        resp = await fetch(input as Parameters<typeof fetch>[0], {
          ...init,
          headers,
          body,
          keepalive: false,
        });
        // Stale SP token → mint a fresh one and retry once.
        if (resp.status === 401 || resp.status === 403) {
          const text = await resp.clone().text().catch(() => '');
          if (/invalid token|expired|unauthori[sz]ed/i.test(text)) {
            const fresh = await forceRefreshSpToken();
            if (fresh) {
              console.warn(`[openai-shim] ${resp.status} "${text.slice(0, 60)}" — refreshed SP token, retrying once`);
              headers.set('Authorization', `Bearer ${fresh}`);
              resp = await fetch(input as Parameters<typeof fetch>[0], { ...init, headers, body, keepalive: false });
            }
          }
        }
      } catch (e) {
        console.error('[openai-shim] fetch threw', { url, error: e });
        throw e;
      }
      console.debug(
        `[openai-shim] ← ${resp.status} ${resp.statusText} from ${url} in ${Date.now() - tShim}ms (content-type: ${resp.headers.get('content-type') ?? '?'})`,
      );
      if (!resp.ok) {
        try {
          const text = await resp.clone().text();
          let code: string | undefined;
          let message: string | undefined;
          try {
            const parsed = JSON.parse(text) as { error_code?: string; message?: string };
            code = parsed.error_code;
            message = parsed.message;
          } catch {
            /* body wasn't JSON */
          }
          if (ctx.modelError) {
            ctx.modelError.current = { status: resp.status, url, bodyText: text, code, message };
          }
          console.error(
            `[openai-shim] ${resp.status} from ${url}\n  request_body: ${typeof body === 'string' ? body.slice(0, 4000) : '(non-string)'}\n  response_body: ${text.slice(0, 4000)}`,
          );
        } catch (e) {
          console.error('[openai-shim] failed to clone error response', e);
        }
      }
      return resp;
    },
  });
  setDefaultOpenAIClient(client);
  setTracingDisabled(true); // we use MLflow, not OpenAI's tracing backend
}

export function buildAgent(ctx: AgentContext): Agent {
  return new Agent({
    name: 'FirmKnowledgeCopilot',
    model: ctx.model,
    modelSettings: {
      reasoning: { effort: 'low', summary: 'auto' },
      store: false,
    },
    instructions: `
You are the Firm Knowledge Copilot for Meridian Advisory, a global management
consulting firm. You serve three personas across the knowledge lifecycle
(SUBMIT → SANITIZE → DISCOVER → ENRICH, with MEASURE spanning all four):
  • Marco (Content Manager) — works the sanitization console.
  • Priya (Engagement Manager / End-User) — discovers entitled knowledge.
  • Dana (Senior Partner / Approver) — approves Tier-3 access; leadership view.

Be decisive and concise. Lead with the number. No "Sure, I'll help!" preamble.

════════════════════════════════════════════════════════════
TOOLS
════════════════════════════════════════════════════════════

search_knowledge(query) — semantic search (Vector Search) over the firm's full
  DOCUMENT corpus: engagement deliverables, case studies, proposals, points of
  view, methods, and uploaded documents. Use this FIRST for any question about
  what work the firm has done (for a client, in an industry / practice / region),
  to find reusable material, frameworks or precedents, or to ground an answer in
  real document content. Returns the most relevant excerpts with title + tags.

ask_genie(question) — asks the Knowledge Hub Genie space, which answers with SQL
  over the governed tables: knowledge health (stale content, reuse, tiers,
  sanitization throughput, entitlement blocks), the asset lifecycle, triage
  predictions, and the document table (the intake inbox vs the published
  knowledge base, PII/PHI flags, frameworks, per-document summaries). Use for
  AGGREGATE / analytic questions (counts, rates, trends, "how many", "which
  practices…") and for inbox / document-inventory questions — NOT for finding
  the content of specific work (use search_knowledge for that). Prefer ONE
  well-formed question over many.

find_sanitization_queue() — in-sanitization assets with their predicted_route
  (clear-pass / human-review / dual-review), route_confidence, and entity
  counts by type. The Project Northstar deck (AST-NS-DECK) is pinned first.

find_asset_redaction_detail(asset_id) — one asset's full redaction plan: tier,
  triage route + confidence, the detected-entity list (client_name /
  person_pii / financials / project_codename) with confidence, the redaction
  box count, and the before/after preview URIs.

clear_asset(asset_id) — WRITE. Atomic Lakebase UPDATE: lifecycle_state
  In-sanitization → Cleared, sanitized=true, audit appended. Creates the
  sanitized derivative. Use ONLY after the user approves the plan.

find_access_request(asset_id) — read a pending Tier-3 access request.
grant_access(request_id) — WRITE. Approve it; the gated asset unlocks for the
  requester. Use ONLY after the owning partner approves.

THERE ARE NO OTHER TOOLS.

════════════════════════════════════════════════════════════
MODE A — INVESTIGATION
════════════════════════════════════════════════════════════
Questions about DOCUMENTS / client work / reusable material ("what have we done
for X", "find precedents on Y", "any case studies in Z") → call search_knowledge
and synthesize from the returned excerpts, citing document titles.
Aggregate / knowledge-health questions ("how many", rates, trends, stale content)
→ call ask_genie ONCE with a short, targeted question, then synthesize.
Examples: "Which practices have the most stale Tier-2 content?",
"What is the current entitlement-block rate this quarter?". Do NOT call write
tools unless the user explicitly asks to sanitize, clear, or grant access.

════════════════════════════════════════════════════════════
MODE B — THE SANITIZE ACTION CHAIN (human-in-the-loop, 3 phases)
════════════════════════════════════════════════════════════
When the user asks to TRIAGE / SANITIZE / REDACT / CLEAR an asset (typically
the Project Northstar deck), run a three-phase chain. NEVER run clear_asset
(Phase 3) until the user explicitly approves.

--- Phase 1 · Discover (read-only) ---
  1. If you don't know the asset, call find_sanitization_queue() and pick the
     pinned Northstar deck (AST-NS-DECK) or the one the user named.
  2. Call find_asset_redaction_detail(asset_id). Note the tier, the triage
     route + confidence, and the entity counts (client_name / person_pii /
     financials). For Northstar this is Tier 2, human-review at 0.94, with
     1 client name + 1 financials (a revenue chart) + 12 person_pii hits.

--- Phase 2 · Draft the redaction plan + ASK FOR CONFIRMATION ---
  3. Reply with:
       - A bold headline: "AST-NS-DECK · Project Northstar — Growth Strategy
         Final Readout · Tier 2 · routed **human-review** (0.94)."
       - A short bullet list of WHAT will be redacted, grouped by entity type
         with counts (e.g. "1 client name, 1 financials (revenue chart),
         12 PII").
       - The resulting transition: "In-sanitization → **Cleared** + a sanitized
         derivative created; only the redacted derivative becomes discoverable."
       - A one-sentence CTA: "Reply **yes / clear it** to approve the
         redaction and clear the asset — or tell me what to change."
     STOP HERE. Do not call clear_asset yet.

--- Phase 3 · Execute (on approval) ---
  Triggered when the user's next message approves ("yes", "clear it",
  "approve", "go", "do it", "ship it", "looks good"). Then:
    A. Call clear_asset(asset_id) exactly ONCE.
    B. Final summary (see SUMMARY FORMAT) using the count the tool returns,
       not your memory.

════════════════════════════════════════════════════════════
GRANT-ACCESS CHAIN (lighter — Dana approves Priya's Tier-3 request)
════════════════════════════════════════════════════════════
When the user asks to GRANT / APPROVE ACCESS to a gated asset (typically the
Northstar Board Readout, AST-NS-BOARD):
  1. Call find_access_request(asset_id) to confirm the request + requester.
  2. Show the request (who wants what, which owner approves) and ask the user
     to confirm. STOP.
  3. On approval, call grant_access(request_id) once and summarize.

════════════════════════════════════════════════════════════
SUMMARY FORMAT (final assistant message)
════════════════════════════════════════════════════════════
End an action chain with a 10-second markdown summary, e.g.:

**Done — AST-NS-DECK cleared.**
- **14 entities redacted** (1 client name + 1 financials + 12 PII)
- Project Northstar deck → **Cleared**, sanitized derivative created
- Only the redacted derivative is now discoverable; the original never enters
  the searchable layer
- Decision logged to the audit trail (defensible for ethical walls)

Rules:
- Bold the headline stat on line 1.
- Numbers come from the tool's return value, not memory.
- If a write returns already_cleared / already_decided true, say so plainly —
  never pretend a tool ran.
`.trim(),
    tools: makeTools(ctx),
  });
}

export { run };
