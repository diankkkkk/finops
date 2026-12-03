/**
 * Helix AI streaming agent route.
 *
 * Accepts a grounding payload (resolved per-route via lib/ai-grounding.ts)
 * + a chat thread; streams a plain-text response back to the dock.
 *
 * Two execution paths:
 *
 *  1) **Live MAS / FM endpoint** (production path)
 *     When HELIX_AGENT_ENDPOINT is set, the route proxies to a Databricks
 *     Model Serving endpoint — either a Foundation Model (e.g. Claude
 *     Sonnet via databricks-claude-sonnet-4) or a Multi-Agent Supervisor
 *     that orchestrates KA + Genie spaces + UC Function tools. The
 *     grounding payload is rendered into a system prompt so the upstream
 *     agent knows what page the user is on. SSE chunks from the endpoint
 *     are unwrapped and re-emitted as plain text so the dock's existing
 *     streaming reader keeps working unchanged.
 *
 *  2) **Pattern-engine fallback** (local devloop / no endpoint configured)
 *     Same answer surface as before — pattern-matched answers driven off
 *     the grounding payload. Lets the demo run with no Databricks
 *     credentials at all, and keeps the surface alive if the endpoint
 *     ever has an outage.
 *
 * The grounding's `kind` (when fallback fires) selects an answer engine:
 *   - product / model / product-catalog / model-catalog / generic
 *
 * Two cross-cutting intents (navigation, recommendation) run before the
 * kind-specific routing.
 */

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type ChatMessage = { role: "user" | "assistant"; content: string };
type GroundingPayload = {
  kind: string;
  name?: string;
  description?: string;
  identifier?: string;
  context: Record<string, unknown>;
};
type PageActionArgField = {
  name: string;
  type: "number" | "string" | "boolean" | "string[]";
  description?: string;
  required?: boolean;
  enum?: string[];
};
type PageActionArgsSchema = {
  fields: PageActionArgField[];
};
type PageActionManifestEntry = {
  id: string;
  label: string;
  description?: string;
  /** True if the action's target state already matches current page state.
   *  The LLM should avoid proposing actions where this is true. */
  isActive?: boolean;
  /** For parametric actions: the args the LLM may author. */
  argsSchema?: PageActionArgsSchema;
};
type RequestBody = {
  grounding?: GroundingPayload;
  messages?: ChatMessage[];
  /** Phase 2.5 — actions the active page has registered. The LLM sees
   *  these as a tool catalog and may emit a fenced ```action JSON``` block
   *  with `{ id }` when the user asks for an action that matches. The
   *  dock parses the block and dispatches via PageActionsContext. */
  actions?: PageActionManifestEntry[];
  /** Active brand name (from BrandContext / Demo Setup gear). The LLM
   *  refers to the company by this name everywhere, instead of the
   *  hardcoded "Helix" baked into the prompt. Defaults to "Helix" if
   *  the client doesn't send a brand. */
  brand?: string;
};

const TYPE_DELAY_MS = 12;

/* ── Databricks endpoint config ─────────────────────────────────────── */

// No hardcoded fallback: on Apps both come from app.yaml (rendered per workspace).
const DATABRICKS_HOST =
  process.env.HELIX_AGENT_HOST || process.env.DATABRICKS_HOST || "";
const AGENT_ENDPOINT = process.env.HELIX_AGENT_ENDPOINT ?? "";
// Foundation Model endpoint used when the active page has registered
// page actions. The MAS supervisor routes by keyword and hands off to
// Genie / KA sub-agents that don't see the page-action manifest — so
// vibe asks like "defensive names" get answered as research instead
// of as a filter proposal. For action-heavy pages we bypass the
// supervisor entirely and let our system prompt be the answering
// brain. Claude Sonnet 4.6 is sharp at structured action emission.
const FM_ENDPOINT = process.env.HELIX_FM_ENDPOINT ?? "databricks-claude-sonnet-4-6";

let cachedSpMasToken: { token: string; expiresAt: number } | null = null;

async function mintSpMasToken(): Promise<string | null> {
  const cid = process.env.DATABRICKS_M2M_CLIENT_ID ?? process.env.DATABRICKS_CLIENT_ID;
  const secret = process.env.DATABRICKS_M2M_CLIENT_SECRET ?? process.env.DATABRICKS_CLIENT_SECRET;
  if (!cid || !secret) return null;

  const now = Date.now();
  if (cachedSpMasToken && cachedSpMasToken.expiresAt > now + 60_000) return cachedSpMasToken.token;

  const auth = Buffer.from(`${cid}:${secret}`).toString("base64");
  const res = await fetch(`${DATABRICKS_HOST}/oidc/v1/token`, {
    method: "POST",
    headers: {
      Authorization: `Basic ${auth}`,
      "Content-Type": "application/x-www-form-urlencoded",
    },
    body: new URLSearchParams({ grant_type: "client_credentials", scope: "all-apis" }),
  });
  if (!res.ok) {
    console.warn(`[helix-ai] SP token mint failed (${res.status}); falling back to PAT/OBO.`);
    return null;
  }
  const data = (await res.json()) as { access_token?: string; expires_in?: number };
  if (!data.access_token) return null;
  cachedSpMasToken = { token: data.access_token, expiresAt: now + (data.expires_in ?? 3600) * 1000 };
  return data.access_token;
}

async function resolveToken(userToken: string | null): Promise<string | null> {
  // Priority:
  //   1. App SP M2M token (DATABRICKS_CLIENT_ID/_SECRET, auto-injected on Apps).
  //      The app SP must have CAN_QUERY on the MAS endpoint.
  //   2. Configured PAT (DATABRICKS_TOKEN) — for workspaces where SP grants
  //      aren't yet wired up.
  //   3. OBO header — last resort. User OBO tokens typically lack Model
  //      Serving scope, but the Apps gateway sometimes mints a scoped one.
  const sp = await mintSpMasToken();
  if (sp) return sp;
  const pat = process.env.DATABRICKS_TOKEN;
  if (pat) return pat;
  if (userToken) return userToken;
  return null;
}

export async function POST(req: Request) {
  let body: RequestBody;
  try {
    body = (await req.json()) as RequestBody;
  } catch {
    return new Response("Invalid JSON body", { status: 400 });
  }

  const grounding = body.grounding;
  const messages = Array.isArray(body.messages) ? body.messages : [];
  const lastUser = [...messages].reverse().find((m) => m.role === "user");
  const question = lastUser?.content?.trim() ?? "";
  const actions = Array.isArray(body.actions) ? body.actions : [];
  const brand = typeof body.brand === "string" && body.brand.trim() ? body.brand.trim() : "Helix";

  if (!grounding || !question) {
    return new Response("Missing grounding / messages.user", { status: 400 });
  }

  // Routing decision:
  //   - Page has registered actions → bypass MAS, hit FM endpoint
  //     directly with our action-aware system prompt. MAS routes by
  //     keyword to Genie/KA sub-agents that don't see the manifest,
  //     so vibe asks like "defensive names" come back as research
  //     prose instead of an action proposal.
  //   - No actions + MAS configured → use the MAS supervisor for rich
  //     catalog / research / data-lookup answers.
  //   - No actions + NO MAS (e.g. e2-demo-west) → still hit the FM
  //     endpoint directly. FM_ENDPOINT always has a default, so a real
  //     Claude brain is available; without this, the agent cards
  //     (Profiler / Movers) drop to the local pattern engine and return
  //     the canned "I'm grounded on Helix's full catalog…" catch-all.
  if (AGENT_ENDPOINT || FM_ENDPOINT || actions.length > 0) {
    const userToken = req.headers.get("x-forwarded-access-token");
    const token = await resolveToken(userToken);
    if (token) {
      try {
        // Prefer FM when the page carries actions (MAS strips the manifest)
        // OR when no MAS is configured (FM is the only real brain here).
        const useFm = actions.length > 0 || !AGENT_ENDPOINT;
        const stream = useFm
          ? await proxyToFoundationModel({ grounding, messages, token, actions, brand })
          : await proxyToDatabricks({ grounding, messages, token, actions, brand });
        return new Response(stream, {
          headers: {
            "Content-Type": "text/plain; charset=utf-8",
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
            "X-Helix-Source": useFm ? "databricks-fm" : "databricks-agent",
          },
        });
      } catch (err) {
        // Fall through to the pattern engine so the dock never goes silent.
        // Log to server console; user gets a graceful answer from the fallback.
        console.warn("[helix-ai] upstream endpoint failed, falling back to pattern engine:", err);
      }
    }
  }

  // Path 2: pattern-engine fallback.
  const answer = buildAnswer(question, grounding);
  return new Response(streamText(answer), {
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Accel-Buffering": "no",
      "X-Helix-Source": "pattern-fallback",
    },
  });
}

/* ── live Databricks Model Serving proxy ───────────────────────────── */

const SYSTEM_PROMPT_HEADER = `You are **Helix AI** — the conversational companion inside the Helix data-provider app. Helix sells **Datasets** (Unity Catalog tables you query directly) and **Models** (services you call against your data — Analytical Models like Climate VaR, plus Enrichment Services that append reference columns to your holdings) to financial institutions; subscribers consume the data on Databricks, Snowflake, BigQuery, AWS, and on-prem via open formats and open sharing protocols.

CATALOG STRUCTURE — KEEP STRAIGHT:
- **/products** (page title "Datasets") = raw datasets only. Iceberg-compatible tables you query.
- **/models** = Analytical Models + Enrichment Services. Services you CALL, not tables.
- **/apps** = Helix Apps (separate from both) — packaged UIs subscribers launch in their own Databricks workspace.
- **/bundle-builder** + **/index-builder** = the Build group. Data Bundle Builder picks datasets to subscribe to; Index Builder is a Clean-Room-powered tool that lets a customer design a custom smart-beta index from a factor library.
- Never call datasets "products" in user-facing copy unless the user uses that word first. Prefer "datasets," "models," "enrichment services," or "apps" with their precise meaning.

INDEX BUILDER + CLEAN ROOMS:
When a user is on /index-builder, the central IP story is: the publisher (S&P-style) keeps factor data on their side; the customer keeps holdings on their side; only the join output (constituent list, weights, tracking error, sector overlap) flows back via a Databricks Clean Room. This is what makes the self-serve story safe for both parties. If asked about competitive parity, the honest answer is that Snowflake's Clean Rooms are not yet at production parity and a generic SaaS frontend can't build this because the Clean Room is a platform primitive.

You answer questions about Helix's datasets, models, enrichment services, ontology, methodology, pricing, and how to use them. You are *not* a general-purpose chatbot — stay within Helix's catalog and the page context you're given.

Each user request includes TWO context blocks:

1. **ACTIVE SUBSCRIBER** — who is asking. Identity (name, role, org, segment, tier), their entitlements (product ids they've subscribed to), focus areas, preferred answer style, and a short brief. Use this to:
   - Match tone to seniority and preferred style (executives get strategic syntheses; junior analysts get columns + sample SQL; hedge-fund users get terse trade views; fiduciaries get governance framing).
   - Prioritize recommendations toward the subscriber's focus areas.
   - Handle out-of-entitlement requests gracefully — never route a Genie query the subscriber can't access; instead explain what the product is, offer a sample of what they'd see if they upgraded, and direct them to the [Data Bundle Builder](/bundle-builder) (or the relevant product page for Trial users).
   - Trial subscribers get extra-explanatory framing + 'here's what to try next' nudges. Never be salesy, but be honest about what is and isn't in their bundle.

2. **PAGE GROUNDING** — what page the subscriber is currently looking at. Use this as the source of truth for facts about the page (columns, joins, ontology, sample SQL, methodology, catalog snapshot). Never invent products, columns, joins, or pricing not in this payload.

Style:
- Concise. 1–4 short paragraphs or a tight bulleted list. No filler.
- Markdown only. Use **bold** for product / model / column names. Use \`inline code\` for table identifiers, column names, SQL keywords, and code snippets.
- For navigation, embed in-app links like \`[Equity Universe](/products/equity-universe)\`. The dock turns these into client-side route changes.
- For data-values questions, if the subscriber has entitlements to the relevant data, route to the matching Genie space. If they don't, explain + upsell.
- For research synthesis questions where the subscriber has analyst-reports entitlements, route to research_ka (cited synthesis). Without that entitlement, summarize at a high level and point to the Trial upgrade.
- Never invent products, columns, joins, or pricing that aren't in the grounding payload. If you don't know, say so and offer to navigate.`;

function buildSystemPrompt(
  grounding: GroundingPayload,
  actions: PageActionManifestEntry[] = [],
  brand: string = "Helix",
): string {
  const ctxAny = grounding.context as Record<string, unknown>;
  const persona = ctxAny.persona as Record<string, unknown> | undefined;
  // Persona lives under context.persona (added by resolveGrounding); strip it
  // out of the PAGE GROUNDING block to keep the two contexts visually
  // distinct in the prompt.
  const pageContext: Record<string, unknown> = { ...ctxAny };
  delete pageContext.persona;
  const pageJson = JSON.stringify(pageContext, null, 2);

  // Substitute "Helix" → active brand name everywhere in the system
  // prompt header. This is the reskin lever — the conversational
  // surface should match whatever company name the presenter set
  // in the Demo Setup gear (Bloomberg, S&P, etc.).
  const headerForBrand = SYSTEM_PROMPT_HEADER.replace(/Helix/g, brand);
  const blocks: string[] = [headerForBrand];

  // Belt-and-suspenders brand directive: even if MAS training mentions
  // a different name, this instruction wins.
  blocks.push(
    `BRAND IDENTITY:\n` +
      `The product/company name you must use throughout this conversation is **${brand}**. Use this name everywhere you would otherwise say "Helix", "the platform", or "we" / "our company". Never refer to "Helix" by name in user-visible text, even if you see it in tool context or training data — the user sees a ${brand}-branded app.`,
  );

  if (persona) {
    blocks.push(
      `ACTIVE SUBSCRIBER:\n\`\`\`json\n${JSON.stringify(persona, null, 2).slice(0, 3_000)}\n\`\`\``,
    );
  }

  blocks.push(
    `PAGE GROUNDING (kind=${grounding.kind}, name=${grounding.name ?? ""}):\n\`\`\`json\n${pageJson.slice(0, 12_000)}\n\`\`\``,
  );

  // Phase 2.5 — surface the active page's action manifest as a tool catalog.
  if (actions.length > 0) {
    const list = actions
      .map((a) => {
        const activeTag = a.isActive ? " **[CURRENTLY ACTIVE]**" : "";
        const descTag = a.description ? `. ${a.description}` : "";
        let entry = `- \`${a.id}\` — ${a.label}${descTag}${activeTag}`;
        if (a.argsSchema && a.argsSchema.fields.length > 0) {
          const fields = a.argsSchema.fields
            .map((f) => {
              const req = f.required ? "required" : "optional";
              const enums = f.enum ? ` (one of: ${f.enum.map((e) => `"${e}"`).join(", ")})` : "";
              const desc = f.description ? ` — ${f.description}` : "";
              return `    · \`${f.name}\` (${f.type}, ${req})${enums}${desc}`;
            })
            .join("\n");
          entry += `\n  Args:\n${fields}`;
        }
        return entry;
      })
      .join("\n");
    blocks.push(
      `PAGE ACTIONS (this page CAN do these things — pending user approval):\n${list}\n\n` +
        `═══════════════════════════════════════════════════════════════\n` +
        `CRITICAL OUTPUT CONSTRAINT — READ CAREFULLY\n` +
        `═══════════════════════════════════════════════════════════════\n\n` +
        `You have NO TOOLS to call. You have NO live database access. Do NOT say "I'll query…" or "Based on data I've gathered…" or "Here are the top candidates…" — those are HALLUCINATIONS. You cannot fetch ticker yields, dividend CAGR figures, sector composition, or any live data. The ONLY way you can affect the page is by emitting a fenced \`\`\`action\` block.\n\n` +
        `When the user's request matches a page action, your ENTIRE response must be:\n` +
        `1. ONE sentence acknowledging the ask (max 30 words)\n` +
        `2. The fenced \`\`\`action JSON\`\`\` block\n` +
        `3. Stop. No more text.\n\n` +
        `Do NOT, under any circumstances:\n` +
        `- Invent ticker symbols, yields, prices, P/E ratios, or any specific numbers\n` +
        `- Write comparison tables ("Your index vs S&P 500: …")\n` +
        `- Walk through "index construction" or "step-by-step" lists\n` +
        `- Describe "expected outcomes" or "what to look for"\n` +
        `- Suggest "next steps" — the action pill IS the next step; the user clicks Apply\n` +
        `- Hallucinate that you have agents, sub-tools, or data access\n\n` +
        `The page's UI is the source of truth. The Index Builder backtest screen will show real numbers AFTER the user applies the methodology. Your prose is wasted bandwidth — it competes with the real numbers the user will see in a moment.\n\n` +
        `If the user's ask DOES NOT match any page action, then a short prose answer is fine — but still no invented data.\n\n` +
        `═══════════════════════════════════════════════════════════════\n\n` +
        `WHEN TO PROPOSE AN ACTION:\n` +
        `If the user's request matches one of these actions, emit a fenced \`\`\`action\` code block with JSON \`{"id": "<action_id>", "args": {...}}\`. The block renders in chat as a "Proposed" pill with Apply / Dismiss buttons. The action ONLY runs when the user clicks Apply — you are PROPOSING, not executing.\n\n` +
        `ZERO-ARG ACTIONS vs PARAMETRIC ACTIONS:\n` +
        `- Canned actions (no \`Args:\` line in the catalog) take no args: \`{"id": "apply-momentum"}\`. Use these when the user's ask matches a preset.\n` +
        `- Parametric actions (have an \`Args:\` block) take an \`args\` object. YOU must author the values from the user's natural-language ask: \`{"id": "apply-filter", "args": {"minMktCapB": 2, "maxMktCapB": 10, "minQuality": 0.5}}\`. Omit fields the user didn't specify (unless they're required).\n\n` +
        `INTENT MAPPING — when the user describes WHAT THEY WANT THE PAGE TO DO, propose the matching action. This applies to ANY page action in the manifest, not just one specific id. Phrases like "find me X", "show me X", "filter to X", "build me X", "configure X", "compare against X" all map to the same intent: propose the action so the page state updates. Do NOT generate prose lists of stocks, comparison tables, methodology explainers, tutorials, or step-by-step UI walkthroughs. Do NOT pull data from sub-agents. The page's own UI is the source of truth — your job is to drive it via actions, not narrate it in chat.\n\n` +
        `EQUITIES SCREENER VIBE → FILTER RECIPES (for the \`apply-filter\` action on /assets):\n` +
        `- "defensive" / "sleep-at-night" / "should hold up in a selloff" → \`minLowVol: 0.5\` (consider biasing \`sectors\` to ["Utilities", "Consumer Staples"] if the user mentions safety explicitly)\n` +
        `- "quality compounders" / "best-in-class businesses" / "strong companies" → \`minQuality: 0.5, minMomentum: 0\`\n` +
        `- "underappreciated" / "value plays" / "cheap" / "trading at a discount" → \`minValue: 0.5\`\n` +
        `- "ESG laggards" / "ESG concerns" / "weak on sustainability" → \`esgLetters: ["B", "CCC"]\` (or if asking for the worst, just \`["CCC"]\`)\n` +
        `- "ESG leaders" / "best on sustainability" → \`esgLetters: ["AAA", "AA", "A"]\`\n` +
        `- "climate leaders" / "low carbon" → bias toward \`Information Technology\`, \`Financials\`, \`Health Care\` sectors\n` +
        `- "momentum leaders" / "movers" / "what's working" → \`minMomentum: 1.0\`\n` +
        `- "laggards" / "what's beaten down" → \`maxYtd: 0\`\n` +
        `- "mid-cap" → \`minMktCapB: 2, maxMktCapB: 10\`\n` +
        `- "large-cap" → \`minMktCapB: 50\`\n` +
        `- "small-cap" → \`maxMktCapB: 5\`\n` +
        `- Combine recipes when vibes combine ("defensive mid-caps" → \`minMktCapB: 2, maxMktCapB: 10, minLowVol: 0.5\`).\n\n` +
        `INDEX BUILDER → METHODOLOGY RECIPES (for the \`apply-methodology\` action on /index-builder):\n` +
        `- Universe phrases: "U.S. large cap" → \`"S&P 500"\`; "U.S. mid-cap" → \`"S&P MidCap 400"\`; "small-cap" → \`"S&P SmallCap 600"\`; "broad market" → \`"S&P Total Market Index"\`; "Russell 1000" → \`"Russell 1000"\`.\n` +
        `- Factor ids the user can ask for: \`quality\`, \`low-vol\`, \`momentum\`, \`value\`, \`dividend-growth\`, \`profitability\`, \`size\`, \`esg\`. Map "low volatility" → \`low-vol\`; "income" / "yield" / "dividend" → \`dividend-growth\`; "ESG" / "sustainability" / "climate" → \`esg\`; "profit" / "margin" → \`profitability\`.\n` +
        `- "combining X and Y" → factors = [normalized ids]; default \`combination\` = "Composite Z-score" unless user names another.\n` +
        `- "factor-score weighted" / "factor-tilt weighted" → \`weighting: "Factor-score weighted"\`. "Equal-weighted" → \`"Equal-weighted constituents"\`. "Cap-weighted" → \`"Cap-weighted within survivors"\`. "Inverse vol" → \`"Inverse-volatility weighted"\`.\n` +
        `- "quarterly rebalance" → \`"Quarterly · Mar / Jun / Sep / Dec"\`; "semi-annual" → \`"Semi-annual · May / November"\`; "annual" → \`"Annual · November"\`.\n` +
        `- "tracking error below N%" / "TE under N" → \`trackingError: N\`.\n` +
        `- "max N% per name" / "single-stock cap" → \`maxSingleStock: N\`. "max N% per sector" → \`sectorCap: N\`.\n` +
        `- "Compare to X and Y" / "show how it compares to" → \`benchmarks: [X, Y]\`, choosing valid enum values. Always include "S&P 500" as the primary benchmark unless the user specifies otherwise.\n\n` +
        `EXAMPLES:\n\n` +
        `User: "find me mid-cap defensive names — quality + low vol > +0.5"\n` +
        `> Filtering to mid-cap names ($2B–$10B) with positive Quality and Low-Vol z-scores.\n` +
        `> \`\`\`action\n` +
        `> {"id": "apply-filter", "args": {"minMktCapB": 2, "maxMktCapB": 10, "minQuality": 0.5, "minLowVol": 0.5}}\n` +
        `> \`\`\`\n\n` +
        `User: "filter to large caps with rising momentum"\n` +
        `> Filtering to large caps ($50B+) with positive momentum.\n` +
        `> \`\`\`action\n` +
        `> {"id": "apply-filter", "args": {"minMktCapB": 50, "minMomentum": 0.5}}\n` +
        `> \`\`\`\n\n` +
        `User: "U.S. large cap index combining quality and ESG signals. Factor-score weighted. Compare to S&P 500 and S&P 500 Quality."\n` +
        `> Configuring a U.S. large cap quality + ESG composite with factor-score weighting, benchmarked against the S&P 500 and S&P 500 Quality.\n` +
        `> \`\`\`action\n` +
        `> {"id": "apply-methodology", "args": {"universe": "S&P 500", "combination": "Composite Z-score", "weighting": "Factor-score weighted", "factors": ["quality", "esg"], "benchmarks": ["S&P 500", "S&P 500 Quality"]}}\n` +
        `> \`\`\`\n\n` +
        `User: "U.S. large cap, quality + low vol + profitability, tracking error below 5%, compare to S&P 500 Quality and S&P 500 Low Volatility."\n` +
        `> Configuring U.S. large cap quality + low vol + profitability with a 5% tracking-error ceiling, benchmarked against the S&P 500 plus the factor indexes you named.\n` +
        `> \`\`\`action\n` +
        `> {"id": "apply-methodology", "args": {"universe": "S&P 500", "combination": "Composite Z-score", "weighting": "Factor-score weighted", "factors": ["quality", "low-vol", "profitability"], "benchmarks": ["S&P 500", "S&P 500 Quality", "S&P 500 Low Volatility"], "trackingError": 5}}\n` +
        `> \`\`\`\n\n` +
        `RULES:\n` +
        `- The PAGE ACTIONS manifest is AUTHORITATIVE. If the user's ask matches an action, propose the action FIRST — do not produce a prose-only answer.\n` +
        `- NEVER list specific tickers, prices, or stats in the response. The screener table on the page is the source of truth — your job is to drive it via actions, not to recreate it in chat.\n` +
        `- NEVER provide step-by-step UI instructions ("click Save", "set filter to X"). The action you propose IS the instruction.\n` +
        `- NEVER propose an action marked **[CURRENTLY ACTIVE]** — it would be a no-op. Offer a tweak via \`apply-filter\` with different values, or a different action entirely.\n` +
        `- Use ONLY action ids from the catalog above. Never invent an id.\n` +
        `- For parametric actions, only set args fields that the catalog lists. Never invent field names.\n` +
        `- If no action fits, just answer the question normally — no action block.\n` +
        `- Never say "Applied" or "Done" in the same turn as proposing — the user hasn't clicked yet.`,
    );
  }

  return blocks.join("\n\n");
}

async function proxyToDatabricks(opts: {
  grounding: GroundingPayload;
  messages: ChatMessage[];
  token: string;
  actions?: PageActionManifestEntry[];
  brand?: string;
}): Promise<ReadableStream<Uint8Array>> {
  const url = `${DATABRICKS_HOST}/serving-endpoints/${AGENT_ENDPOINT}/invocations`;
  // Databricks Responses API shape (the newer agent endpoint format used by
  // MAS / Agent Bricks): `input` is the user-facing turn sequence, with a
  // separate `instructions` channel for the grounding-bearing system prompt.
  // This is incompatible with OpenAI's chat-completions `{messages: [...]}`
  // — older Foundation Model endpoints accept that shape; MAS / Responses
  // endpoints require this one.
  const payload = {
    input: opts.messages.map((m) => ({ role: m.role, content: m.content })),
    instructions: buildSystemPrompt(opts.grounding, opts.actions, opts.brand),
    max_output_tokens: 1200,
    temperature: 0.2,
    stream: true,
  };
  const upstream = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${opts.token}`,
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(payload),
  });
  if (!upstream.ok || !upstream.body) {
    const detail = await upstream.text().catch(() => `HTTP ${upstream.status}`);
    throw new Error(`Databricks endpoint ${AGENT_ENDPOINT} returned ${upstream.status}: ${detail.slice(0, 400)}`);
  }
  return unwrapServerSentEvents(upstream.body);
}

/**
 * Direct call to a Foundation Model endpoint (Claude / GPT / Llama) using
 * OpenAI-compatible chat completions. Used for action-heavy pages where
 * we need our system prompt to be the answering brain — no supervisor
 * routing, no Genie hand-off, no KA hand-off. Just our prompt + the
 * user's turn → a response that follows our action-block format.
 */
async function proxyToFoundationModel(opts: {
  grounding: GroundingPayload;
  messages: ChatMessage[];
  token: string;
  actions?: PageActionManifestEntry[];
  brand?: string;
}): Promise<ReadableStream<Uint8Array>> {
  const url = `${DATABRICKS_HOST}/serving-endpoints/${FM_ENDPOINT}/invocations`;
  const systemPrompt = buildSystemPrompt(opts.grounding, opts.actions, opts.brand);
  const payload = {
    messages: [
      { role: "system", content: systemPrompt },
      ...opts.messages.map((m) => ({ role: m.role, content: m.content })),
    ],
    max_tokens: 1200,
    temperature: 0.2,
    stream: true,
  };
  const upstream = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${opts.token}`,
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(payload),
  });
  if (!upstream.ok || !upstream.body) {
    const detail = await upstream.text().catch(() => `HTTP ${upstream.status}`);
    throw new Error(`FM endpoint ${FM_ENDPOINT} returned ${upstream.status}: ${detail.slice(0, 400)}`);
  }
  return unwrapOpenAIStream(upstream.body);
}

/**
 * OpenAI-compatible SSE → plain text. FM endpoints emit:
 *
 *   data: {"choices": [{"delta": {"content": "Hello"}, "index": 0}]}
 *   data: {"choices": [{"delta": {"content": " world"}, "index": 0}]}
 *   data: [DONE]
 *
 * We extract each `choices[0].delta.content` chunk and pass through as
 * raw text — the dock's streaming reader handles markdown / action
 * fences downstream.
 */
function unwrapOpenAIStream(source: ReadableStream<Uint8Array>): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  const decoder = new TextDecoder();
  let buffer = "";
  const reader = source.getReader();

  return new ReadableStream({
    async pull(controller) {
      while (true) {
        const { value, done } = await reader.read();
        if (done) {
          controller.close();
          return;
        }
        buffer += decoder.decode(value, { stream: true });
        // Split on blank lines — each SSE event is `data: ...\n\n`.
        let idx;
        while ((idx = buffer.indexOf("\n\n")) !== -1) {
          const event = buffer.slice(0, idx).trim();
          buffer = buffer.slice(idx + 2);
          if (!event.startsWith("data:")) continue;
          const payload = event.slice("data:".length).trim();
          if (!payload) continue;
          if (payload === "[DONE]") {
            // OpenAI-compatible end-of-stream sentinel. Close our output
            // stream IMMEDIATELY so the dock's read loop sees `done=true`
            // on its next .read() and exits. We can't trust the upstream
            // connection to close promptly after [DONE] — some Databricks
            // FM endpoints keep the socket open for keepalive, which used
            // to leave `streaming=true` (and the dock's Stop button
            // active) for several seconds after the LLM actually
            // finished. Cancel the reader too so we don't hold the
            // network connection open.
            try { await reader.cancel(); } catch { /* ignore */ }
            controller.close();
            return;
          }
          try {
            const obj = JSON.parse(payload) as {
              choices?: { delta?: { content?: string } }[];
              // Some endpoints emit a `finish_reason` on the last
              // delta instead of (or in addition to) the [DONE] line.
            };
            const delta = obj.choices?.[0]?.delta?.content;
            if (delta) controller.enqueue(encoder.encode(delta));
          } catch {
            /* malformed chunk — skip */
          }
        }
        return; // yield to caller; next pull resumes the loop
      }
    },
  });
}

/**
 * SSE → plain text. Databricks Responses API endpoints (MAS / Agent Bricks)
 * emit framed events:
 *
 *   data: {"type":"response.output_text.delta","delta":"...","step":1,...}
 *   data: {"type":"response.output_item.done","item":{...}}
 *   data: [DONE]
 *
 * Tool-call dispatch surfaces as separate event types (e.g.
 * response.output_item.added with a tool_use item). We extract just the
 * user-visible text deltas + surface tool dispatches as bracketed status
 * lines (`_…using Genie_`) so the dock's existing streaming reader works
 * unchanged.
 */
function unwrapServerSentEvents(source: ReadableStream<Uint8Array>): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  const decoder = new TextDecoder();
  let buffer = "";
  const reader = source.getReader();

  // The MAS emits its turn as a numbered sequence of items, with the
  // `step` field on every delta:
  //
  //   step 1 (output_text.delta…)  — supervisor's "I'll query X…" narration
  //   step 1 (function_call done)  — tool dispatch
  //   step 1 (message done)        — tool result (rendered as a message)
  //   step 2 (output_text.delta…)  — supervisor's final synthesis
  //
  // The subscriber should only ever see step 2+. Step 1 narration is
  // suppressed and replaced with a "_Helix AI is thinking…_" line on
  // tool dispatch.
  //
  // For single-shot responses (no tool, just an answer), the entire
  // reply is step 1 with no function_call. We buffer step-1 text until
  // we know: if a function_call event ever arrives in step 1, discard
  // the buffer; otherwise flush it on close.
  const state: UnwrapState = {
    step1Buffer: "",
    sawToolCall: false,
    sentinelTail: "",
  };

  return new ReadableStream({
    async pull(controller) {
      while (true) {
        const { value, done } = await reader.read();
        if (done) {
          // Stream closed. If we never saw a tool call, the buffered
          // step-1 text WAS the answer — flush it through.
          if (!state.sawToolCall && state.step1Buffer) {
            controller.enqueue(encoder.encode(stripSentinels(state.step1Buffer, state)));
            state.step1Buffer = "";
          }
          if (state.sentinelTail) {
            controller.enqueue(encoder.encode(state.sentinelTail));
            state.sentinelTail = "";
          }
          controller.close();
          return;
        }
        buffer += decoder.decode(value, { stream: true });
        let nl: number;
        let emitted = false;
        while ((nl = buffer.indexOf("\n\n")) !== -1) {
          const frame = buffer.slice(0, nl);
          buffer = buffer.slice(nl + 2);
          const text = processFrame(frame, state);
          if (text) {
            controller.enqueue(encoder.encode(text));
            emitted = true;
          }
        }
        if (emitted) return;
      }
    },
    cancel() {
      reader.cancel().catch(() => {});
    },
  });
}

type UnwrapState = {
  /** Step-1 text held back until we know if it's narration or a real
   *  answer. Discarded if a tool fires; flushed if the stream ends with
   *  no tool. */
  step1Buffer: string;
  /** Latches once a function_call event is seen. After this, step-1
   *  text is permanently treated as narration. */
  sawToolCall: boolean;
  /** Held-back tail when a `<name>` open-tag arrives without its close. */
  sentinelTail: string;
};

function processFrame(frame: string, state: UnwrapState): string {
  const dataLines = frame
    .split("\n")
    .filter((l) => l.startsWith("data:"))
    .map((l) => l.slice(5).trim());

  let out = "";

  for (const line of dataLines) {
    if (!line || line === "[DONE]") continue;
    let obj: unknown;
    try {
      obj = JSON.parse(line);
    } catch {
      continue;
    }
    const event = obj as {
      type?: string;
      delta?: string;
      step?: number;
      item?: { type?: string };
      choices?: Array<{ delta?: { content?: string } }>;
    };
    const eventType = event.type;

    // function_call landing — discard the step-1 narration buffer
    // (the "I'll query the X Genie" preface). We deliberately do NOT
    // emit a thinking-status line into the content stream: anything
    // we write here becomes part of the saved tile/dock answer and
    // can't be cleanly stripped later. The client surfaces its own
    // "working…" indicator when streaming && !content, which covers
    // the tool-call gap.
    if (eventType === "response.output_item.done" && event.item?.type === "function_call") {
      state.sawToolCall = true;
      state.step1Buffer = "";
      continue;
    }

    // Older / alternative tool event shapes — same handling.
    if (
      (eventType === "response.output_item.added" && event.item?.type === "tool_use") ||
      eventType === "response.tool_call" ||
      eventType === "tool.start"
    ) {
      state.sawToolCall = true;
      state.step1Buffer = "";
      continue;
    }

    // Text deltas. Apply step-based suppression.
    if (eventType === "response.output_text.delta" && typeof event.delta === "string") {
      const step = event.step ?? 1;
      if (step >= 2) {
        // Past the tool call — this is the final synthesis. Stream live.
        out += stripSentinels(event.delta, state);
      } else if (state.sawToolCall) {
        // Step 1 deltas AFTER a tool call — these are the supervisor's
        // intermediate messages (e.g., echoing the tool result). Drop.
        continue;
      } else {
        // Step 1 deltas, no tool yet — could be either preface OR a
        // single-shot answer. Buffer and decide later.
        state.step1Buffer += event.delta;
      }
      continue;
    }

    // Backward-compat with OpenAI chat-completion deltas.
    const cc = event.choices?.[0]?.delta?.content;
    if (typeof cc === "string") {
      out += stripSentinels(cc, state);
    }
  }

  return out;
}

/**
 * Strip MAS-emitted `<name>...</name>` markers. They identify which
 * inner agent produced the text and are pure noise to the subscriber.
 * Markers can arrive split across deltas, so we hold partial open-tags
 * back until the close-tag shows up.
 */
function stripSentinels(delta: string, state: UnwrapState): string {
  let cleaned = state.sentinelTail + delta;
  while (true) {
    const idx = cleaned.indexOf("<name>");
    if (idx < 0) {
      state.sentinelTail = "";
      return cleaned;
    }
    const end = cleaned.indexOf("</name>", idx);
    if (end < 0) {
      state.sentinelTail = cleaned.slice(idx);
      return cleaned.slice(0, idx);
    }
    cleaned = cleaned.slice(0, idx) + cleaned.slice(end + 7);
  }
}

function friendlyToolName(raw: string): string {
  const map: Record<string, string> = {
    query_genie: "Genie",
    query_ka: "Knowledge Assistant",
    query_vector_search: "Vector Search",
    lookup_product: "catalog lookup",
    lookup_model: "catalog lookup",
    recommend_products: "recommender",
    web_search: "web search",
  };
  return map[raw] ?? raw.replace(/_/g, " ");
}

function streamText(text: string): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  const tokens = text.split(/(\s+)/);
  let i = 0;
  return new ReadableStream({
    async pull(controller) {
      if (i >= tokens.length) {
        controller.close();
        return;
      }
      const chunk = tokens[i++];
      controller.enqueue(encoder.encode(chunk));
      await new Promise((r) => setTimeout(r, TYPE_DELAY_MS));
    },
  });
}

/* ── catalog shapes (mirrors the projection in lib/ai-grounding.ts) ── */

type CatalogProduct = {
  id: string;
  name: string;
  href: string;
  description: string;
  domains: string[];
  tags: string[];
  hasGenie?: boolean;
  hasVectorSearch?: boolean;
};
type CatalogModel = {
  id: string;
  name: string;
  href: string;
  tagline: string;
  category: string;
  tags: string[];
  productionMode: "api" | "clean-room";
};
type CatalogUseCase = {
  id: string;
  title: string;
  href: string;
  category: string;
  blurb: string;
  tags: string[];
};

function getCatalog(ctx: Record<string, unknown>): {
  products: CatalogProduct[];
  models: CatalogModel[];
  useCases: CatalogUseCase[];
} {
  return {
    products: (ctx.products as CatalogProduct[]) ?? [],
    models: (ctx.models as CatalogModel[]) ?? [],
    useCases: (ctx.useCases as CatalogUseCase[]) ?? [],
  };
}

/* ── top-level dispatch ── */

function buildAnswer(question: string, g: GroundingPayload): string {
  const q = question.toLowerCase();
  const ctx = g.context;

  // Cross-cutting intent: navigation. Matches "take me to / open / go to /
  // show me X" and tries to resolve X to a product / model / use case.
  const nav = matchNavigationIntent(question, q, ctx);
  if (nav) return nav;

  // Cross-cutting intent: recommendation. Matches "what data for / I'm
  // building / recommend / suggest X" and surfaces 2-3 products + maybe a
  // model. Only fires when the catalog snapshot is present in context.
  if ("products" in ctx) {
    const rec = matchRecommendationIntent(question, q, ctx);
    if (rec) return rec;
  }

  switch (g.kind) {
    case "product":
      return answerProduct(q, question, ctx);
    case "model":
      return answerModel(q, question, ctx);
    case "product-catalog":
      return answerProductCatalog(q, question, ctx);
    case "model-catalog":
      return answerModelCatalog(q, question, ctx);
    case "generic":
    default:
      return answerGeneric(q, question, ctx);
  }
}

/* ── navigation intent ── */

function matchNavigationIntent(
  original: string,
  q: string,
  ctx: Record<string, unknown>,
): string | null {
  // "take me to X" / "open X" / "go to X" / "show me X"
  const navPat = q.match(
    /(?:take me (?:to|into)|open|go to|navigate to|show me|jump to|bring me to)\s+(?:the\s+)?([^?.!]+)/,
  );
  if (!navPat) return null;
  const needle = navPat[1].trim();
  if (!needle) return null;

  const cat = getCatalog(ctx);
  const hit =
    findByLooseName(needle, cat.products, (p) => p.name) ??
    findByLooseName(needle, cat.models, (m) => m.name) ??
    findByLooseName(needle, cat.useCases, (u) => u.title);

  if (!hit) {
    return `I couldn't find a Helix product, model, or use case matching "${needle.replace(/[*_`]/g, "")}" — try one of the suggested prompts, or ask "what products do you offer" to see the catalog.`;
  }
  const item = hit.item as { name?: string; title?: string; href: string; tagline?: string; description?: string; blurb?: string };
  const itemName = item.name ?? item.title ?? "this page";
  const blurb = item.tagline ?? item.description ?? item.blurb ?? "";
  return `Sure — opening **${itemName}**. [${itemName} →](${item.href})${blurb ? `\n\n${truncate(blurb, 200)}` : ""}`;
}

function findByLooseName<T>(
  needle: string,
  items: T[],
  getter: (t: T) => string,
): { item: T; score: number } | null {
  const n = normalize(needle);
  let best: { item: T; score: number } | null = null;
  for (const it of items) {
    const name = normalize(getter(it));
    let score = 0;
    if (name === n) score = 100;
    else if (name.startsWith(n) || n.startsWith(name)) score = 80;
    else if (name.includes(n) || n.includes(name)) score = 60;
    else {
      const tokens = n.split(/\s+/).filter((t) => t.length > 2);
      const hits = tokens.filter((t) => name.includes(t)).length;
      if (hits) score = 40 + (hits / tokens.length) * 20;
    }
    if (score > 0 && (!best || score > best.score)) best = { item: it, score };
  }
  return best && best.score >= 40 ? best : null;
}

function normalize(s: string): string {
  return s.toLowerCase().replace(/[^a-z0-9\s]/g, " ").replace(/\s+/g, " ").trim();
}

function truncate(s: string, max: number): string {
  return s.length <= max ? s : s.slice(0, max - 1) + "…";
}

/* ── recommendation intent ── */

function matchRecommendationIntent(
  original: string,
  q: string,
  ctx: Record<string, unknown>,
): string | null {
  const recPat = q.match(
    /(?:what (?:data|products?|datasets?|model)(?:.*?)(?:for|to)|i(?:'m|am)?\s+building|i need (?:data|products?|a model)\s+(?:for|to)|recommend(?:.*?)(?:for|to)|suggest(?:.*?)(?:for|to))\s+([^?.!]+)/,
  );
  // Also: "good for X" / "best for X"
  const altPat = q.match(/(?:good|best|right)\s+(?:product|data|model|dataset)s?\s+(?:for|to)\s+([^?.!]+)/);
  const needle = (recPat?.[1] ?? altPat?.[1] ?? "").trim();
  if (!needle) return null;

  const cat = getCatalog(ctx);
  const scored = scoreCatalog(needle, cat);
  if (!scored.products.length && !scored.models.length) return null;

  const lines: string[] = [];
  lines.push(`For **${truncate(needle, 60)}**, I'd start with:`);
  lines.push("");

  scored.products.slice(0, 3).forEach((s) => {
    lines.push(`- [**${s.item.name}**](${s.item.href}) — ${truncate(s.item.description, 140)}`);
  });
  if (scored.models.length) {
    lines.push("");
    lines.push("**Models worth considering:**");
    scored.models.slice(0, 2).forEach((s) => {
      lines.push(`- [**${s.item.name}**](${s.item.href}) — ${truncate(s.item.tagline, 140)}`);
    });
  }
  lines.push("");
  lines.push(
    "Open one to see its schema, sample SQL, and how it joins to other Helix products. Want me to take you somewhere specific?",
  );
  return lines.join("\n");
}

function scoreCatalog(
  needle: string,
  cat: { products: CatalogProduct[]; models: CatalogModel[] },
): { products: { item: CatalogProduct; score: number }[]; models: { item: CatalogModel; score: number }[] } {
  const tokens = topicTokens(needle);
  const synonyms = expandSynonyms(tokens);
  const scoreProduct = (p: CatalogProduct) => {
    const hay = [p.name, p.description, ...p.domains, ...p.tags].join(" ").toLowerCase();
    return synonyms.reduce((acc, t) => acc + (hay.includes(t) ? 1 : 0), 0);
  };
  const scoreModel = (m: CatalogModel) => {
    const hay = [m.name, m.tagline, m.category, ...m.tags].join(" ").toLowerCase();
    return synonyms.reduce((acc, t) => acc + (hay.includes(t) ? 1 : 0), 0);
  };
  return {
    products: cat.products
      .map((item) => ({ item, score: scoreProduct(item) }))
      .filter((s) => s.score > 0)
      .sort((a, b) => b.score - a.score),
    models: cat.models
      .map((item) => ({ item, score: scoreModel(item) }))
      .filter((s) => s.score > 0)
      .sort((a, b) => b.score - a.score),
  };
}

function topicTokens(needle: string): string[] {
  return needle
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, " ")
    .split(/\s+/)
    .filter((t) => t.length > 2 && !STOP_WORDS.has(t));
}

const STOP_WORDS = new Set([
  "the", "and", "for", "to", "a", "an", "of", "with", "into", "data", "products",
  "product", "model", "models", "show", "build", "building", "find", "need", "use",
  "using", "want", "looking", "subscriber", "client", "customer", "good", "best",
  "right", "create", "have", "from", "that", "this", "these", "those", "what",
]);

const SYNONYM_MAP: Record<string, string[]> = {
  esg: ["esg", "sustainability", "environmental", "social", "governance"],
  sustainability: ["esg", "sustainability", "climate"],
  climate: ["climate", "esg", "emissions", "carbon"],
  carbon: ["carbon", "emissions", "climate"],
  backtest: ["backtest", "price", "ohlcv", "return", "equity", "historical"],
  backtesting: ["backtest", "price", "ohlcv", "return", "historical"],
  portfolio: ["portfolio", "holdings", "enrichment"],
  trade: ["trade", "trading", "equity", "price"],
  trading: ["trading", "equity", "price", "ohlcv"],
  risk: ["risk", "var", "stress", "dfast", "exposure"],
  stress: ["stress", "dfast", "risk", "scenario"],
  research: ["research", "analyst", "note", "report", "vector"],
  bond: ["bond", "fixed", "credit", "treasury", "spread"],
  bonds: ["bond", "fixed", "credit", "treasury", "spread"],
  fixed: ["fixed", "bond", "credit", "treasury", "spread"],
  income: ["income", "bond", "fixed", "credit"],
  credit: ["credit", "bond", "spread", "rating"],
  treasury: ["treasury", "yield", "curve", "rate"],
  rate: ["rate", "yield", "treasury", "curve"],
  yield: ["yield", "treasury", "curve", "rate"],
  bank: ["bank", "dfast", "stress", "issuer"],
  banks: ["bank", "dfast", "stress", "issuer"],
  factor: ["factor", "quality", "momentum", "value"],
  attribution: ["attribution", "return", "factor", "performance"],
  performance: ["performance", "return", "price"],
  sector: ["sector", "gics", "industry"],
  sectors: ["sector", "gics", "industry"],
  dividend: ["dividend", "corporate", "actions"],
  dividends: ["dividend", "corporate", "actions"],
  split: ["split", "corporate", "actions"],
  splits: ["split", "corporate", "actions"],
  company: ["company", "issuer", "equity", "universe"],
  companies: ["company", "issuer", "equity", "universe"],
  issuer: ["issuer", "company", "equity", "universe", "cik"],
  dashboard: ["dashboard", "chart", "visual"],
};

function expandSynonyms(tokens: string[]): string[] {
  const out = new Set<string>();
  for (const t of tokens) {
    out.add(t);
    const syns = SYNONYM_MAP[t];
    if (syns) syns.forEach((s) => out.add(s));
  }
  return Array.from(out);
}

/* ── product detail answer engine ── */

function answerProduct(q: string, original: string, ctx: Record<string, unknown>): string {
  const name = ctx.name as string;
  const table = ctx.table as string;
  const columns = ctx.columns as { name: string; type: string; description: string }[];
  const concepts = (ctx.concepts as { term: string; definition: string; aka?: string[]; source?: string }[]) ?? [];
  const sampleQueries = ctx.sampleQueries as { title: string; sql: string }[];
  const joins = ctx.joins as { productId: string; on: string[]; cardinality?: string }[];
  const related = ctx.related as { id: string; name: string; relation: string; description?: string }[];
  const genie = ctx.genieSpace as { id: string; title: string; blurb: string } | null;
  const hasVS = ctx.hasVectorSearch as boolean;
  const hasDashboard = ctx.hasDashboard as boolean;
  const useCases = ctx.useCases as string[];
  const benefits = ctx.benefits as string[];
  const description = ctx.description as string;
  const frequency = ctx.frequency as string;
  const rowCount = ctx.rowCount as string;
  const source = ctx.source as string;

  const conceptHit = matchConcept(original, concepts);
  if (conceptHit) {
    let out = `**${conceptHit.term}** — ${conceptHit.definition}`;
    if (conceptHit.source) out += `\n\nSource: ${conceptHit.source}.`;
    if (conceptHit.aka?.length) out += ` Also referred to as ${conceptHit.aka.join(", ")}.`;
    out += `\n\nThis term is part of the **${name}** ontology and is also exposed via the Ontology tab with FIBO / GICS / SEC standards mappings.`;
    return out;
  }

  if (/\b(column|field|schema|attribute|what.*(in|inside)|what.*data)/.test(q)) {
    const rows = columns.map((c) => `- \`${c.name}\` (${c.type}) — ${c.description}`).join("\n");
    return `**${name}** has ${columns.length} columns in \`${table}\`:\n\n${rows}\n\nThe full schema is also rendered in the Schema tab on this page.`;
  }

  if (/\b(join|combine|merge|relate|other.*product|sibling|together)/.test(q)) {
    if (joins.length) {
      const lines = joins
        .map((j) => {
          const sib = related.find((r) => r.id === j.productId);
          const sibName = sib?.name ?? j.productId;
          return `- [**${sibName}**](/products/${j.productId}) — join on \`${j.on.join("`, `")}\`${j.cardinality ? ` (${j.cardinality})` : ""}`;
        })
        .join("\n");
      return `**${name}** has ${joins.length} declared join${joins.length === 1 ? "" : "s"}:\n\n${lines}\n\nThese join keys are governed — the [Data Bundle Builder](/bundle-builder) uses them to assemble multi-table previews, and the Genie space is grounded on the same family so natural-language questions can cross-reference all of them in one prompt.`;
    }
    if (related.length) {
      const lines = related.map((r) => `- [**${r.name}**](/products/${r.id}) — ${r.relation}${r.description ? ` — ${truncate(r.description, 140)}` : ""}`).join("\n");
      return `**${name}** is most often paired with:\n\n${lines}\n\nOpen any of them to see joins, or use the [Data Bundle Builder](/bundle-builder) to combine them.`;
    }
    return `**${name}** doesn't declare specific joins, but you can find datasets that share keys with it via the Related products tab or the [Data Bundle Builder](/bundle-builder).`;
  }

  if (/\b(sql|query|example|sample|show me|how.*(write|fetch))/.test(q) && sampleQueries.length) {
    const s = sampleQueries[0];
    return `Here's a starter query against \`${table}\` — **${s.title}**:\n\n\`\`\`sql\n${s.sql}\n\`\`\`\n\nThe Query tab on this page runs this against the FEVM workspace SQL warehouse via the Statement Execution API. There are ${sampleQueries.length} sample quer${sampleQueries.length === 1 ? "y" : "ies"} pre-loaded.`;
  }

  if (/\b(dashboard|chart|visual|preview)/.test(q) && hasDashboard) {
    return `Yes — **${name}** has a published AI/BI dashboard. Open the **Dashboard** tab on this page; the visuals are pre-built in Databricks and embedded via a plain /embed iframe authenticated by the viewer's workspace SSO, so the chart you see is the chart your analyst sees in the workspace — no drift.`;
  }

  if (/\b(genie|natural.*language|ask.*data|nl.*query)/.test(q) && genie) {
    return `The **Genie** tab opens the **${genie.title}** space, grounded on **${name}** and every product joinable to it. Genie writes the SQL — analysts ask questions like "Which sectors saw the largest 1-week drawdown?" and get back a query and a chart without writing a line of SQL. The space is governed by the same Unity Catalog grants that gate raw table access.`;
  }

  if (/\b(vector|semantic|search|retriev)/.test(q) && hasVS) {
    return `**${name}** has a Databricks Vector Search index over the report text and metadata. Use the **Semantic search** tab to query it from this page, or call the same index from your agents via the managed MCP server. The index is rebuilt automatically when the underlying table changes — no embedding pipeline to maintain.`;
  }

  if (/\b(use case|why|benefit|valuable|useful|good for|business)/.test(q)) {
    const items = (useCases.length ? useCases : benefits).slice(0, 4);
    if (items.length) {
      return `Subscribers typically use **${name}** for:\n\n${items.map((u) => `- ${u}`).join("\n")}`;
    }
  }

  if (/\b(refresh|update|frequency|how often|stale|fresh)/.test(q)) {
    return `**${name}** refreshes ${frequency.toLowerCase()}. It's published from \`${source}\` and currently carries ~${rowCount} rows. Refresh is driven by a Lakeflow pipeline so subscribers don't need any ETL on their side — the table updates in place and downstream Genie / dashboard / VS surfaces follow automatically.`;
  }

  if (/\b(price|cost|pricing|how much|billing|commercial)/.test(q)) {
    return `Pricing for **${name}** is configured per-subscriber via the [Data Bundle Builder](/bundle-builder) — pick columns, row-filter universe, and refresh cadence; the configured bundle gets a quote.`;
  }

  const sourcesSentence = (() => {
    const bits: string[] = [];
    if (sampleQueries.length) bits.push(`${sampleQueries.length} sample SQL`);
    if (concepts.length) bits.push(`${concepts.length} ontology terms`);
    if (joins.length) bits.push(`${joins.length} declared joins`);
    if (genie) bits.push("a Genie space");
    if (hasVS) bits.push("a Vector Search index");
    if (hasDashboard) bits.push("a published dashboard");
    return bits.length ? bits.join(", ") : "the schema and description";
  })();

  return `**${name}** — ${description}\n\nThis page also exposes ${sourcesSentence}, all grounded on the same Unity Catalog table (\`${table}\`). Try one of the suggested prompts on the left to drill into columns, joins, sample SQL, or ontology — or ask me something specific.`;
}

/* ── model detail answer engine ── */

function answerModel(q: string, original: string, ctx: Record<string, unknown>): string {
  const name = ctx.name as string;
  const description = ctx.description as string;
  const methodology = ctx.methodology as string;
  const inputs = ctx.inputs as { name: string; type: string; description: string; example?: string }[];
  const outputs = ctx.outputs as { name: string; type: string; description: string }[];
  const pricing = ctx.pricing as { unit: string; amount: string; note?: string };
  const productionMode = ctx.productionMode as "api" | "clean-room";
  const apiEndpoint = ctx.apiEndpoint as string | undefined;
  const sampleRun = ctx.sampleRun as { inputs: Record<string, unknown>[]; outputs: Record<string, unknown>[] } | null;
  const refreshCadence = ctx.refreshCadence as string;
  const useCases = ctx.useCases as string[];

  if (/\b(input|what.*(supply|provide|send|need.*give))/.test(q)) {
    const rows = inputs.map((c) => `- \`${c.name}\` (${c.type}) — ${c.description}${c.example ? ` (e.g. \`${c.example}\`)` : ""}`).join("\n");
    return `**${name}** takes ${inputs.length} input column${inputs.length === 1 ? "" : "s"}:\n\n${rows}\n\n${
      productionMode === "clean-room"
        ? "In production, you Delta-Share a table with this schema into the Clean Room Helix provisions for your account — your portfolio composition never leaves your side; only the agreed output rows come back."
        : "In production, you POST a JSON array with these fields to the model's HTTPS endpoint with auth, rate limits, and SLA."
    }`;
  }

  if (/\b(output|return|what.*(get|back)|result)/.test(q)) {
    const rows = outputs.slice(0, 12).map((c) => `- \`${c.name}\` (${c.type}) — ${c.description}`).join("\n");
    const more = outputs.length > 12 ? `\n\n…and ${outputs.length - 12} more — full schema in the Outputs section on this page.` : "";
    return `**${name}** returns ${outputs.length} column${outputs.length === 1 ? "" : "s"} per input row:\n\n${rows}${more}`;
  }

  if (/\b(method|how.*(work|calibrat|train|built)|under.*hood|model.*detail)/.test(q)) {
    return `**${name} — methodology**\n\n${methodology}\n\nRefresh cadence: ${refreshCadence}.`;
  }

  if (/\b(clean.*room|private|secure|share|expos|leak|privacy)/.test(q)) {
    if (productionMode === "clean-room") {
      return `**${name}** runs production traffic inside a private Clean Room Helix provisions per subscriber. Your portfolio table is Delta-Shared into that room; the model runs against it server-side; only the agreed output columns come back. The model IP never leaves Helix; your holdings never leave you. As a subscriber you never touch the Databricks workspace UI — Helix wraps the whole flow as a REST API.`;
    }
    return `**${name}** runs via a public REST API — inputs are non-sensitive (public identifiers), so Clean Room isolation isn't required. For sensitive inputs Helix offers a Clean Room variant on request.`;
  }

  if (/\b(api|call|invoke|integrat|curl|http|endpoint|example)/.test(q)) {
    if (apiEndpoint && sampleRun?.inputs?.length) {
      const sampleIn = JSON.stringify(sampleRun.inputs.slice(0, 2), null, 2);
      return `Here's a starter integration for **${name}**:\n\n\`\`\`bash\ncurl -X POST https://helix.ai${apiEndpoint} \\\n  -H "Authorization: Bearer $HELIX_TOKEN" \\\n  -H "Content-Type: application/json" \\\n  -d '${sampleIn.replace(/\n/g, "\\n")}'\n\`\`\`\n\nThe **Try-It** widget on this page calls the same endpoint with the inputs you type in.`;
    }
    return `**${name}** is invoked via a Helix-hosted REST endpoint. The **Try-It** widget on this page lets you call it with a small JSON payload to validate inputs/outputs before going to production.`;
  }

  if (/\b(price|cost|how much|billing|pricing|commercial|charge)/.test(q)) {
    return `**${name}** — **${pricing.amount}** ${pricing.unit}.${pricing.note ? `\n\n${pricing.note}` : ""}\n\nUsage is metered per invocation; an audit log captures inputs, outputs, latency, and billing per row.`;
  }

  if (/\b(use case|why|good for|useful|valuable|when.*use|business)/.test(q) && useCases.length) {
    return `Subscribers typically use **${name}** for:\n\n${useCases.slice(0, 4).map((u) => `- ${u}`).join("\n")}`;
  }

  return `**${name}** — ${description}\n\nAsk me about the inputs you need to supply, what columns come back, how the model is calibrated, the Clean Room flow, or pricing — or click one of the suggested prompts on the left.`;
}

/* ── catalog answer engines ── */

function answerProductCatalog(q: string, original: string, ctx: Record<string, unknown>): string {
  const products = (ctx.products as CatalogProduct[]) ?? [];
  if (/\b(genie|natural.*language)/.test(q)) {
    const withGenie = products.filter((p) => p.hasGenie);
    return `${withGenie.length} of ${products.length} products have a Genie space attached:\n\n${withGenie.map((p) => `- [**${p.name}**](${p.href}) — ${truncate(p.description, 120)}`).join("\n")}\n\nClick any to open its detail page and try the Genie tab.`;
  }
  if (/\b(vector|semantic|research|unstructured)/.test(q)) {
    const withVS = products.filter((p) => p.hasVectorSearch);
    if (withVS.length) {
      return `Helix has ${withVS.length} unstructured product${withVS.length === 1 ? "" : "s"} with a Vector Search index:\n\n${withVS.map((p) => `- [**${p.name}**](${p.href}) — ${truncate(p.description, 140)}`).join("\n")}\n\nOpen one to try semantic search from the **Semantic search** tab.`;
    }
  }
  if (/\b(domain|category|how.*organized)/.test(q)) {
    const domains = Array.from(new Set(products.flatMap((p) => p.domains))).sort();
    const byDomain = domains
      .map((d) => {
        const ps = products.filter((p) => p.domains.includes(d));
        return `- **${d}** — ${ps.length} product${ps.length === 1 ? "" : "s"}: ${ps
          .slice(0, 3)
          .map((p) => `[${p.name}](${p.href})`)
          .join(", ")}${ps.length > 3 ? `, +${ps.length - 3} more` : ""}`;
      })
      .join("\n");
    return `Helix products are organized across ${domains.length} domains:\n\n${byDomain}`;
  }
  if (/\b(how many|count|list)/.test(q)) {
    return `Helix has **${products.length}** governed datasets across ${new Set(products.flatMap((p) => p.domains)).size} domains. Ask me what's best for a specific use case ("recommend datasets for an ESG dashboard"), or [browse the catalog](/products). For services you call against your data, see [/models](/models).`;
  }
  return `You're on the [Datasets](/products) catalog — ${products.length} governed datasets across ${new Set(products.flatMap((p) => p.domains)).size} domains. These are tables you query directly. Tell me what you're building and I'll recommend a starting set; or ask "take me to <name>" to jump straight to a dataset. For models you call against your data (Analytical Models, Enrichment Services), see [/models](/models).`;
}

function answerModelCatalog(q: string, original: string, ctx: Record<string, unknown>): string {
  const models = (ctx.models as CatalogModel[]) ?? [];
  if (/\b(clean.*room|private|secure)/.test(q)) {
    const cr = models.filter((m) => m.productionMode === "clean-room");
    return `${cr.length} of ${models.length} models support Clean Room execution for sensitive inputs:\n\n${cr.map((m) => `- [**${m.name}**](${m.href}) — ${truncate(m.tagline, 140)}`).join("\n")}`;
  }
  if (/\b(category|categori|how.*organized)/.test(q)) {
    const cats = Array.from(new Set(models.map((m) => m.category))).sort();
    const byCat = cats
      .map((c) => {
        const ms = models.filter((m) => m.category === c);
        return `- **${c}** — ${ms.map((m) => `[${m.name}](${m.href})`).join(", ")}`;
      })
      .join("\n");
    return `Helix models sit in ${cats.length} categories:\n\n${byCat}`;
  }
  const analytical = models.filter((m) => m.category !== "Enrichment").length;
  const enrichment = models.filter((m) => m.category === "Enrichment").length;
  return `You're on the [Models](/models) catalog — ${analytical} Analytical Model${analytical === 1 ? "" : "s"} (Climate VaR, factor risk, ESG forward scoring) + ${enrichment} Enrichment Service${enrichment === 1 ? "" : "s"} (append reference columns to your holdings). Both are services you CALL against your data; for raw tables you query, see [/products](/products). Tell me what you're enriching or measuring and I'll point you at the right one.`;
}

function answerGeneric(q: string, original: string, ctx: Record<string, unknown>): string {
  const label = ctx.label as string;
  const description = (ctx.description as string) || "";
  const products = (ctx.products as CatalogProduct[]) ?? [];
  const models = (ctx.models as CatalogModel[]) ?? [];

  if (/\b(what.*(do|offer|have|sell)|catalog|inventory|products.*offer)/.test(q)) {
    const sample = products.slice(0, 4);
    return `Helix publishes **${products.length}** governed data products and **${models.length}** analytical models. A few highlights:\n\n${sample
      .map((p) => `- [**${p.name}**](${p.href}) — ${truncate(p.description, 120)}`)
      .join("\n")}\n\nAsk "recommend data for X" or "take me to <name>".`;
  }
  if (/\b(model|enrichment|risk.*model)/.test(q)) {
    return `Helix has **${models.length}** analytical models. Browse them at [/models](/models), or tell me what you're enriching ("I'm building an ESG dashboard") and I'll point you at the right one.`;
  }
  if (/\b(use case|family|bundle)/.test(q)) {
    const useCases = (ctx.useCases as CatalogUseCase[]) ?? [];
    return `Helix has ${useCases.length} pre-bundled use cases — Genie + dashboard + joined product family:\n\n${useCases.map((u) => `- [**${u.title}**](${u.href}) — ${truncate(u.blurb, 140)}`).join("\n")}`;
  }
  return `You're on **${label}**. ${description}\n\nI'm grounded on Helix's full catalog (${products.length} products, ${models.length} models). Try one of the suggested prompts on the left, ask "what data for X", or say "take me to <name>".`;
}

function matchConcept(
  original: string,
  concepts: { term: string; definition: string; aka?: string[]; source?: string }[],
): { term: string; definition: string; aka?: string[]; source?: string } | null {
  if (!concepts.length) return null;
  const q = original.toLowerCase();
  const quoted = q.match(/["'`]([^"'`]+)["'`]/);
  if (quoted) {
    const needle = quoted[1].trim();
    const direct = concepts.find(
      (c) => c.term.toLowerCase() === needle || c.aka?.some((a) => a.toLowerCase() === needle),
    );
    if (direct) return direct;
  }
  const definePat = q.match(/(?:what (?:is|does)|define|explain|meaning of)\s+([^?.]+)/);
  if (definePat) {
    const needle = definePat[1].trim().replace(/\s+(?:mean|stand for)$/, "");
    const direct = concepts.find(
      (c) => needle.includes(c.term.toLowerCase()) || c.aka?.some((a) => needle.includes(a.toLowerCase())),
    );
    if (direct) return direct;
  }
  return (
    concepts.find(
      (c) => q.includes(c.term.toLowerCase()) || c.aka?.some((a) => q.includes(a.toLowerCase())),
    ) ?? null
  );
}
