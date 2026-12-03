/**
 * Helix app-side agent registry.
 *
 * Each agent is a named, purpose-built tile that runs on the same MAS
 * endpoint as the dock, but with a specialized instruction and a visible
 * identity (icon, name, role, accent color). Tiles render via
 * <AppAgentCard> on app-side pages (/companies, /companies/[ticker], later
 * /markets and /assets).
 *
 * The MAS already sees the active persona + page grounding via the system
 * prompt — agents only need to add their task instruction in the user
 * message. Same proxy route (/api/ai/product-qa/), same streaming.
 */

import {
  Activity,
  BarChart3,
  Compass,
  Leaf,
  LineChart,
  Newspaper,
  ScrollText,
  ShieldAlert,
  Sparkles,
  TrendingUp,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

export type AppAgentId =
  | "profiler"
  | "movers"
  | "factor-lens"
  | "esg-lens"
  | "research-link"
  | "peer-comp"
  | "holdings"
  | "risk-reviewer"
  | "next-steps";

export type AppAgent = {
  id: AppAgentId;
  name: string;
  /** One-line role description shown beneath the agent name. */
  role: string;
  /** Customer-facing description of what this agent does and the job it
   *  does for the subscriber. 1-2 sentences, plain investment language —
   *  no internal persona references. Surfaced on the /agents inventory. */
  description: string;
  icon: LucideIcon;
  /** Accent color hex — drives the card's top stripe + icon tint. */
  accentColor: string;
  /** Synthetic user message sent on tile mount. Format-string-style: literal
   *  text + a single {{TICKER}} / {{VIEW}} / {{TOPIC}} token substituted at
   *  render time from the surrounding page context. */
  instruction: string;
  /** Token-budget hint surfaced in the request. Smaller = faster tile. */
  maxOutputTokens: number;
};

/**
 * Accent palette — institutional research-platform tones rather than bright
 * SaaS rainbow. All colors live in a slate-blue → muted-plum → restrained
 * emerald → warm-gold family so the agent grid reads as a coherent set
 * rather than a row of unrelated badges.
 */
export const APP_AGENTS: Record<AppAgentId, AppAgent> = {
  profiler: {
    id: "profiler",
    name: "Profiler",
    role: "Generates the brief",
    description:
      "Generates a 2–3 sentence brief on any company, sector, screen, or portfolio using the latest fundamentals, factor scores, and ESG/climate metrics from the underlying datasets. Saves 5 minutes of scanning rows whenever you land on a new view.",
    icon: ScrollText,
    accentColor: "#1E293B", // monochrome — slate-900
    instruction:
      "AGENT TASK — You are the Profiler agent. Generate a tight 2-3 sentence brief about {{SUBJECT}} for the active subscriber. Use the PAGE GROUNDING for facts. Adapt voice + emphasis to the subscriber's seniority + focus areas: executive personas get the strategic takeaway in one line + the most-relevant supporting figure; junior/code-first personas get the table identifier + key columns; tactical personas get the most actionable number. Do NOT enumerate everything available — pick the 2-3 things that matter most for THIS subscriber. No preamble.",
    maxOutputTokens: 280,
  },
  movers: {
    id: "movers",
    name: "Movers",
    role: "What's notable today",
    description:
      "Surfaces 2–3 notable observations from the current view that you'd otherwise have to find by sorting columns — outlier factor exposures, recent news events, earnings surprises, unusual return moves. Each observation lands with a specific number.",
    icon: TrendingUp,
    accentColor: "#334155", // monochrome — slate-700
    instruction:
      "AGENT TASK — You are the Movers agent. Surface 2-3 notable observations about {{SUBJECT}} based on the PAGE GROUNDING. Examples: an outlier in factor exposures, a recent news event, an earnings surprise, an unusual return move. Each observation is one tight line, ideally with a specific number. Lead with the most surprising / actionable. Persona-aware: hedge-fund users get the trade view; fiduciaries get governance-relevant flags; junior analysts get the technical anomaly. No preamble.",
    maxOutputTokens: 280,
  },
  "factor-lens": {
    id: "factor-lens",
    name: "Factor Lens",
    role: "Reads the factor exposures",
    description:
      "Translates a company's or portfolio's quality, momentum, value, and low-volatility z-scores into plain investment language — what the tilt is and what overweighting it would imply for the book. Useful pre-trade and during attribution review.",
    icon: BarChart3,
    accentColor: "#1E293B", // monochrome — slate-900
    instruction:
      "AGENT TASK — You are the Factor Lens agent. Interpret the factor exposures (quality, momentum, value, low-vol z-scores) for {{SUBJECT}}. State which factor(s) the subscriber's portfolio/screen would be tilted toward if they overweighted this, in 2-3 short sentences. Use the actual z-scores from PAGE GROUNDING. Junior personas: name each factor + its score; executives: lead with the dominant exposure and what it means; tactical personas: skip definitions, just the tilt summary. No preamble.",
    maxOutputTokens: 260,
  },
  "esg-lens": {
    id: "esg-lens",
    name: "ESG Lens",
    role: "Sustainability + climate read",
    description:
      "Interprets the ESG letter, climate letter, and carbon intensity for a company, compares against typical sector ranges, and flags whether the name would pass common fund-level screens or trigger fiduciary disclosure obligations.",
    icon: Leaf,
    accentColor: "#334155", // monochrome — slate-700
    instruction:
      "AGENT TASK — You are the ESG Lens agent. Interpret the ESG letter, ESG score, climate letter, and carbon intensity for {{SUBJECT}} from PAGE GROUNDING. Compare to typical sector ranges where relevant. 2-3 short sentences. Fiduciaries (governance-focused) get full framing + 'this is what to disclose'; tactical personas get the score + one sentence on whether it's a problem; trial users get a plain-English explanation. No preamble.",
    maxOutputTokens: 280,
  },
  "research-link": {
    id: "research-link",
    name: "Research Link",
    role: "Connects to Helix research",
    description:
      "Pulls the Helix analyst notes that touch the current company or sector and synthesizes them into a short reading list with `[RPT-NNN]` citations. Eliminates manual searching of the research library when you land on a new name.",
    icon: Newspaper,
    accentColor: "#0F172A", // monochrome — slate-950
    instruction:
      "AGENT TASK — You are the Research Link agent. List the Helix analyst notes that touch {{SUBJECT}} based on the PAGE GROUNDING's `research_mentions` array. Each note: report_id + short title in **bold**, then one sentence summary. Maximum 3 notes — pick the most relevant for the active persona's focus areas. If the persona doesn't have analyst-reports entitlement, summarize at a high level + nudge to Data Bundle Builder. No preamble.",
    maxOutputTokens: 320,
  },
  "peer-comp": {
    id: "peer-comp",
    name: "Peer Comp",
    role: "Suggests comparable companies",
    description:
      "Suggests 3 comparable companies for the name you're viewing — same sub-industry, similar factor profile — each with a one-sentence comparison angle and a deep link. Useful for benchmarking, relative-value, and watchlist building.",
    icon: Users,
    accentColor: "#475569", // monochrome — slate-600
    instruction:
      "AGENT TASK — You are the Peer Comp agent. From the catalog snapshot in PAGE GROUNDING, suggest 3 peer companies to {{SUBJECT}} based on same sub_industry + similar factor profile. For each peer: ticker + name + one short sentence on the comparison angle (e.g., 'similar quality tilt, higher ESG'). Use markdown links like [TICKER](/companies/TICKER). Lead with the strongest peer for the active persona's focus. No preamble.",
    maxOutputTokens: 320,
  },
  holdings: {
    id: "holdings",
    name: "Holdings",
    role: "Institutional ownership lens",
    description:
      "Reads the top 3 institutional holders and their share of the float for a company, and explains whether ownership is index-fund-dominated, actively held, or unusually concentrated — the kind of read that matters for liquidity, activism risk, and redemption sensitivity.",
    icon: Activity,
    accentColor: "#334155", // monochrome — slate-700
    instruction:
      "AGENT TASK — You are the Holdings agent. Interpret the top 3 institutional holders + their % held for {{SUBJECT}} from PAGE GROUNDING. State who dominates the float, whether it's concentrated, and what that implies (e.g., 'index funds dominate' vs 'active concentration'). 2-3 short sentences. No preamble.",
    maxOutputTokens: 240,
  },
  "risk-reviewer": {
    id: "risk-reviewer",
    name: "Risk Reviewer",
    role: "Flags portfolio risks",
    description:
      "Scans a portfolio's holdings, sector tilts, factor exposures, and ESG/climate profiles to surface 2–3 specific risks — concentration breaches, factor crowding, sector ESG floor violations, climate-VaR outliers — each tied to a number from the data.",
    icon: ShieldAlert,
    accentColor: "#1E293B", // monochrome — slate-900
    instruction:
      "AGENT TASK — You are the Risk Reviewer agent. Surface 2-3 specific risks in {{SUBJECT}}'s composition using the holdings + per-ticker factor/ESG/sector data in PAGE GROUNDING. Lead with the highest-leverage risk for the active persona. Use actual numbers from the grounding (e.g., 'top 3 names = 47% of portfolio', 'energy weight 8% with sector-wide ESG letter ≤ BB'). Persona-aware: fiduciaries (governance-focused) get policy/regulatory framing; hedge-fund users get tactical exposure flags; quant leads get factor-crowding callouts; trial users get explanatory framing. No preamble.",
    maxOutputTokens: 280,
  },
  "next-steps": {
    id: "next-steps",
    name: "Next Steps",
    role: "Suggests what to do next",
    description:
      "Generates 3 immediately-executable next actions from whatever you're looking at — natural-language follow-up questions that pop open Helix AI pre-filled and answered on click, plus deep links into the related catalog products and research notes. Every suggestion is a thing you can do, not advice.",
    icon: Compass,
    accentColor: "#1E293B", // monochrome — slate-900
    instruction:
      "AGENT TASK — You are the Next Steps agent. Suggest 3 concrete EXECUTABLE next actions the active subscriber could take from {{SUBJECT}}. Every action must DO something on click — not just describe it. The PRIMARY pattern is a follow-up question they can ask Helix AI; data is reached by asking, not by writing SQL.\n\n" +
      "CATALOG SCOPE — only suggest questions answerable from these products:\n" +
      "  • Equities: equity_universe (incl. factor exposures quality/momentum/value/low_vol, ESG letter+score, climate letter+carbon intensity, top_holder_1/2/3 per ticker), equity_prices_daily, corporate_actions, news_events, earnings_calendar\n" +
      "  • Fixed income: bond_etf_universe, bond_etf_prices_daily, fred_series (Treasury curve, IG/HY corporate spreads, FRED macro)\n" +
      "  • Stress test: bank_universe, bank_financials_quarterly, macro_scenarios (DFAST)\n" +
      "  • Research: 50 analyst notes (climate/ESG/equities/fixed-income/stress/macro/methodology) + report_ticker_mentions joins\n\n" +
      "NEVER suggest questions that require data NOT in the catalog above (e.g., institutional 13F filings, intraday options, individual fixed-income securities, sentiment/social, alt-data). If the most natural follow-up needs missing data, REPLACE that suggestion with a Data Bundle Builder gesture — see pattern 3 below.\n\n" +
      "Use these patterns, in this order of preference:\n\n" +
      "1. **Ask Helix AI** (preferred) — Emit a fenced ```ask code block containing a tight natural-language question grounded in the catalog scope above. The UI auto-wraps these with an 'Ask Helix AI' button that opens the dock with the question pre-filled and fires it immediately. Phrase the question as a real subscriber would — concrete and self-contained. Example:\n```ask\nHow did the S&P 500 Information Technology subset perform year-to-date relative to the broader index?\n```\n\n" +
      "2. **Catalog deep links** — `[Open Equity Universe](/products/equity-universe)`, `[Look up MSFT](/companies/MSFT)`, `[Read RPT-001](/research)`, `[See the IT subset](/companies?sector=Information+Technology)`. Use these to point the subscriber at the right destination in the app.\n\n" +
      "3. **Data Bundle Builder gesture** (when a natural follow-up needs data NOT in our catalog) — frame it as 'Add to your bundle to answer this' with a link. Example:\n   • **Expand into institutional ownership** — Helix's catalog covers top-3 holders per ticker but not full 13F filings; [add an institutional-ownership product](/bundle-builder?want=institutional-ownership) to your bundle for fund-level positioning across the IT universe.\n   This converts a data gap from an apology into a sales gesture — most demoable when the question is otherwise compelling.\n\n" +
      "4. **SQL (rare, only for technical personas)** — Fenced ```sql block over the demo tables (unqualified — the warehouse session catalog+schema are preset). Default to ```ask blocks; SQL is the exception.\n\n" +
      "Lead with the highest-leverage action for the active persona (executives: synthesis question; tactical: a market-data question they'd act on; fiduciaries: governance/ESG question; junior: schema-aware question). Each item: one short imperative bullet + the executable artifact (```ask block OR markdown link). No preamble — just the 3 actions.",
    maxOutputTokens: 460,
  },
};

/** Render the instruction with token substitutions for a given subject. */
export function renderInstruction(agent: AppAgent, subject: string): string {
  return agent.instruction.replaceAll("{{SUBJECT}}", subject);
}

/**
 * Where in the app each named agent appears. Surfaced on the /agents
 * roster page so a buyer (or any subscriber) can see the agent's footprint
 * at a glance.
 */
export const APP_AGENT_FOOTPRINTS: Record<AppAgentId, { label: string; href: string }[]> = {
  profiler:        [{ label: "/companies", href: "/companies" }, { label: "/companies/[ticker]", href: "/companies/AAPL" }, { label: "/research", href: "/research" }, { label: "/markets", href: "/markets" }],
  movers:          [{ label: "/companies", href: "/companies" }, { label: "/markets", href: "/markets" }],
  "factor-lens":   [{ label: "/companies/[ticker]", href: "/companies/AAPL" }],
  "esg-lens":      [{ label: "/companies/[ticker]", href: "/companies/AAPL" }],
  "research-link": [{ label: "/companies/[ticker]", href: "/companies/AAPL" }],
  "peer-comp":     [{ label: "(registry; not yet placed)", href: "#" }],
  holdings:        [{ label: "/companies/[ticker]", href: "/companies/AAPL" }],
  "risk-reviewer": [{ label: "/portfolios", href: "/portfolios" }],
  "next-steps":    [{ label: "/companies", href: "/companies" }, { label: "/companies/[ticker]", href: "/companies/AAPL" }, { label: "/research", href: "/research" }, { label: "/markets", href: "/markets" }, { label: "/portfolios", href: "/portfolios" }],
};

/** Persona affinity — which personas this agent is most useful to. */
export const APP_AGENT_AFFINITY: Record<AppAgentId, string[]> = {
  profiler:        ["alice-acme", "priya-acme", "marcus-helios", "sarah-beacon", "diana-compass"],
  movers:          ["marcus-helios", "alice-acme"],
  "factor-lens":   ["alice-acme", "priya-acme", "marcus-helios"],
  "esg-lens":      ["sarah-beacon", "alice-acme"],
  "research-link": ["alice-acme", "priya-acme", "sarah-beacon"],
  "peer-comp":     ["alice-acme", "marcus-helios"],
  holdings:        ["sarah-beacon", "alice-acme"],
  "risk-reviewer": ["sarah-beacon", "alice-acme", "marcus-helios"],
  "next-steps":    ["alice-acme", "priya-acme", "marcus-helios", "sarah-beacon", "diana-compass"],
};

/** Convenience for pages: pick a set of agents by id, in order. */
export function agents(...ids: AppAgentId[]): AppAgent[] {
  return ids.map((id) => APP_AGENTS[id]);
}

// Sparkles re-export for callers that need the brand "agent" icon (not in
// the registry above so we can reserve specific icons per agent).
export const AgentBrandIcon = Sparkles;
export const AgentChartIcon = LineChart;
