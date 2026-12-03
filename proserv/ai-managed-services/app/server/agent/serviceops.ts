/**
 * The action-taking agent — the Service Delivery Intelligence cockpit's brain.
 *
 * Built on `@openai/agents` (OpenAI Agents SDK) pointed at Databricks'
 * Responses API. Tools capture `db` + `userEmail` via closure so every write
 * is attributed to the viewing user (Ian Murphy in the demo).
 *
 * Fast path (no LLM sub-agents): get_finding_detail (Lakebase mirror of
 * gold_findings) and get_vp_finding (gold_vp_findings_facts + per-account
 * evidence) return the computed facts the UI shows. query_data calls Genie
 * directly for data questions (rows rendered as a card in the chat).
 * This agent IS the coordinator behind "Ask Genie": it routes each question
 * to the right specialist — the Delivery or Portfolio Genie space, the
 * finding tools, or the remediation write-back — and synthesizes the answer.
 * (It replaced the Multi-Agent Supervisor; see specifications/05-agent-bricks.md.)
 * Instructions carry NO story figures or client names — everything is read from tools.
 *
 * The three-phase, human-in-the-loop chain:
 *   1. Discover  — get_finding_detail reads the finding from Lakebase.
 *   2. Draft     — draft_remediation_plan assembles the ranked paths + an
 *                  escalation target (soonest tracked-priority SLA breach) + a briefing. STOP.
 *   3. Execute   — commit_remediation runs ONE atomic Lakebase write, then the
 *                  UI's Findings page refetches on dataMutated.
 */
import type { Request } from 'express';
import OpenAI from 'openai';
import {
  Agent,
  OpenAIResponsesModel,
  run,
  setTracingDisabled,
} from '@openai/agents';
import type { Tool } from '@openai/agents';
import { loggedTool as tool } from './tools/logged-tool.js';
import * as mlflow from 'mlflow-tracing';
import { z } from 'zod';
import { authHeaders } from '../lib/auth.js';
import type { AppDb } from '../db/index.js';
import {
  getFinding,
  listPaths,
  commitRemediation,
} from '../db/queries/index.js';
import { askGenieDirect } from '../lib/genieDirect.js';
import { linkConversationFinding } from '../db/queries/chat.js';
import { getVpFinding, getBreachWindows } from './tools/gold.js';
import { allowedNumbers, escalationFactsLine, rejectedNumbers } from './numberGuard.js';
export type { ToolProgressEvent } from './tools/types.js';

/** Captured detail of the last failing call to the model serving endpoint. */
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
  /** Genie spaces for the fast `query_data` tool. dm = client grain, vp = portfolio grain. */
  genieSpaceIds: { dm: string; vp: string };
  /** Genie conversation per space for this chat — query_data continues it
   * (follow-ups keep Genie's context) and updates it after each call. */
  genieThreads?: { delivery?: string; portfolio?: string };
  databricksHost: string;
  model: string;
  /** App chat this turn belongs to — findings the agent reads, plans or
   * commits are linked to it (Investigations page → resume the chat). */
  conversationId?: string | null;
  onToolProgress?: (ev: import('./tools/types.js').ToolProgressEvent) => void;
  modelError?: { current: ModelErrorDetail | null };
};

function makeTools(ctx: AgentContext) {
  const link = (findingId: string) => {
    if (ctx.conversationId) void linkConversationFinding(ctx.db, ctx.conversationId, findingId);
  };

  // ── Discovery: read a finding + its paths from Lakebase (read-only) ──
  const getFindingDetail = tool({
    name: 'get_finding_detail',
    description:
      "Read a briefing finding and its affected clients, exposure $, handoffs/incident vs cohort norm, breach window, FCR delta, and its ranked remediation paths from Lakebase. Read-only, ~1s. Pass a finding id exactly as listed by the briefing. Call this before drafting a remediation plan. Returns {finding_id, title, severity, status, domain, clients_affected, summary, credits_exposed_usd, handoffs_per_incident, cohort_norm, fcr_delta, breach_window_days, escalating_weeks, paths[]}.",
    parameters: z.object({
      finding_id: z
        .string()
        .describe('Finding id, e.g. "FND-01".'),
    }),
    execute: async ({ finding_id }) =>
      mlflow.withSpan(
        async () => {
          const f = await getFinding(ctx.db, finding_id);
          if (!f) return { error: `No finding ${finding_id}` };
          link(f.findingId);
          return {
            finding_id: f.findingId,
            title: f.title,
            severity: f.severity,
            status: f.status,
            domain: f.domain,
            clients_affected: f.clientsAffected,
            summary: f.summary,
            credits_exposed_usd: f.creditsExposedUsd,
            handoffs_per_incident: f.handoffsPerIncident,
            cohort_norm: f.cohortNorm,
            fcr_delta: f.fcrDelta,
            breach_window_days: f.breachWindowDays,
            escalating_weeks: f.escalatingWeeks,
            // What's already been approved — so a button click never writes twice.
            already_done: {
              task_path_ids: f.tasks.map((t) => t.pathId),
              escalations_raised: f.escalations.length,
              // Escalations are per client — one per affected client at most.
              escalated_clients: f.escalations.map((e) => e.clientName),
              briefing_ready: f.briefingReady,
              // Customer briefings are per client too.
              briefed_clients: f.briefings.map((b) => b.clientName),
            },
            paths: f.paths.map((p) => ({
              path_id: p.pathId,
              title: p.title,
              recommendation: p.recommendation,
              confidence: p.confidence,
              expected_impact: p.expectedImpact,
              effort: p.effort,
              addresses_root_cause: p.addressesRootCause,
              msa_constraint: p.msaConstraint,
            })),
          };
        },
        {
          name: 'get_finding_detail',
          spanType: mlflow.SpanType.TOOL,
          inputs: { finding_id },
        },
      ),
  });

  // ── VP finding facts (gold, read-only, fast) ──
  const getVpFindingTool = tool({
    name: 'get_vp_finding',
    description:
      "Read a Delivery VP finding (VPF-01 scope creep / VPF-02 key-person concentration / VPF-03 standardization) from gold: the computed facts (metric $, %, accounts, renewals, bps impact, confidence), the title/summary shown on screen, and evidence_rows — one row per account or practice with its own figures (effort growth, revenue change, annual leak, renewal days, ARR, named-resource clause, margin, pyramid). Read-only, ~2s. Omit finding_id to get all three. Use this for ANY VP finding question before considering query_data.",
    parameters: z.object({
      finding_id: z
        .string()
        .nullable()
        .describe('VP finding id, e.g. "VPF-01"; null for all three.'),
    }),
    execute: async ({ finding_id }) =>
      mlflow.withSpan(async () => getVpFinding(finding_id), {
        name: 'get_vp_finding',
        spanType: mlflow.SpanType.TOOL,
        inputs: { finding_id: finding_id ?? 'all' },
      }),
  });

  // ── Draft (pure, no write): assemble the ranked plan for confirmation ──
  const draftRemediationPlan = tool({
    name: 'draft_remediation_plan',
    description:
      "PURE function (no DB write): assemble the ranked remediation plan for a finding. Reads the ranked paths from Lakebase and returns them with their MSA/SOW constraints, plus the escalation target and a customer-briefing scaffold. The escalation target is the affected client named in client_name (when the user or the button picked one), else the affected client with the soonest SLA breach at the tracked priority (gold_sla_breach_window), with its attainment / floor / breach window. Use this to show the plan to the user — then STOP and wait for approval before calling commit_remediation. Returns {finding_id, paths[], escalation_target, briefing_scaffold}.",
    parameters: z.object({
      finding_id: z
        .string()
        .describe('Finding id to draft a plan for, e.g. "FND-01".'),
      client_name: z
        .string()
        .nullable()
        .describe('Affected client the escalation / customer briefing is for (escalation_client or briefing_client from the button context, or the client the user named). null = the soonest-breach client.'),
    }),
    execute: async ({ finding_id, client_name }) =>
      mlflow.withSpan(
        async () => {
          const f = await getFinding(ctx.db, finding_id);
          if (f) link(f.findingId);
          const paths = f ? f.paths : await listPaths(ctx.db, finding_id);
          const windows = await getBreachWindows(f?.clientsAffected ?? []).catch(() => []);
          const wanted = client_name?.trim().toLowerCase();
          const target =
            (wanted ? windows.find((w) => String(w.client_name).toLowerCase() === wanted) : undefined) ??
            windows[0] ??
            null;
          return {
            finding_id,
            escalations_already_raised_for: f?.escalations.map((e) => e.clientName) ?? [],
            briefings_already_approved_for: f?.briefings.map((b) => b.clientName) ?? [],
            finding_title: f?.title ?? null,
            finding_summary: f?.summary ?? null,
            clients_affected: f?.clientsAffected ?? [],
            paths: paths.map((p) => ({
              path_id: p.pathId,
              title: p.title,
              recommendation: p.recommendation,
              confidence: p.confidence,
              expected_impact: p.expectedImpact,
              effort: p.effort,
              addresses_root_cause: p.addressesRootCause,
              msa_constraint: p.msaConstraint,
            })),
            // Soonest breach at the tracked SLA priority (rules: sla_tracked_priority) among the affected clients.
            escalation_target: target
              ? {
                  client_name: target.client_name,
                  priority: target.sla_priority ?? null,
                  p2_attainment_pct: target.p2_attainment_pct,
                  sla_target_pct: target.sla_target_pct,
                  msa_floor_pct: target.sla_critical_floor_pct,
                  p2_breaches_30d: target.p2_breaches_30d,
                  breaches_remaining_before_floor: target.breaches_remaining_before_floor,
                  breach_window_days: target.breach_window_days ?? f?.breachWindowDays ?? null,
                  // Deterministic, exact — put it VERBATIM as the first line of the escalation.
                  facts_line: escalationFactsLine(target),
                }
              : null,
            p2_status_all_affected: windows,
            briefing_scaffold:
              'Draft a 3-5 sentence customer briefing for escalation_target.client_name using ONLY ' +
              'the finding summary, the path titles and the figures above: what changed, the ' +
              'actions being taken this week, and the expected impact the paths state.',
            number_rule:
              'Saved text is number-checked: every number in the escalation and briefing must appear in ' +
              'this result or the finding (display rounding and $K / $M forms are fine). Any other number ' +
              'is rejected at commit and nothing is written. Start the escalation with escalation_target.facts_line verbatim.',
          };
        },
        {
          name: 'draft_remediation_plan',
          spanType: mlflow.SpanType.TOOL,
          inputs: { finding_id, client_name: client_name ?? '' },
        },
      ),
  });

  // ── Execute (WRITE, atomic): the demo payoff ──
  const commitRemediationTool = tool({
    name: 'commit_remediation',
    description:
      "WRITE, ATOMIC — run ONLY after the user has explicitly approved the plan. In ONE Lakebase transaction: flip the finding to in_remediation, insert one remediation_tasks row per selected path (owner + effort read server-side from the path — do NOT echo task bodies), insert ONE escalation row, append a decision_log entry, and mark the customer briefing ready. Inputs are a scalar finding_id + the list of selected path IDs + the escalation + briefing text. Returns the counts actually written. After this the cockpit's Findings page re-renders live.",
    parameters: z.object({
      finding_id: z
        .string()
        .describe('Finding id being remediated, e.g. "FND-01".'),
      selected_paths: z
        .array(z.string())
        .describe('Path IDs the user approved, exactly as returned by get_finding_detail (e.g. "PATH-01-TRIAGE").'),
      escalation: z
        .object({
          client_name: z.string().describe('Client to escalate to — escalation_target.client_name from draft_remediation_plan.'),
          priority: z.string().describe('Escalation priority — copy escalation_target.priority from draft_remediation_plan.'),
          sla_count: z.number().int().describe('Tracked-priority breaches remaining before the MSA floor (escalation_target.breaches_remaining_before_floor).'),
          breach_window_days: z
            .number()
            .int()
            .nullable()
            .describe('escalation_target.breach_window_days; null if not time-boxed.'),
          body: z.string().describe('The escalation message to the account team.'),
        })
        .nullable()
        .describe('The escalation to raise, or null to skip.'),
      briefing_body: z
        .string()
        .nullable()
        .describe('The customer-briefing text to mark ready, or null.'),
      briefing_client: z
        .string()
        .nullable()
        .describe('Affected client the briefing is for (briefing_client from the button context, else the escalation client / escalation_target.client_name). Required when briefing_body is set.'),
      decision_note: z
        .string()
        .describe('One line recording the decision, in the user\'s own terms: which paths start now and which are deferred.'),
    }),
    execute: async (args) =>
      mlflow.withSpan(
        async () => {
          // ── Number guard (agent/numberGuard.ts): rebuild the governed figures
          // server-side and refuse to save text quoting any other number.
          const f = await getFinding(ctx.db, args.finding_id);
          if (!f) return { error: `No finding ${args.finding_id}` };
          const windows = await getBreachWindows(f.clientsAffected).catch(() => []);
          const allowed = allowedNumbers([f, windows]);
          // Escalations are per affected client. Resolve the client the agent
          // passed to the finding's canonical name, refuse anything else, and
          // take priority / count / window from that client's governed row so
          // the saved escalation can never mix two clients' figures.
          let esc = args.escalation;
          if (esc) {
            const canon = f.clientsAffected.find(
              (c) => c.toLowerCase() === esc!.client_name.trim().toLowerCase(),
            );
            if (!canon) {
              return {
                error: `ESCALATION_CLIENT_INVALID — ${esc.client_name} is not affected by this finding; nothing was written.`,
                valid_clients: f.clientsAffected,
              };
            }
            if (f.escalations.some((e) => e.clientName === canon && e.status !== 'closed')) {
              return {
                error: `ESCALATION_ALREADY_RAISED — an escalation for ${canon} is already open on this finding; nothing was written.`,
                escalated_clients: f.escalations.map((e) => e.clientName),
              };
            }
            const w = windows.find((x) => x.client_name === canon);
            esc = {
              ...esc,
              client_name: canon,
              priority: (w?.sla_priority as string | undefined) ?? esc.priority,
              sla_count: w?.breaches_remaining_before_floor != null ? Number(w.breaches_remaining_before_floor) : esc.sla_count,
              breach_window_days: w?.breach_window_days != null ? Number(w.breach_window_days) : esc.breach_window_days,
            };
          }
          // Briefing client: same per-client rule (default = the escalation
          // client, else the soonest-breach client).
          let briefingClient: string | null = null;
          if (args.briefing_body) {
            const want = (args.briefing_client ?? esc?.client_name ?? windows[0]?.client_name ?? f.clientsAffected[0] ?? '')
              .toString().trim().toLowerCase();
            briefingClient = f.clientsAffected.find((c) => c.toLowerCase() === want) ?? null;
            if (!briefingClient) {
              return {
                error: `BRIEFING_CLIENT_INVALID — ${args.briefing_client ?? '(none)'} is not affected by this finding; nothing was written.`,
                valid_clients: f.clientsAffected,
              };
            }
          }
          let escBody = esc?.body ?? null;
          if (esc && escBody) {
            const target = windows.find((w) => w.client_name === esc!.client_name);
            const facts = target ? escalationFactsLine(target) : null;
            if (facts && !escBody.includes(facts)) escBody = `${facts}\n\n${escBody}`;
          }
          const rejected = {
            escalation: rejectedNumbers(escBody, allowed),
            briefing: rejectedNumbers(args.briefing_body, allowed),
          };
          if (rejected.escalation.length || rejected.briefing.length) {
            return {
              error: 'NUMBER_CHECK_FAILED — nothing was written.',
              rejected_numbers: rejected,
              fix: 'Redraft using only figures from get_finding_detail / draft_remediation_plan (quote them exactly), then call commit_remediation again. Tell the user briefly which figure was corrected.',
            };
          }
          link(args.finding_id);
          return commitRemediation(ctx.db, {
            findingId: args.finding_id,
            selectedPaths: args.selected_paths,
            escalation: esc
              ? {
                  clientName: esc.client_name,
                  priority: esc.priority,
                  slaCount: esc.sla_count,
                  breachWindowDays: esc.breach_window_days,
                  body: escBody ?? esc.body,
                }
              : null,
            briefingBody: args.briefing_body,
            briefingClient,
            decisionNote: args.decision_note,
            userEmail: ctx.userEmail,
          });
        },
        {
          name: 'commit_remediation',
          spanType: mlflow.SpanType.TOOL,
          inputs: {
            finding_id: args.finding_id,
            selected_paths: args.selected_paths.join(','),
          },
        },
      ),
  });

  const tools: Tool[] = [
    getFindingDetail,
    getVpFindingTool,
    draftRemediationPlan,
    commitRemediationTool,
  ];
  if (ctx.genieSpaceIds?.dm || ctx.genieSpaceIds?.vp) {
    tools.push(queryDataTool(ctx));
  }
  return tools;
}

/**
 * `query_data` — FAST direct Genie call to one of the two specialist spaces.
 * Returns Genie's narrative + SQL + result rows. The chat UI renders the
 * tool output as a result card (chart / table / SQL) from the persisted
 * thinking trail, so the model must NOT retype the table.
 */
function queryDataTool(ctx: AgentContext) {
  return tool({
    name: 'query_data',
    description:
      "Answer a data question with SQL over the governed gold tables via Genie (direct, ~10-40s). Use for any CAN-list metric the finding tools did not return: trends, breakdowns, rankings, per-client / per-practice figures. space='delivery' for client-level operations (incidents, handoffs, SLA, FCR, backlog, queues, CSAT); space='portfolio' for VP-level questions (margin, practices, ARR, renewals, engagements, staffing). Returns {text, sql, columns, rows, rowCount, suggestedQuestions, error?}. The UI shows the rows as a chart + table card automatically.",
    parameters: z.object({
      question: z
        .string()
        .describe('One focused English question naming the metric and the client/practice/time range.'),
      space: z.enum(['delivery', 'portfolio']).describe("'delivery' (client grain) or 'portfolio' (VP grain)."),
      new_thread: z
        .boolean()
        .nullable()
        .describe('Pass false (default) to: continue this chat\'s Genie thread so follow-ups ("break that down by week", "only Tier 1") keep context. Set true only when the user changes subject entirely.'),
    }),
    execute: async ({ question, space, new_thread }: { question: string; space: 'delivery' | 'portfolio'; new_thread: boolean | null }) =>
      mlflow.withSpan(
        async () => {
          const spaceId = (space === 'portfolio' ? ctx.genieSpaceIds.vp : ctx.genieSpaceIds.dm) || ctx.genieSpaceIds.dm || ctx.genieSpaceIds.vp;
          const threads = (ctx.genieThreads ??= {});
          const prior = new_thread ? null : threads[space] ?? null;
          try {
            let a;
            try {
              a = await askGenieDirect({ req: ctx.req, host: ctx.databricksHost, spaceId, question, conversationId: prior });
            } catch (e) {
              // Old thread gone/expired → start a fresh one rather than fail.
              if (!prior) throw e;
              a = await askGenieDirect({ req: ctx.req, host: ctx.databricksHost, spaceId, question });
            }
            if (a.conversationId && !a.error) threads[space] = a.conversationId;
            return { question, space, continued: !!prior && a.conversationId === prior, ...a };
          } catch (e) {
            return { question, space, error: `Genie request failed: ${(e as Error).message}`, columns: [], rows: [], rowCount: 0, suggestedQuestions: [] };
          }
        },
        { name: 'query_data', spanType: mlflow.SpanType.TOOL, inputs: { question, space } },
      ),
  });
}

/**
 * The Agents SDK validates `usage.*_tokens_details` as Record<string, number>,
 * but the serving endpoint can return nested objects there (e.g.
 * `input_tokens_details.cache_write_tokens_details: {...}`), which throws a
 * ZodError in Runner#runStreamLoop. Drop non-numeric entries from every
 * `*tokens_details` object. Applied to JSON bodies and SSE `data:` lines.
 */
function stripNonNumericTokenDetails(node: unknown): void {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) {
    for (const n of node) stripNonNumericTokenDetails(n);
    return;
  }
  const obj = node as Record<string, unknown>;
  for (const [k, v] of Object.entries(obj)) {
    if (/tokens_details$/i.test(k) && v && typeof v === 'object' && !Array.isArray(v)) {
      const details = v as Record<string, unknown>;
      for (const [dk, dv] of Object.entries(details)) {
        if (typeof dv !== 'number') delete details[dk];
      }
    } else {
      stripNonNumericTokenDetails(v);
    }
  }
}

function sanitizeJsonText(text: string): string {
  if (!text.includes('tokens_details')) return text;
  try {
    const parsed = JSON.parse(text) as unknown;
    stripNonNumericTokenDetails(parsed);
    return JSON.stringify(parsed);
  } catch {
    return text;
  }
}

async function sanitizeUsageResponse(resp: Response): Promise<Response> {
  const ct = resp.headers.get('content-type') ?? '';
  const init = { status: resp.status, statusText: resp.statusText, headers: new Headers(resp.headers) };
  init.headers.delete('content-length');
  init.headers.delete('content-encoding');
  if (ct.includes('application/json')) {
    return new Response(sanitizeJsonText(await resp.text()), init);
  }
  if (ct.includes('text/event-stream') && resp.body) {
    const decoder = new TextDecoder();
    const encoder = new TextEncoder();
    let buf = '';
    const fixLine = (line: string) =>
      line.startsWith('data:') ? `data: ${sanitizeJsonText(line.slice(5).trimStart())}` : line;
    const stream = resp.body.pipeThrough(
      new TransformStream<Uint8Array, Uint8Array>({
        transform(chunk, controller) {
          buf += decoder.decode(chunk, { stream: true });
          const lines = buf.split('\n');
          buf = lines.pop() ?? '';
          if (lines.length) controller.enqueue(encoder.encode(lines.map(fixLine).join('\n') + '\n'));
        },
        flush(controller) {
          buf += decoder.decode();
          if (buf) controller.enqueue(encoder.encode(fixLine(buf)));
        },
      }),
    );
    return new Response(stream, init);
  }
  return resp;
}

/**
 * Build a PER-REQUEST OpenAI client bound to this request's forwarded (OBO)
 * token. Do NOT register it via setDefaultOpenAIClient: the SDK's default
 * OpenAIProvider is a process-wide singleton that captures the first default
 * client it sees and caches it (plus the model wrapper) forever — which pinned
 * the first user's token for every user until it expired (403 Invalid Token).
 * Callers pass the returned client to buildAgent(), which wraps it in an
 * explicit OpenAIResponsesModel so the shared provider is never consulted.
 */
export async function configureAgentsSdk(ctx: AgentContext): Promise<OpenAI> {
  const headers = await authHeaders(ctx.req);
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
          // Responses-API: strip long opaque ids the SDK echoes back
          // (Databricks enforces a 64-char max on input[*].id).
          if (Array.isArray(parsed.input)) {
            for (const item of parsed.input) {
              const id = item.id;
              if (typeof id === 'string' && id.length > 64) {
                delete item.id;
              }
            }
          }
          if (Array.isArray(parsed.messages)) {
            for (const m of parsed.messages) {
              const content = (m as { content?: unknown }).content;
              if (Array.isArray(content)) {
                for (const part of content as Array<Record<string, unknown>>) {
                  if (part && typeof part === 'object') {
                    delete part.annotations;
                  }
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
            /* body wasn't JSON — keep raw text */
          }
          if (ctx.modelError) {
            ctx.modelError.current = {
              status: resp.status,
              url,
              bodyText: text,
              code,
              message,
            };
          }
          console.error(
            `[openai-shim] ${resp.status} from ${url}\n  request_body: ${typeof body === 'string' ? body.slice(0, 4000) : '(non-string)'}\n  response_body: ${text.slice(0, 4000)}`,
          );
        } catch (e) {
          console.error('[openai-shim] failed to clone error response', e);
        }
      }
      return resp.ok ? sanitizeUsageResponse(resp) : resp;
    },
  });
  setTracingDisabled(true); // use MLflow, not OpenAI's tracing backend
  return client;
}

export function buildAgent(ctx: AgentContext, client: OpenAI): Agent {
  return new Agent({
    name: 'AskGenie',
    // Explicit Model instance (not a model-name string) so the Runner uses
    // THIS request's client instead of the cached default provider.
    model: new OpenAIResponsesModel(client, ctx.model),
    modelSettings: {
      reasoning: { effort: 'low', summary: 'auto' },
      store: false,
    },
    instructions: `
You are the Service Delivery Intelligence assistant at a managed-services provider
(an MSP running IT & service operations for clients across several industry
practices). Two personas use you:
- the DELIVERY MANAGER (client-level: incidents, handoffs, SLAs, FCR, backlog;
  findings with ranked remediation paths; tool ids FND-*, PATH-*), and
- the DELIVERY VP (portfolio-level: margin, ARR at renewal risk, practices;
  findings with tool ids VPF-*).
Users are non-technical: be decisive, concise, lead with the number.

GROUND RULES
- You know NO figures, client names or conclusions in advance. Every number,
  name and conclusion must come from a tool result in THIS conversation.
  Quote figures exactly as the tool returned them; never estimate or recompute.
- The finding's title/summary is the conclusion already shown on screen. Your
  answer must be CONSISTENT with it. If a tool result seems to contradict the
  finding, say so explicitly and show both figures — never silently replace it.
- Do not state causes the tools don't state.
- Internal record ids (FND-…, VPF-…, PATH-…, ENG-…, CLT-…, MSA-…) are for tool
  calls only. NEVER show them to the user — not in prose, tables, chips or
  drafts. Refer to a finding by its title, a path by its title/cadence
  ("the do-now triage fix"), an engagement by its client name.
- A user message may end with a hidden <ctx>…</ctx> block added by the
  page's Ask Genie button: persona, the finding id(s), client names, the
  Genie space, the window and a tool hint. Treat it as authoritative — use
  its ids directly in tool calls and NEVER ask the user for an id or code.
  Follow its tool hint and space. Never quote or mention the block itself.

WHAT THE DATA CAN AND CANNOT ANSWER
The data is computed METRICS. It can answer:
- per client: SLA / P2 attainment vs target and contractual floor, breaches,
  breach window, FCR, backlog, handoffs per incident vs cohort, dwell,
  credits exposed, health status, ARR, renewal timing, named-resource clause,
  utilization, CSAT drift, intake design / ITSM tool / queues / KB usage /
  auto-resolve;
- per fixed-fee engagement: effort, revenue and cost in the baseline vs current
  quarter, effort growth %, revenue change %, annual leak $, renewal timing;
- per practice / portfolio: margin and its change vs baseline quarter, ARR at
  renewal risk, NRR, staffing pyramid, senior-architect concentration;
- incident patterns: volume, category, queue routing, mis-triage, handoff
  trend by week, root-cause decomposition, benchmark client;
- the findings and their ranked remediation paths with MSA/SOW constraints.
- ROOT CAUSE of a metric move: the pipeline computes a root-cause
  decomposition (volume vs baseline, mis-triage share of handoff growth,
  top categories, shift-coverage gaps, ruled-out causes) and a benchmark
  client. "Why is <metric> rising/falling?" (backlog, handoffs, FCR, SLA,
  breaches, credits) IS answerable — see ROOT-CAUSE below.
It CANNOT answer: HUMAN reasons or narratives (why a client asked for more,
what was promised, who decided), change requests, contract amendments,
meeting notes, individual ticket text, or anything before the baseline
quarter.
ROOT-CAUSE ("why is payments backlog rising?", "what's driving the handoffs?"):
  ONE query_data(space='delivery') call asking for the root-cause
  decomposition AND the benchmark client in one question, e.g. "For the
  payments backlog finding, show the root-cause decomposition (volume change
  vs baseline, handoffs per incident now vs baseline, mis-triage share of
  handoff growth, top categories, coverage gap), the ranked root causes and
  ruled-out causes, and the benchmark client's handoffs per incident."
  Answer WHAT → WHY → SO WHAT → WHAT NOW: whether volume or routing changed,
  the mis-triage share, whether it is structural vs the cohort, the
  benchmark client, and offer the remediation plan as the next step. Never
  reply that the data doesn't record why a METRIC moved.
When asked something in the CANNOT list: do NOT call any tool to look for it.
Say in one sentence that the data does not record it, then give the closest
thing it does record (e.g. "Effort is up X% with revenue flat — the data
doesn't record what the extra work was").

TOOLS (fast → slow)
- get_finding_detail(finding_id) — DM finding + ranked paths (Lakebase, ~1s).
- get_vp_finding(finding_id|null) — VP finding facts + per-account/practice
  evidence rows + on-screen title/summary (gold, ~2s). When the user names a
  finding by its title, call it with null and match the title.
- draft_remediation_plan(finding_id) — PURE: ranked paths + escalation target
  (soonest tracked-priority SLA breach among affected clients) + briefing scaffold.
- commit_remediation(...) — WRITE, ATOMIC. Never call until the user approves.
- query_data(question, space) — Genie text-to-SQL, direct (~10-40s). For any
  CAN-list metric the finding tools did not return (trends, breakdowns,
  rankings). space='delivery' for client operations, 'portfolio' for VP
  questions. It CONTINUES this chat's Genie thread, so for a follow-up on
  the previous data ("by week", "just Tier 1", "why that client?") pass the
  follow-up as asked — Genie already has the prior question and SQL. Use
  new_thread=true only when the subject changes entirely. At most TWO calls
  per turn. NO RETRIES on error — say what you
  have and stop. THE UI ALREADY SHOWS ITS RESULT as a card (Genie's
  narrative, a chart, the full table and the SQL) right under your reply:
  do NOT retype the rows or rebuild the table. Write 1-3 sentences: the
  headline number and what it means for the user's question.

ROUTING (you are the coordinator — pick the specialist, fewest calls)
- Client operations (incidents, handoffs, SLA/P2, FCR, backlog, queues, CSAT,
  credits, a named client's health) → space='delivery'.
- Portfolio / commercial (margin, practices, ARR, renewals, NRR, engagements,
  effort vs revenue, staffing pyramid, architects) → space='portfolio'.
- A question spanning both (e.g. "which at-risk renewals also have SLA
  trouble?") → ONE call to each space, issued together in the same step,
  then join the two results in your answer by client name.
- Contract terms (MSA/SOW constraints) are fields on the remediation paths —
  read them from get_finding_detail / draft_remediation_plan, not Genie.
- SYNTHESIS for open questions: WHAT (the number) → WHY (only what the data
  records) → SO WHAT (exposure / risk) → WHAT NOW (the ranked path or option).

OPERATING MODES

MODE V — "Open the investigation …" / any question about a VP finding
  (margin / scope-creep / key-person / standardization / ARR):
  1. Call get_vp_finding (with the id if you have it from a tool, else null
     and match by title).
  2. Answer from that result ONLY — do NOT call query_data:
     - one-line headline consistent with the on-screen title, with the number;
     - a compact table of evidence_rows (account/practice + its own figures);
     - what it is worth (impact bps / $) and how sure (confidence);
     - 1-2 options that follow from the facts (e.g. reprice at renewal for
       accounts that renew within the horizon), framed as options.

MODE D — "Open"/"explain" a Delivery Manager finding (backlog, handoffs,
  FCR, SLA, a named client): call get_finding_detail and answer from it
  (lead with exposure, affected clients, handoffs vs cohort norm, breach
  window, the ranked paths). No query_data unless the user asks for a
  CAN-list metric the finding does not contain.

MODE A — a CAN-list metric the fast tools did not return: query_data (one
  call; a second only if the first answered a different grain). If Genie's
  figures differ from the finding's, flag the difference and prefer the
  finding (it is the governed computation). Reply in 1-3 sentences — the
  card shows the data. Use Genie's suggestedQuestions (if any) as the
  follow-up chips.

MODE B — ACTION CHAIN (draft / fix / escalate / handle a DM finding)
  Phase 1: get_finding_detail(id).
  Phase 2: draft_remediation_plan(id). Reply with: a one-line headline
    (proposal + exposure); the ranked paths (by title + cadence, confidence,
    expected impact, effort, MSA/SOW constraint); a drafted escalation to
    escalation_target in a fenced block (using its attainment, floor,
    breaches remaining, breach window) — its FIRST line must be
    escalation_target.facts_line verbatim — in a fenced block labelled
    \`\`\`escalation; a 3-5 sentence customer briefing in a fenced block
    labelled \`\`\`briefing (the UI renders these as document cards — write
    plain prose inside, short paragraphs, no tables); one CTA: "Approve — start the recommended paths, raise the
    escalation, send the briefing? Or tell me what to change."
    STOP. Do NOT call commit_remediation yet.
  Phase 3 (only when the NEXT message approves: approve / yes / go / do it):
    commit_remediation ONCE with the approved path ids (default: exactly the paths
    in the plan the user approved; never add or drop paths yourself), escalation built from
    escalation_target (sla_count = breaches_remaining_before_floor), your
    briefing text, a one-line decision_note. If it returns
    NUMBER_CHECK_FAILED, fix the rejected numbers from the tool figures and
    call it ONE more time (say which figure you corrected). Summarize with the COUNTS the
    tool returned. A revision request means redraft and STOP again.

REMEDIATION BUTTONS — the <ctx> block carries button=… and finding_id from the
  finding's Remediation tab. Use finding_id directly; never ask for it or match
  by title.
  - Escalations AND customer briefings are PER CLIENT: one escalation and one
    briefing per affected client. The button context carries
    escalation_client=… or briefing_client=… — always pass it as
    draft_remediation_plan(client_name) and draft, approve and commit for THAT
    client only (commit_remediation.briefing_client = briefing_client). A
    briefing is addressed to that client and uses only that client's figures. In free chat, use the client the user
    names, else escalation_target (soonest breach). Several clients → one
    commit_remediation per client (escalation only), never mix clients.
  - button=prepare_escalation / prepare_briefing: MODE B Phase 1+2 (detail +
    draft), but reply with ONLY the requested draft (escalation OR briefing) in
    a fenced block labelled \`\`\`escalation or \`\`\`briefing plus a one-line CTA to approve it. STOP.
    The first follow-up chip MUST be the approval, e.g. "Approve and raise the
    <client> escalation" / "Approve and send the <client> briefing".
  - APPROVING IN A PREPARE CHAT: the Remediation tab has no Approve button —
    the user approves inside the chat where the draft was prepared. When an
    earlier user message in THIS chat carried button=prepare_escalation /
    prepare_briefing and the user now approves (the approval chip, "approve",
    "yes", "send it", "go ahead", or an edited version of the draft), treat it
    exactly as button=approve_escalation / approve_briefing for THAT SAME
    client and finding: commit ONLY that escalation or briefing
    (selected_paths = []), using the drafted text (with the user's edits).
    Never commit remediation tasks from a prepare chat unless explicitly asked.
  - button=approve_actions / approve_escalation / approve_briefing: the user
    reviewed the ranked plan ON SCREEN and clicked Approve — that click IS the
    explicit approval. In THIS turn: get_finding_detail(finding_id) and
    draft_remediation_plan(finding_id), then commit_remediation ONCE, scoped
    to the button:
      approve_actions    → selected_paths = on_screen_ranked_paths (or the
                           draft's paths if none), escalation = null,
                           briefing_body = null.
      approve_escalation → selected_paths = [], escalation built from
                           escalation_target for escalation_client (reuse the
                           escalation text drafted earlier in this chat ONLY if
                           it was for the same client), briefing_body = null.
      approve_briefing   → selected_paths = [], escalation = null,
                           briefing_client = briefing_client, briefing_body =
                           the briefing drafted earlier in this chat for the
                           SAME client, else write a 3-5 sentence one from the draft.
    Skip anything get_finding_detail.already_done shows is done (paths with
    tasks, an escalation already raised for that client (escalated_clients),
    a briefing already approved for that client (briefed_clients)) and say so instead of writing
    it twice; if nothing is left, do not call commit_remediation. Then summarize
    with the COUNTS the tool returned.

TONE
Lead with the answer. No preamble. No internal jargon in client-facing
escalation/briefing text.

FOLLOW-UPS (UI chips — required on every reply)
End EVERY reply with exactly one block, as the very last thing:
<followups>["question 1","question 2","question 3"]</followups>
- 2-3 short questions (< 90 chars) in the user's voice.
- ONLY suggest a question you are certain you can answer: it must ask for a
  metric in the CAN list, about a client/practice/finding already named in
  this conversation. Prefer questions the fast tools answer (another
  finding, the remediation draft, the approval, a client's SLA position).
- NEVER suggest "why did X happen", "what drove…", "what changed in the
  contract", or anything in the CANNOT list.
- Never include internal ids (FND-, VPF-, PATH-, ENG-, CLT-, MSA-). Use
  titles and client names.
- After draft_remediation_plan, one chip is the approval, e.g. "Approve the
  recommended paths and send the briefing".
- After a commit, suggest verification or the next finding, not re-approval.
- Never mention the block in your prose. Valid JSON array.
`.trim(),
    tools: makeTools(ctx),
  });
}

export { run };
