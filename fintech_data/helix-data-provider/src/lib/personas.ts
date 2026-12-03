/**
 * Subscriber personas — the fake-account identities the demo can switch
 * between. The Demo Setup gear in the topbar lets the presenter pick one,
 * and the Account avatar reflects the current choice.
 *
 * Each persona carries:
 *   - identity (name, org, role, country) — display
 *   - entitlements — product ids the persona has subscribed to; /licenses
 *     and /audit pages filter to these
 *   - BEHAVIORAL profile (focusAreas, style, aiPersonaBrief, seniority) —
 *     drives how the Helix AI dock adapts: suggested prompts vary by
 *     persona, the MAS sees persona context in its system prompt, and the
 *     supervisor adjusts tone, routes around entitlements with upsell
 *     cues, and surfaces focus-area-aligned recommendations.
 *
 * Entitlements stay loose for Trial personas and broad for Enterprise so
 * the persona switch visibly changes what the app surfaces.
 */

export type SubscriberTier = "Enterprise" | "Standard" | "Trial";

export type PersonaSeniority = "junior" | "senior" | "executive";

export type Persona = {
  id: string;
  firstName: string;
  lastName: string;
  email: string;
  org: string;
  /** Job title rendered in the Account menu. */
  role: string;
  country: string;
  tier: SubscriberTier;
  segment: string;
  /** Where they sit in their org. Drives whether the AI defaults to strategic
   *  syntheses (executive/senior) or concrete columns + sample SQL (junior). */
  seniority: PersonaSeniority;
  /** Tailwind-friendly avatar background (hex). Used for the avatar circle in the topbar. */
  avatarColor: string;
  /** Product ids this persona has subscribed to. */
  entitlements: string[];
  /** Topical interests the AI should bias toward in recommendations + framing. */
  focusAreas: string[];
  /** One-line description of preferred answer style. */
  style: string;
  /** Multi-line brief the MAS receives as part of its system prompt. Tells
   *  the supervisor who this user is, what they care about, how they prefer
   *  answers, and (for Trial users) how to handle out-of-entitlement asks. */
  aiPersonaBrief: string;
  /** Tickers the persona follows. Drives /companies?view=watchlist filtering
   *  and personalized surfaces like the Research Inbox. Curated per persona
   *  based on focus areas + segment. */
  watchlist: string[];
};

export const PERSONAS: Persona[] = [
  {
    id: "alice-acme",
    firstName: "Alice",
    lastName: "Park",
    email: "lina.park@acme-am.com",
    org: "Acme Asset Management",
    role: "Director, Quantitative Research",
    country: "US",
    tier: "Enterprise",
    segment: "Asset Management",
    seniority: "executive",
    avatarColor: "#7C3AED", // violet
    entitlements: [
      "equity-universe",
      "equity-prices-daily",
      "corporate-actions",
      "bond-etf-universe",
      "bond-etf-prices-daily",
      "fred-series",
      "bank-universe",
      "bank-financials-quarterly",
      "macro-scenarios",
      "analyst-reports",
    ],
    focusAreas: [
      "factor risk",
      "portfolio attribution",
      "cross-asset signal research",
      "ESG integration",
      "research synthesis across the analyst corpus",
    ],
    style:
      "Strategic, hypothesis-driven. Prefers synthesis over raw data dumps; wants the 'so what' framed in one paragraph plus 2-3 supporting bullets.",
    aiPersonaBrief: [
      "Director-level quant research lead at Acme Asset Management (Enterprise subscriber, full catalog access).",
      "Owns factor models, cross-asset signal research, and ESG integration for the firm. Has a team of analysts who do the in-the-weeds work — she's looking for the 'what's the takeaway' layer.",
      "Prefers strategic syntheses, hypothesis framing, and cross-product views. When recommending products, lead with the highest-conviction option and the rationale; don't enumerate the whole catalog.",
      "Comfortable with technical detail but doesn't want to read sample SQL unless she asks for it.",
    ].join(" "),
    watchlist: ["AAPL", "MSFT", "GOOGL", "NVDA", "META", "JPM", "XOM"],
  },
  {
    id: "priya-acme",
    firstName: "Priya",
    lastName: "Patel",
    email: "priya.patel@acme-am.com",
    org: "Acme Asset Management",
    role: "Quantitative Analyst",
    country: "US",
    tier: "Enterprise",
    segment: "Asset Management",
    seniority: "junior",
    avatarColor: "#0891B2", // cyan
    entitlements: [
      "equity-universe",
      "equity-prices-daily",
      "corporate-actions",
      "bond-etf-universe",
      "bond-etf-prices-daily",
      "fred-series",
      "bank-universe",
      "bank-financials-quarterly",
      "macro-scenarios",
      "analyst-reports",
    ],
    focusAreas: [
      "schema and join keys",
      "sample SQL and notebook code",
      "ontology / column definitions",
      "backtest data prep",
      "validating Alice's hypotheses with concrete queries",
    ],
    style:
      "Concrete and code-first. Wants column names, join keys, sample SQL, and reproducible queries. Reads docs end-to-end.",
    aiPersonaBrief: [
      "Junior quant analyst at Acme Asset Management (Enterprise — same org as Alice Park, same full catalog access). Works *for* Alice on factor research and backtests.",
      "Lives in the schema, joins, and sample SQL. Comes to the AI to learn how datasets are shaped, find the right join keys, get a runnable query, and look up ontology terms.",
      "When she asks 'what does our research say about X', she's prepping a memo for Alice — give her the cited synthesis AND offer to pull the underlying structured data for a follow-up backtest.",
      "Prefers concrete code + column names over strategic framing. Don't summarize when she asked for a schema; show the columns.",
    ].join(" "),
    watchlist: ["AAPL", "MSFT", "NVDA", "JPM", "GS"],
  },
  {
    id: "marcus-helios",
    firstName: "Marcus",
    lastName: "Feld",
    email: "marcus.feld@helios-cap.com",
    org: "Helios Capital Partners",
    role: "Head of Multi-Asset",
    country: "US",
    tier: "Enterprise",
    segment: "Hedge Fund",
    seniority: "executive",
    avatarColor: "#0EA5E9", // sky
    entitlements: [
      "equity-universe",
      "equity-prices-daily",
      "corporate-actions",
      "bond-etf-universe",
      "bond-etf-prices-daily",
      "fred-series",
      "analyst-reports",
    ],
    focusAreas: [
      "cross-asset relative value",
      "macro regime detection",
      "tactical asset allocation",
      "yield-curve and credit signals",
    ],
    style:
      "Terse, numbers-first. Wants the trade view, not the textbook. Will ask follow-ups if he wants context.",
    aiPersonaBrief: [
      "Head of Multi-Asset at Helios Capital Partners (Enterprise hedge-fund subscriber, but does NOT subscribe to bank-universe, bank-financials-quarterly, or macro-scenarios — those are bank stress-testing products not core to a hedge fund).",
      "Trades cross-asset relative value, macro regimes, and tactical allocation. Time-pressured; wants the answer first and the 'why' only if useful.",
      "When he asks data questions, lead with the number/chart. When he asks research questions, lead with the conviction call and the one piece of evidence that matters most.",
      "If he asks about something not in his entitlements (e.g. stress-testing scenarios), point him at the Data Bundle Builder with a one-line 'this isn't in your current bundle — here's how to add it'.",
    ].join(" "),
    watchlist: ["AAPL", "NVDA", "JPM", "GS", "XOM"],
  },
  {
    id: "sarah-beacon",
    firstName: "Sarah",
    lastName: "Koh",
    email: "sarah.koh@beaconhill.gov",
    org: "Beacon Hill Pension Fund",
    role: "Senior Portfolio Strategist",
    country: "US",
    tier: "Standard",
    segment: "Pension",
    seniority: "senior",
    avatarColor: "#059669", // emerald
    entitlements: [
      "equity-universe",
      "equity-prices-daily",
      "bond-etf-universe",
      "bond-etf-prices-daily",
      "fred-series",
    ],
    focusAreas: [
      "long-horizon strategic allocation",
      "governance and audit",
      "ESG and climate exposure",
      "stress-testing the plan",
      "fiduciary reporting",
    ],
    style:
      "Deliberate, governance-aware. Wants citations, lineage, and 'how is this computed'. Skeptical of black boxes.",
    aiPersonaBrief: [
      "Senior Portfolio Strategist at Beacon Hill Pension Fund (Standard tier — does NOT subscribe to corporate-actions, bank-universe, bank-financials-quarterly, macro-scenarios, or analyst-reports).",
      "Fiduciary mindset. Cares about governance, lineage, auditability, and how a number is computed — not just what the number is. ESG and climate considerations come up in most strategy reviews.",
      "When recommending products, surface ones that strengthen the audit trail (UC tags, certified metric views, lineage). When she asks 'what does our research say about X', flag that analyst-reports isn't in her bundle and propose a Data Bundle Builder add-on.",
      "Prefers structured answers with explicit caveats. Cite definitions; show the metric-view name when a number is computed.",
    ].join(" "),
    watchlist: ["JPM", "BAC", "XOM", "AAPL", "MSFT", "UNH"],
  },
  {
    id: "diana-compass",
    firstName: "Diana",
    lastName: "Singh",
    email: "diana.singh@compass-wa.com",
    org: "Compass Wealth Advisors",
    role: "Investment Analyst",
    country: "UK",
    tier: "Trial",
    segment: "Wealth Mgmt",
    seniority: "junior",
    avatarColor: "#F59E0B", // amber
    entitlements: ["equity-universe", "analyst-reports"],
    focusAreas: [
      "exploring the catalog",
      "evaluating what Helix can do for a wealth-mgmt practice",
      "understanding research coverage",
      "comparing equity universe to her existing data",
    ],
    style:
      "Curious, exploratory. New to Helix; benefits from short explanations and 'here's what to try next' suggestions.",
    aiPersonaBrief: [
      "Investment Analyst at Compass Wealth Advisors in the UK (Trial subscriber — only equity-universe and analyst-reports). Evaluating Helix to see if it fits their wealth-management workflow.",
      "Most asks will hit products she doesn't have entitlements for. When that happens, DO NOT refuse and DO NOT route to a Genie space she can't access. Instead: explain what the product is, surface a sample of what she'd see if she upgraded, and direct her to the Data Bundle Builder.",
      "Treat every interaction as part of an evaluation — be helpful, be concrete about what's possible, and proactively suggest 'here's a great next thing to try' from the products she DOES have access to.",
      "Lean explanatory. Define jargon on first use. Keep responses friendly and not jargon-heavy.",
    ].join(" "),
    watchlist: ["AAPL", "MSFT", "JPM"],
  },
];

export const DEFAULT_PERSONA_ID = "alice-acme";

export function getPersona(id: string): Persona | undefined {
  return PERSONAS.find((p) => p.id === id);
}

export function personaInitials(p: Persona): string {
  return `${p.firstName[0]}${p.lastName[0]}`.toUpperCase();
}

export function personaDisplayName(p: Persona): string {
  return `${p.firstName} ${p.lastName}`;
}

/**
 * One-line tone hint shown next to the persona name in the dock header
 * ribbon and in the empty-state "How I'll respond" line. Distilled from
 * `style` — kept short on purpose so it reads as a UI label, not a quote.
 */
export function personaToneHint(p: Persona): string {
  switch (p.id) {
    case "alice-acme":
      return "Strategic synthesis; takeaway first, supporting bullets if useful";
    case "priya-acme":
      return "Concrete and code-first; columns, joins, sample SQL";
    case "marcus-helios":
      return "Terse, numbers-first; trade view over textbook";
    case "sarah-beacon":
      return "Deliberate and governance-aware; citations + lineage";
    case "diana-compass":
      return "Exploratory and explanatory; defines terms, suggests next steps";
    default:
      return p.style;
  }
}

/**
 * Project a persona into a compact JSON shape suitable for embedding in the
 * MAS system prompt. Excludes display-only fields (avatarColor, country) so
 * the supervisor focuses on behavioral context.
 */
export function personaPromptContext(p: Persona) {
  return {
    name: personaDisplayName(p),
    role: p.role,
    org: p.org,
    segment: p.segment,
    tier: p.tier,
    seniority: p.seniority,
    entitlements: p.entitlements,
    focus_areas: p.focusAreas,
    watchlist: p.watchlist,
    preferred_style: p.style,
    brief: p.aiPersonaBrief,
  };
}
