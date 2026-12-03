/**
 * Mock audit events modeled after Unity Catalog `system.access.audit`. Real
 * deployment would query system tables directly; this generator produces
 * deterministic events at module load so the demo is stable across renders.
 *
 * Schema deliberately mirrors UC audit columns: event_time, user_identity,
 * action_name, source_ip, request_params, response, audit_level.
 */
import { PRODUCTS } from "@/lib/products";

export type AuditAction =
  | "executeQuery"
  | "vectorSearchQuery"
  | "mcpToolCall"
  | "deltaShareRead"
  | "getTable"
  | "getCatalog"
  | "agentDockChat"
  | "agentInlineTile"
  | "agentRouting"
  | "knowledgeAssistantQuery";

export type AuditEvent = {
  id: string;
  /** ISO timestamp. */
  eventTime: string;
  /** Subscriber email. */
  user: string;
  /** Subscriber organization. */
  org: string;
  /** UC action name. */
  action: AuditAction;
  /** Fully-qualified UC object touched. */
  target: string;
  /** Source IP of the request. */
  sourceIp: string;
  /** Geo (derived from sourceIp). */
  country: string;
  /** Number of rows returned. */
  rowCount: number;
  /** Elapsed wall time in ms. */
  elapsedMs: number;
  /** Auth context — pat | oauth | obo | service_principal. */
  authMode: "PAT" | "OAuth" | "OBO" | "SPN";
  /** Granted share name (delta sharing). */
  share?: string;
  /** Snippet of the SQL (first ~100 chars). */
  snippet?: string;
};

const SUBSCRIBERS = [
  { org: "Acme Asset Management",    user: "lina.park@acme-am.com",       country: "US" },
  { org: "Helios Capital Partners",  user: "marcus.feld@helios-cap.com",  country: "US" },
  { org: "Beacon Hill Pension Fund", user: "sarah.koh@beaconhill.gov",    country: "US" },
  { org: "Aurora Insurance",         user: "rasmus.berg@aurora-ins.eu",   country: "DE" },
  { org: "Tokyo Sumitomo Trust",     user: "h.tanaka@tst-jp.com",         country: "JP" },
  { org: "Compass Wealth Advisors",  user: "diana.singh@compass-wa.com",  country: "UK" },
  { org: "Northgate Mutual",         user: "rebecca.liu@northgate.com",   country: "US" },
];

const IP_BY_COUNTRY: Record<string, string[]> = {
  US: ["52.84.142.10",  "34.218.7.99",   "3.215.18.221", "44.196.91.7", "18.236.142.55"],
  DE: ["18.193.110.42", "3.66.85.17",    "52.59.224.118"],
  JP: ["13.230.41.5",   "18.181.5.62",   "52.193.224.91"],
  UK: ["18.130.21.7",   "3.10.156.220",  "35.176.4.59"],
};

const ACTIONS: { action: AuditAction; weight: number }[] = [
  { action: "executeQuery",            weight: 38 },
  { action: "vectorSearchQuery",       weight: 12 },
  { action: "mcpToolCall",             weight: 15 },
  { action: "deltaShareRead",          weight: 8  },
  { action: "getTable",                weight: 2  },
  { action: "getCatalog",              weight: 1  },
  // Helix AI surface — interactions through the dock + inline agent tiles.
  // The supervisor routes every turn; the dock + tiles fire user-visible
  // conversations; the KA serves cited research synthesis.
  { action: "agentDockChat",           weight: 9  },
  { action: "agentInlineTile",         weight: 9  },
  { action: "agentRouting",            weight: 4  },
  { action: "knowledgeAssistantQuery", weight: 2  },
];

// Inline-agent tile invocations that synthetic events use as their
// "snippet" — these are the named agents on /companies, /research, etc.
const INLINE_AGENTS = [
  "Profiler",
  "Movers",
  "Factor Lens",
  "ESG Lens",
  "Research Link",
  "Holdings",
  "Risk Reviewer",
  "Peer Comp",
  "Next Steps",
  "Ask",
];

// User-style questions seen in the dock — what the audit row would store
// as the prompt for chat / KA events. Real implementation reads these
// from helix_chat.messages in Lakebase.
const AI_PROMPTS = [
  "What does our research say about US bank earnings?",
  "Compare YTD returns for IT and Energy sectors",
  "How did the 2s10s spread move last week?",
  "Which S&P 500 names have the highest carbon intensity?",
  "Summarize the Research Library on climate transition risk",
  "Show ESG letters for the top 10 holdings in our model portfolio",
  "Which DFAST scenario stresses regional banks the most?",
  "List recent notes that mention NVDA",
  "Plot HY vs IG OAS over 6 months",
  "What are MSFT's top 3 institutional holders?",
];

// Which engine the supervisor routed to — surfaces as the `target` column
// for agentDockChat / agentInlineTile / knowledgeAssistantQuery events.
const MAS_ENGINES = [
  "equity_markets_genie",
  "bond_risk_genie",
  "stress_testing_genie",
  "research_genie",
  "research_ka",
];

// SQL snippets that look realistic — randomly assigned to executeQuery events.
const SNIPPETS = [
  "SELECT sector, COUNT(*) FROM equity_universe GROUP BY sector ORDER BY 2 DESC",
  "SELECT ticker, adj_close FROM equity_prices_daily WHERE date >= current_date() - INTERVAL 30 DAY",
  "WITH ytd AS (SELECT * FROM equity_prices_daily WHERE date >= date_trunc('YEAR', current_date()))…",
  "SELECT * FROM fred_series WHERE series_id IN ('DGS10','DGS2') ORDER BY date DESC LIMIT 250",
  "SELECT b.name, SUM(f.value) FROM bank_universe b JOIN bank_financials_quarterly f USING (ticker)…",
  "SELECT * FROM bond_etf_universe WHERE asset_class = 'High Yield'",
  "SELECT date, value FROM fred_series WHERE series_id = 'T10Y2Y' ORDER BY date DESC",
  "SELECT u.sector, SUM(c.dividends) FROM corporate_actions c JOIN equity_universe u USING (ticker)…",
  "SELECT scenario, quarter_offset, value FROM macro_scenarios WHERE series_id = 'UNRATE'",
];

const MCP_TOOLS = [
  "execute_sql",
  "list_tables",
  "get_schema",
  "vector_search",
  "describe_table",
];

const VS_QUERIES = [
  "yield curve inversion and recession risk",
  "AI infrastructure spend and concentration",
  "DFAST severely adverse scenario for regional banks",
  "biodiversity and TNFD financial materiality",
  "renewable energy and IRA policy outlook",
  "credit spreads late cycle",
  "tariff regime goods inflation",
  "GSIB capital framework changes",
];

// Pseudo-random number generator seeded by a string.
function makeRng(seed: string): () => number {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return () => {
    h ^= h << 13;
    h ^= h >>> 17;
    h ^= h << 5;
    return ((h >>> 0) % 1_000_000) / 1_000_000;
  };
}

function pickWeighted<T>(
  items: { value: T; weight: number }[] | { action: AuditAction; weight: number }[],
  rng: () => number,
): T {
  const list = items as { value: T; weight: number }[];
  const total = list.reduce((s, i) => s + i.weight, 0);
  let r = rng() * total;
  for (const it of list) {
    r -= it.weight;
    if (r <= 0) return it.value;
  }
  return list[0].value;
}

function targetFor(action: AuditAction, rng: () => number): string {
  if (action === "vectorSearchQuery") {
    return "analyst_reports_idx";
  }
  if (action === "mcpToolCall") {
    // Vector Search + UC Functions are the managed MCP surfaces (Genie spaces
    // aren't MCP for built-on; they go through the Conversation API).
    return rng() < 0.5
      ? "/api/2.0/mcp/vector-search/<index>"
      : "/api/2.0/mcp/uc-functions/<function>";
  }
  if (action === "agentDockChat" || action === "agentInlineTile") {
    return MAS_ENGINES[Math.floor(rng() * MAS_ENGINES.length)];
  }
  if (action === "agentRouting") {
    return "helix-ai-supervisor";
  }
  if (action === "knowledgeAssistantQuery") {
    return "helix-research-ka";
  }
  const product = PRODUCTS[Math.floor(rng() * PRODUCTS.length)];
  return product.table;
}

function isAgentAction(a: AuditAction): boolean {
  return (
    a === "agentDockChat" ||
    a === "agentInlineTile" ||
    a === "agentRouting" ||
    a === "knowledgeAssistantQuery"
  );
}

function buildEvents(): AuditEvent[] {
  const rng = makeRng("helix-audit-v4");
  // Anchor to the top of the current hour so events read as "the last
  // 30 days" whenever the demo runs, and server + client builds agree.
  const now = Math.floor(Date.now() / 3_600_000) * 3_600_000;
  const eventsToGenerate = 160;
  const events: AuditEvent[] = [];

  for (let i = 0; i < eventsToGenerate; i++) {
    // Last 30 days, weighted toward more recent (skew with rng^2).
    const skew = Math.pow(rng(), 2);
    const minutesAgo = Math.floor(skew * 30 * 24 * 60);
    const eventTime = new Date(now - minutesAgo * 60_000).toISOString();

    const subscriber = SUBSCRIBERS[Math.floor(rng() * SUBSCRIBERS.length)];
    const action = pickWeighted(
      ACTIONS.map((a) => ({ value: a.action, weight: a.weight })),
      rng,
    );
    const target = targetFor(action, rng);
    const ipPool = IP_BY_COUNTRY[subscriber.country] ?? IP_BY_COUNTRY.US;
    const sourceIp = ipPool[Math.floor(rng() * ipPool.length)];

    const rowCount =
      action === "vectorSearchQuery"
        ? 5 + Math.floor(rng() * 5)
        : action === "deltaShareRead"
          ? 10_000 + Math.floor(rng() * 200_000)
          : isAgentAction(action)
            ? 0
            : Math.floor(rng() * 5_000) + 10;
    const elapsedMs =
      action === "vectorSearchQuery"
        ? 80 + Math.floor(rng() * 220)
        : action === "mcpToolCall"
          ? 200 + Math.floor(rng() * 800)
          : action === "agentDockChat"
            ? 1_400 + Math.floor(rng() * 3_600) // 1.4s – 5s end-to-end MAS turn
            : action === "agentInlineTile"
              ? 900 + Math.floor(rng() * 2_400) // 0.9s – 3.3s tile fire
              : action === "knowledgeAssistantQuery"
                ? 1_100 + Math.floor(rng() * 2_600) // 1.1s – 3.7s KA synthesis
                : action === "agentRouting"
                  ? 120 + Math.floor(rng() * 380) // 120 – 500ms supervisor decision
                  : 300 + Math.floor(rng() * 4_500);

    const authMode: AuditEvent["authMode"] =
      action === "mcpToolCall"
        ? "OAuth"
        : action === "deltaShareRead"
          ? "SPN"
          : isAgentAction(action)
            ? "OBO"
            : rng() < 0.3
              ? "OBO"
              : "OAuth";

    const snippet =
      action === "executeQuery"
        ? SNIPPETS[Math.floor(rng() * SNIPPETS.length)]
        : action === "vectorSearchQuery"
          ? VS_QUERIES[Math.floor(rng() * VS_QUERIES.length)]
          : action === "mcpToolCall"
            ? MCP_TOOLS[Math.floor(rng() * MCP_TOOLS.length)]
            : action === "agentDockChat" || action === "knowledgeAssistantQuery"
              ? AI_PROMPTS[Math.floor(rng() * AI_PROMPTS.length)]
              : action === "agentInlineTile"
                ? `${INLINE_AGENTS[Math.floor(rng() * INLINE_AGENTS.length)]} (auto-fired)`
                : action === "agentRouting"
                  ? `routed → ${MAS_ENGINES[Math.floor(rng() * MAS_ENGINES.length)]}`
                  : undefined;

    events.push({
      id: `evt_${i.toString(36).padStart(5, "0")}`,
      eventTime,
      user: subscriber.user,
      org: subscriber.org,
      action,
      target,
      sourceIp,
      country: subscriber.country,
      rowCount,
      elapsedMs,
      authMode,
      share:
        action === "deltaShareRead" || action === "executeQuery"
          ? `helix_share_${subscriber.org.toLowerCase().replace(/[^a-z]+/g, "_").replace(/^_|_$/g, "")}`
          : undefined,
      snippet,
    });
  }

  return events.sort((a, b) => b.eventTime.localeCompare(a.eventTime));
}

export const AUDIT_EVENTS = buildEvents();

export function getSubscriberList(): { org: string; events: number }[] {
  const counts = new Map<string, number>();
  for (const e of AUDIT_EVENTS) {
    counts.set(e.org, (counts.get(e.org) ?? 0) + 1);
  }
  return [...counts.entries()]
    .map(([org, events]) => ({ org, events }))
    .sort((a, b) => b.events - a.events);
}

export function getActionList(): { action: AuditAction; events: number }[] {
  const counts = new Map<AuditAction, number>();
  for (const e of AUDIT_EVENTS) {
    counts.set(e.action, (counts.get(e.action) ?? 0) + 1);
  }
  return [...counts.entries()]
    .map(([action, events]) => ({ action, events }))
    .sort((a, b) => b.events - a.events);
}
