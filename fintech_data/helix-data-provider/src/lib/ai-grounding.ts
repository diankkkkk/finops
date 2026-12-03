/**
 * Grounding context for the Ask-Helix side-panel agent.
 *
 * Takes a Product or a Model and projects it into a compact, prompt-friendly
 * shape covering everything the agent could reasonably draw on:
 *   - identity (id, name, table, description)
 *   - schema (columns / model inputs+outputs)
 *   - ontology concepts and external standards
 *   - sample SQL the dataset already ships with
 *   - joinable siblings (declared joins + related products)
 *   - dashboard / Genie / Vector Search wiring pointers
 *
 * The same shape is consumed by both the API route (which uses it as the
 * source of truth for the mock answer engine) and the UI panel (which uses
 * it to render the "Grounded in" chip strip and the suggested prompts).
 */

import { PRODUCTS, getProduct, type Product } from "./products";
import { MODELS, getModel, type Model } from "./models";
import { getProductExtras } from "./product-extras";
import { getModelExtras } from "./model-extras";
import { USE_CASES, getUseCase } from "./use-cases";
import { personaPromptContext, type Persona } from "./personas";

export type GroundingKind =
  | "product"
  | "model"
  | "product-catalog"
  | "model-catalog"
  | "generic";

/**
 * One "Grounded in" chip — surfaced in the dock header. The chip's label
 * is what users see; clicking it opens a popover of `prompts` they can
 * fire directly. Prompts are derived from the grounding context so they
 * stay contextual (e.g., the Ontology chip prompts the user about the
 * concepts actually attached to this product).
 */
export type GroundingSource = { label: string; prompts: string[] };

export type Grounding = {
  kind: GroundingKind;
  id: string;
  name: string;
  /** Long-form description used as the primary fallback paragraph. */
  description: string;
  /** UC table identifier (product only) or model API endpoint (model only). */
  identifier: string;
  /** Interactive "Grounded in" chips. Click a chip → popover of prompts → click to send. */
  sources: GroundingSource[];
  /** Empty-state starter prompts (shown when the thread has no messages yet). */
  suggestedPrompts: string[];
  /** The full payload the API route uses to answer. Untyped on purpose — it's prompt context, not a contract. */
  context: Record<string, unknown>;
};

/**
 * Catalog snapshot — small projection of PRODUCTS / MODELS used by catalog
 * and generic grounding for navigation + recommendation intents. Stable
 * shape across all grounding variants so the answer engine can recommend
 * from any context (catalog page, app page, even a product detail page if
 * the user asks "what else should I look at").
 */
function catalogSnapshot() {
  return {
    products: PRODUCTS.map((p) => ({
      id: p.id,
      name: p.name,
      href: `/products/${p.id}`,
      description: p.description,
      domains: p.domains,
      tags: p.tags,
      hasGenie: !!p.genieUseCaseId,
      hasVectorSearch: p.id === "analyst-reports",
    })),
    models: MODELS.map((m) => ({
      id: m.id,
      name: m.name,
      href: `/models/${m.id}`,
      tagline: m.tagline,
      category: m.category,
      tags: m.tags,
      productionMode: m.productionMode,
    })),
    // Genie spaces (formerly "use cases"). The /use-cases/[id] route was
    // retired — these resolve to the Markets index for now; product
    // detail pages still embed the matching Genie space via the product's
    // `genieUseCaseId` field, which keys into the same data.
    useCases: USE_CASES.map((u) => ({
      id: u.id,
      title: u.title,
      href: "/markets",
      category: u.category,
      blurb: u.blurb,
      tags: u.tags,
    })),
  };
}

/** Build grounding for a product detail page. */
export function groundProduct(id: string): Grounding | null {
  const product = getProduct(id);
  if (!product) return null;
  const extras = getProductExtras(id);
  const useCase = product.genieUseCaseId ? getUseCase(product.genieUseCaseId) : undefined;

  const sources: GroundingSource[] = [
    {
      label: "Schema",
      prompts: [
        "What columns are in this dataset?",
        `What's the primary key on \`${product.table.split(".").pop()}\`?`,
        ...(product.columns.some((c) => c.pii) ? ["Which columns are PII?"] : []),
      ],
    },
  ];
  if (product.concepts?.length) {
    const top = product.concepts[0];
    const second = product.concepts[1];
    sources.push({
      label: "Ontology",
      prompts: [
        `What does "${top.term}" mean?`,
        ...(second ? [`What does "${second.term}" mean?`] : []),
        "What standards does this map to?",
      ],
    });
  }
  if (product.sampleQueries.length) {
    sources.push({
      label: `${product.sampleQueries.length} sample SQL`,
      prompts: [
        "Show me sample SQL",
        ...product.sampleQueries.slice(0, 2).map((s) => `Show me the "${s.title}" query`),
      ],
    });
  }
  if (useCase) {
    sources.push({
      label: "Genie space",
      prompts: [
        "What can I ask Genie here?",
        "How is the Genie space grounded?",
        "What products does Genie join in this space?",
      ],
    });
  }
  if (id === "analyst-reports") {
    sources.push({
      label: "Semantic search index",
      prompts: [
        "Find research notes about AI infrastructure",
        "What does the latest ESG research say?",
        "How is the index refreshed?",
      ],
    });
  }
  if (product.related.length || (product.joins?.length ?? 0)) {
    const sibling = (product.joins?.[0]?.productId ?? product.related[0]?.id ?? "").replace(/-/g, " ");
    sources.push({
      label: "Related products",
      prompts: [
        "What can I combine this with?",
        ...(sibling ? [`How do I join this to ${sibling}?`] : []),
        "Take me to the Data Bundle Builder",
      ],
    });
  }

  const suggestedPrompts = buildProductPrompts(product);

  return {
    kind: "product",
    id: product.id,
    name: product.name,
    description: product.description,
    identifier: product.table,
    sources,
    suggestedPrompts,
    context: {
      kind: "product",
      id: product.id,
      name: product.name,
      description: product.description,
      table: product.table,
      source: product.source,
      frequency: product.frequency,
      rowCount: product.rowCount,
      domains: product.domains,
      tags: product.tags,
      columns: product.columns,
      concepts: product.concepts ?? [],
      sampleQueries: product.sampleQueries,
      joins: product.joins ?? [],
      related: product.related.map((r) => {
        const sib = getProduct(r.id);
        return {
          id: r.id,
          name: sib?.name ?? r.id,
          relation: r.relation,
          description: sib?.description,
        };
      }),
      useCases: extras?.useCases ?? [],
      benefits: extras?.benefits ?? [],
      features: extras?.features ?? [],
      genieSpace: useCase
        ? { id: useCase.id, title: useCase.title, blurb: useCase.blurb }
        : null,
      hasDashboard: !!product.dashboardId || !!useCase?.dashboardId,
      hasVectorSearch: id === "analyst-reports",
      distribution: product.distribution,
    },
  };
}

/** Build grounding for a model detail page. */
export function groundModel(id: string): Grounding | null {
  const model = getModel(id);
  if (!model) return null;
  const extras = getModelExtras(id);

  const sources: GroundingSource[] = [
    {
      label: "Methodology",
      prompts: [
        "How is this model calibrated?",
        "How was it trained?",
        "What's the refresh cadence?",
      ],
    },
    {
      label: "I/O schema",
      prompts: [
        "What inputs do I need to supply?",
        "What columns come back?",
        "Show me the output schema",
      ],
    },
  ];
  if (model.sampleRun) {
    sources.push({
      label: "Sample run",
      prompts: [
        "Show me a sample input and output",
        "Walk me through what the model does with a sample row",
      ],
    });
  }
  if (model.productionMode === "clean-room") {
    sources.push({
      label: "Clean Room flow",
      prompts: [
        "How does the Clean Room flow work?",
        "Is my portfolio data ever exposed to Helix?",
        "What does sharing data into the Clean Room look like?",
      ],
    });
  } else {
    sources.push({
      label: "API endpoint",
      prompts: [
        "Show me an API call",
        "What auth does the endpoint require?",
        "What are the rate limits?",
      ],
    });
  }
  sources.push({
    label: "Pricing",
    prompts: ["How is this priced?", "Is there a free tier?"],
  });

  const suggestedPrompts = buildModelPrompts(model);

  return {
    kind: "model",
    id: model.id,
    name: model.name,
    description: model.description,
    identifier: model.apiEndpoint ?? model.name,
    sources,
    suggestedPrompts,
    context: {
      kind: "model",
      id: model.id,
      name: model.name,
      tagline: model.tagline,
      description: model.description,
      category: model.category,
      tags: model.tags,
      methodology: model.methodology,
      inputs: model.inputs,
      outputs: model.outputs,
      pricing: model.pricing,
      version: model.version,
      lastUpdated: model.lastUpdated,
      refreshCadence: model.refreshCadence,
      apiEndpoint: model.apiEndpoint,
      productionMode: model.productionMode,
      sampleRun: model.sampleRun ?? null,
      useCases: extras?.useCases ?? [],
      benefits: extras?.benefits ?? [],
      features: extras?.features ?? [],
    },
  };
}

/** Catalog grounding for the /products listing. */
export function groundProductCatalog(): Grounding {
  const snap = catalogSnapshot();
  const domainCount = new Set(snap.products.flatMap((p) => p.domains)).size;
  return {
    kind: "product-catalog",
    id: "product-catalog",
    name: "Datasets catalog",
    description:
      "Helix's datasets — governed catalog tables published once and reachable on every major platform. Models (Analytical Models + Enrichment Services) live separately on /models — don't confuse the two.",
    identifier: "/products",
    sources: [
      {
        label: `${snap.products.length} datasets`,
        prompts: [
          "What datasets do you offer?",
          "Which datasets have a Genie space?",
          "Show me research / unstructured data",
        ],
      },
      {
        label: `${domainCount} domains`,
        prompts: ["How are datasets organized?", "List datasets in Equities", "What's in the Risk domain?"],
      },
      {
        label: "Joins",
        prompts: ["Which datasets join to each other?", "Show me datasets with declared joins"],
      },
    ],
    suggestedPrompts: [
      "What data should I use for a backtest?",
      "Recommend datasets for an ESG portfolio dashboard",
      "Which datasets have a Genie space?",
      "Show me research / unstructured data",
    ],
    context: { kind: "product-catalog", ...snap },
  };
}

/** Catalog grounding for the /models listing. */
export function groundModelCatalog(): Grounding {
  const snap = catalogSnapshot();
  return {
    kind: "model-catalog",
    id: "model-catalog",
    name: "Models catalog",
    description:
      "Helix's models — Analytical Models (Climate VaR, factor risk, ESG forward scoring) and Enrichment Services (append reference columns to your holdings). Both are services you CALL against your data, not datasets you query. For raw datasets, see /products.",
    identifier: "/models",
    sources: [
      {
        label: "Analytical Models",
        prompts: [
          "What analytical models do you offer?",
          "I need climate risk scores — what should I use?",
          "Which model computes factor risk?",
        ],
      },
      {
        label: "Enrichment Services",
        prompts: [
          "What enrichment services do you offer?",
          "Which service appends ESG to my holdings?",
          "How is enrichment different from a model?",
        ],
      },
      {
        label: "API + Clean Room",
        prompts: ["Which models run via API?", "Which models support Clean Room execution?"],
      },
    ],
    suggestedPrompts: [
      "What's the difference between an Analytical Model and an Enrichment Service?",
      "Which model enriches a portfolio with ESG?",
      "I need climate risk scores — what should I use?",
      "Which models support Clean Room?",
    ],
    context: { kind: "model-catalog", ...snap },
  };
}

/**
 * Generic per-page grounding for routes without rich domain data attached
 * (Home, Companies, Markets, Apps, Dashboards, Audit, etc.). Carries a
 * catalog snapshot so recommendation + navigation intents still work
 * everywhere — the agent never has to say "I don't know anything about
 * this page" since it can always pivot to "here are products / models
 * that might help".
 */
export function groundGenericPage(opts: {
  pathname: string;
  label: string;
  description?: string;
  suggestedPrompts?: string[];
  sources?: GroundingSource[];
}): Grounding {
  const snap = catalogSnapshot();
  const prompts =
    opts.suggestedPrompts && opts.suggestedPrompts.length
      ? opts.suggestedPrompts
      : [
          "What data products do you offer?",
          "Recommend products for an ESG dashboard",
          "Take me to the Equity Universe",
          "Which models work with my portfolio?",
        ];
  return {
    kind: "generic",
    id: opts.pathname,
    name: opts.label,
    description:
      opts.description ??
      `You're on ${opts.label}. I can help you find data products, models, or market workspaces — and walk you to the right page.`,
    identifier: opts.pathname,
    sources: opts.sources ?? [],
    suggestedPrompts: prompts,
    context: {
      kind: "generic",
      pathname: opts.pathname,
      label: opts.label,
      description: opts.description ?? "",
      ...snap,
    },
  };
}

/**
 * Resolve the current route to a Grounding payload — used by the persistent
 * dock to swap context as the user navigates. Pure (no fetch, no state),
 * so safe to call client-side on every pathname change.
 *
 * If a persona is passed, two things happen:
 *   - persona context (role, tier, entitlements, focus areas, brief) is
 *     stuffed under `context.persona` so the MAS sees it in its system prompt
 *   - persona-specific suggested prompts override the route defaults where
 *     a more relevant set exists (see personaPromptOverrides)
 */
export function resolveGrounding(
  pathname: string,
  persona?: Persona,
  brand?: string,
): Grounding {
  const base = resolveRouteGrounding(pathname);
  const layered: Grounding = persona
    ? {
        ...base,
        suggestedPrompts: personaPromptOverride(pathname, base, persona) ?? base.suggestedPrompts,
        context: {
          ...base.context,
          persona: personaPromptContext(persona),
        },
      }
    : base;
  return brand && brand !== "Helix" ? applyBrandSubstitution(layered, brand) : layered;
}

/** Rewrite "Helix" → active brand in every user-visible string in the
 *  grounding object. Used so suggested prompts, descriptions, and labels
 *  honor the Demo Setup brand picker without each prompt needing a
 *  template placeholder. Does NOT touch the LLM system prompt — that
 *  has its own brand-aware path in /api/ai/product-qa/route.ts.
 *
 *  Substitution is whole-word so it doesn't mangle URLs or identifiers
 *  that happen to contain "helix" as a substring (e.g., file paths). */
function applyBrandSubstitution(g: Grounding, brand: string): Grounding {
  const re = /\bHelix\b/g;
  const sub = (s: string) => s.replace(re, brand);
  return {
    ...g,
    name: sub(g.name),
    description: g.description ? sub(g.description) : g.description,
    suggestedPrompts: g.suggestedPrompts.map(sub),
    sources: g.sources?.map((src) => ({
      ...src,
      label: sub(src.label),
      prompts: src.prompts.map(sub),
    })),
  };
}

function resolveRouteGrounding(pathname: string): Grounding {
  const segments = pathname.replace(/\/+$/, "").split("/").filter(Boolean);

  if (segments[0] === "products") {
    if (segments[1]) {
      const g = groundProduct(segments[1]);
      if (g) return g;
    }
    return groundProductCatalog();
  }
  if (segments[0] === "models") {
    if (segments[1]) {
      const g = groundModel(segments[1]);
      if (g) return g;
    }
    return groundModelCatalog();
  }
  // For deep links like /markets/<slug>, prefer the full pathname for label
  // + prompt lookup so each market workspace gets its own grounding context.
  const pathnameKey = "/" + segments.join("/");
  const topKey = "/" + (segments[0] ?? "");
  const deskLabel = DESK_LABELS[pathnameKey];
  const label = deskLabel ?? ROUTE_LABELS[segments[0] ?? ""] ?? "Helix";
  // Route key for prompts lookup: prefer the full path if we have a specific
  // entry for it; otherwise fall back to the top-level route.
  const route = pathnameKey in DESK_PROMPTS ? pathnameKey : topKey;
  const promptsByRoute: Record<string, string[]> = {
    ...DESK_PROMPTS,
    "/": [
      "What's new in Helix this week?",
      "Recommend a research workflow for a credit analyst",
      "Take me to the Markets page",
      "Which products power the market workspaces I see here?",
    ],
    "/apps": [
      "Recommend a Helix App for an ESG analyst",
      "What data products power the Risk Cockpit app?",
      "Take me to the Markets page",
      "Show me apps for buy-side traders",
    ],
    "/companies": [
      "What data do you have on a single company?",
      "Recommend products for an issuer-level deep dive",
      "Take me to the Equity Universe product",
      "Show me just my watchlist",
    ],
    "/markets": [
      "What products cover the S&P 500?",
      "Recommend products for tracking yield-curve moves",
      "Take me to the Equity Prices product",
    ],
    "/research": [
      "What's in the analyst reports product?",
      "Take me to the analyst-reports product",
      "What's the difference between Research and Bond Risk?",
    ],
    "/audit": [
      "What gets logged for data subscribers?",
      "Take me to a product detail page to see lineage",
    ],
    "/developer": [
      "How do I query data from my code?",
      "Take me to the semantic search index for analyst reports",
      "What MCP tools does Helix expose?",
    ],
    "/data-explorer": [
      "What datasets are in the governed catalog?",
      "Take me to the Equity Universe product",
    ],
    "/connect-ai": [
      "How do I connect Helix to my AI agent?",
      "Which Helix products are exposed as MCP tools?",
    ],
    "/bundle-builder": [
      "Recommend a 3-product bundle for my work",
      "Which products are joinable to equity_universe?",
      "How does the bundle price scale with refresh frequency?",
      "What's the smallest bundle for cross-asset coverage?",
    ],
    "/index-builder": [
      "Walk me through building a quality + low-vol index",
      "Why does NVIDIA get a low weight in this composite?",
      "What does the Clean Room give us that a normal API doesn't?",
      "How would adding momentum change the 2022 drawdown?",
    ],
    "/indexes": [
      "What's the difference between an Index and a Dataset?",
      "How is index licensing priced vs dataset subscriptions?",
      "Take me to the Index Builder",
      "What lands here after an index is approved?",
    ],
    "/workbench": [
      "Write a query against equity_universe_enriched",
      "What are the join keys for analyst_reports?",
      "Show me sample SQL from a product's Schema tab",
      "How do I limit results without scanning the whole table?",
    ],
    "/assets": [
      "Defensive names that should hold up in a selloff",
      "Quality compounders with rising momentum",
      "Underappreciated mid-caps",
      "ESG laggards I should be wary of",
    ],
    "/portfolios": [
      "Summarize my portfolio's factor exposures",
      "Which holdings drive the largest concentration risk?",
      "How does ESG break down across my book?",
      "What products would help me drill into sector attribution?",
    ],
    "/cross-cloud": [
      "How does Helix reach a Snowflake customer?",
      "What does the share recipient see on the other side?",
      "Which products are listed on AWS Data Exchange?",
      "Walk me through the BigQuery connect path",
    ],
    "/licenses": [
      "What's in my current subscription?",
      "Which products require an upgrade?",
      "Show me my entitlement to analyst_reports",
      "How does per-recipient billing work?",
    ],
    "/agents": [
      "What does each inline agent do?",
      "Which engines are behind the dock?",
      "Show me the agent that wrote my last brief",
      "How does the agent supervisor decide which sub-agent to call?",
    ],
    "/ontology": [
      "What concepts does Helix publish?",
      "How does an ontology concept connect to a metric view?",
      "Show me the standard mapping for GICS sectors",
      "Why does YTD return compute the same way everywhere?",
    ],
    "/genie": [
      "Which Genie space is right for a credit question?",
      "What can I ask Bond Risk Genie that I can't ask SQL?",
      "Show me an example question for the Research space",
      "How is each Genie space grounded?",
    ],
  };
  return groundGenericPage({
    pathname,
    label,
    description: descriptionByRoute[route],
    suggestedPrompts: promptsByRoute[route],
    sources: sourcesByRoute[route] ?? [],
  });
}

/** Per-route facet chips. Surfaces shown in the "Tailored for …" ribbon as
 *  popover dropdowns. Add chips only where the page has genuinely separable
 *  sub-topics worth a dedicated prompt list — otherwise the "This page" chip
 *  alone carries the route prompts. */
const sourcesByRoute: Record<string, GroundingSource[]> = {
  "/": [
    {
      label: "Products",
      prompts: [
        "What products do you offer?",
        "Recommend products for an ESG dashboard",
        "Take me to the Equity Universe",
      ],
    },
    {
      label: "Models",
      prompts: [
        "What models do you offer?",
        "Recommend a model for portfolio enrichment",
      ],
    },
    {
      label: "Markets",
      prompts: [
        "What market workspaces are available?",
        "Take me to Fixed Income",
        "Take me to Equity",
      ],
    },
  ],
  "/workbench": [
    {
      label: "Schema",
      prompts: [
        "Show me the schema for equity_universe_enriched",
        "What are the primary + join keys on analyst_reports?",
        "Which columns are PII?",
      ],
    },
    {
      label: "Sample SQL",
      prompts: [
        "Give me a starter query against equity_prices_daily",
        "Show me a join between equity_universe and prices_daily",
        "Walk me to a product's Schema tab to grab sample SQL",
      ],
    },
    {
      label: "Catalog",
      prompts: [
        "What datasets are available here?",
        "Which schemas are available to me?",
        "Take me to the Data Explorer",
      ],
    },
  ],
  "/connect-ai": [
    {
      label: "MCP",
      prompts: [
        "Which Helix products are exposed as MCP tools?",
        "How does OBO governance gate each MCP call?",
        "Show me the MCP server URL",
      ],
    },
    {
      label: "Genie",
      prompts: [
        "Which Genie spaces are exposed to my agent?",
        "How do I call a Genie space from my code?",
        "What can I ask Genie that I can't ask SQL?",
      ],
    },
    {
      label: "Semantic search",
      prompts: [
        "What's indexed for semantic search?",
        "Show me how to call the search index from Python",
        "How is the search index refreshed?",
      ],
    },
    {
      label: "Catalog functions",
      prompts: [
        "What catalog functions can my agent call?",
        "Show me a function signature",
        "How does an agent compose catalog functions + Genie?",
      ],
    },
  ],
  "/agents": [
    {
      label: "Bond Risk",
      prompts: [
        "What does the Bond Risk agent do?",
        "Which Genie space backs it?",
        "Ask the Bond Risk agent something",
      ],
    },
    {
      label: "Equity",
      prompts: [
        "What does the Equity agent do?",
        "Which products does it see?",
        "Ask the Equity agent something",
      ],
    },
    {
      label: "Stress",
      prompts: [
        "What does the Stress Testing agent do?",
        "Which scenarios does it support?",
        "Ask the Stress agent something",
      ],
    },
    {
      label: "Research",
      prompts: [
        "What does the Research agent do?",
        "Which notes is it grounded on?",
        "Ask the Research agent something",
      ],
    },
    {
      label: "Knowledge Assistant",
      prompts: [
        "What's in the KA's corpus?",
        "How does the KA differ from a search index?",
        "Ask the KA something",
      ],
    },
    {
      label: "Supervisor routing",
      prompts: [
        "How does the supervisor decide which agent to call?",
        "Can the supervisor combine outputs from multiple agents?",
        "Show me a routing example",
      ],
    },
  ],
  "/index-builder": [
    {
      label: "Factor Library",
      prompts: [
        "What's the difference between Quality and Profitability?",
        "Why is Low Vol a hedge vs Momentum?",
        "Which factors compound vs which conflict?",
      ],
    },
    {
      label: "Methodology",
      prompts: [
        "Walk me through composite Z-score ranking",
        "Why semi-annual rebalance instead of quarterly?",
        "What does the +5% Financials sector cap actually constrain?",
      ],
    },
    {
      label: "Backtest",
      prompts: [
        "Why does this index outperform in 2022?",
        "What's the right Sharpe target for a smart beta index?",
        "How is tracking error computed against multiple benchmarks?",
      ],
    },
    {
      label: "Clean Room",
      prompts: [
        "What exactly stays on the publisher's side?",
        "What does the customer learn from this comparison?",
        "Can I revoke the Clean Room share later?",
      ],
    },
    {
      label: "Variants",
      prompts: [
        "Why does adding Momentum hurt 2022 returns?",
        "When would I prefer Variant C over Base?",
        "How do I pitch a 'sibling product' family to a client?",
      ],
    },
  ],
  "/ontology": [
    {
      label: "Concepts",
      prompts: [
        "What concepts does Helix publish?",
        "Show me the YTD return concept",
        "Why are concepts the canonical entry point?",
      ],
    },
    {
      label: "Metric Views",
      prompts: [
        "What is a metric view?",
        "How does a concept map to a metric view?",
        "Show me a metric view definition",
      ],
    },
    {
      label: "Standards",
      prompts: [
        "What standards do concepts map to (GICS, BICS, ISIN)?",
        "Show me the GICS mapping",
        "Why does this matter for cross-system consistency?",
      ],
    },
  ],
};

/** Per-route description override. When a route has a specific description
 *  here, it replaces the catch-all "You're on X. I can help you find data
 *  products..." line. Use this for surfaces where the generic copy is
 *  misleading — e.g., Data Bundle Builder is about CONFIGURING bundles, not
 *  catalog discovery. */
const descriptionByRoute: Record<string, string> = {
  "/bundle-builder":
    "You're in the Data Bundle Builder. I can help you pick products, choose the columns + filter you need, and explain how the pricing math works.",
  "/index-builder":
    "You're in the Index Builder — Clean-Room-powered. I can explain factor scores, walk through why a constituent gets a particular weight, talk through variant tradeoffs, and explain what the Clean Room protects on each side of the wall.",
  "/indexes":
    "You're on the Indexes catalog. I can explain how index licensing differs from dataset subscriptions (AUM-based vs flat), what lands here after the Index Committee approves a build, and the difference between an Index, a Dataset, a Model, and an App.",
  "/workbench":
    "You're in the SQL Workbench. I can help with queries, joins, sample SQL, and walking you to a product's Schema tab.",
  "/assets":
    "You're in the Equities Screener — filter the publisher's equity universe by sector, market cap, factor scores, ESG, and more. I can help you craft filters, explain why a name surfaces, save the screen, or convert it into a Genie question. Clean-Room-powered: your filter criteria stay on your side; the publisher's factor data stays on theirs.",
  "/portfolios":
    "You're on the Portfolios page — your books joined to publisher data. I can summarize factor exposures, drill into concentration, or point you at the right product for an attribution question.",
  "/cross-cloud":
    "You're on Cross-cloud distribution. I can explain how Helix reaches Snowflake, BigQuery, AWS, GCP, or on-prem customers via open sharing protocols.",
  "/licenses":
    "You're on your Licenses page. I can show what's in your bundle, what would require an upgrade, and how per-recipient billing flows.",
  "/agents":
    "You're on the Agents inventory. I can describe what each inline agent does, which engine it calls, and how the supervisor routes a question across the team.",
  "/ontology":
    "You're on the Ontology. I can explain how a concept maps to a metric view + a catalog tag, and why the same definition powers Genie, dashboards, and SQL.",
  "/audit":
    "You're on the Activity & Audit log. I can explain what gets logged for SQL, Genie, MCP, data-share, and AI dock turns — and how those streams join in compliance reporting.",
  "/data-explorer":
    "You're in the Data Explorer. I can show what's in the governed catalog and route you to the matching Helix product detail page.",
  "/developer":
    "You're on the Developer surface. I can help with the SQL execution API, the MCP tools Helix exposes, and the semantic search index.",
  "/connect-ai":
    "You're on Connect AI. I can show what's exposed as MCP, how Genie + semantic search + catalog functions become tools, and how user-context governance gates each call.",
  "/genie":
    "You're on Genie spaces. Each tab is a Genie room grounded on a curated slice of the Helix catalog — I can help you pick the right space, suggest questions, and explain how each space is grounded.",
};

/** Per-desk display labels (deep-link grounding). */
const DESK_LABELS: Record<string, string> = {
  "/markets/fixed-income": "Fixed Income",
  "/markets/equity":       "Equity",
  "/markets/banks":        "Banks",
  "/markets/macro":        "Macro & Regime",
  "/research/inbox":       "Research Inbox",
};

/** Per-desk suggested prompts. Each desk has its own answer surface, so the
 *  prompts here teach the AI dock what's actually available on that page. */
const DESK_PROMPTS: Record<string, string[]> = {
  "/markets/fixed-income": [
    "What does the curve look like right now and what does +100bp do to my watchlist?",
    "Which ETF has the worst stress P&L under 2008 spread blowout?",
    "Explain the IG OAS percentile gauge",
  ],
  "/markets/equity": [
    "Which sector is leading YTD and which factor is driving it?",
    "Show me the top YTD names in Information Technology",
    "Which sector looks rich on Quality and cheap on Value?",
  ],
  "/markets/banks": [
    "Which GSIB has the weakest ROE trend over the last 8 quarters?",
    "How does JPM's Common Equity track vs the Severely Adverse 10Y path?",
    "What's the leverage ratio for the largest 5 banks today?",
  ],
  "/markets/macro": [
    "What's the current regime and how confident are we?",
    "Walk me through which signals support the regime call",
    "Show me the 5y history of inflation and how often it was above target",
    "What does this regime imply for my book?",
  ],
  "/research/inbox": [
    "What's new in my inbox that touches my watchlist?",
    "Click into the top unread note and tell me the call",
    "Which notes should I pin for this week's memo?",
    "Mark everything from last week read",
  ],
};

const ROUTE_LABELS: Record<string, string> = {
  "": "Home",
  companies: "Companies",
  markets: "Markets",
  assets: "Equities Screener",
  portfolios: "Portfolios",
  research: "Research",
  apps: "Apps",
  "data-explorer": "Data Explorer",
  developer: "Developer",
  licenses: "Licenses",
  audit: "Audit",
  "cross-cloud": "Cross-cloud",
  products: "Datasets",
  models: "Models",
  ontology: "Ontology",
  workbench: "Workbench",
  "bundle-builder": "Data Bundle Builder",
  "index-builder": "Index Builder",
  indexes: "Indexes",
  "connect-ai": "Connect AI",
  genie: "Genie spaces",
  agents: "Agents",
};

/**
 * Persona-specific suggested prompts. Keyed by persona id, then by either a
 * grounding kind (`product`, `product-catalog`, etc.) or a generic route
 * pathname (`/`, `/research`, etc.). First match wins.
 *
 * Tone choices:
 *   - Alice (Executive Quant Director) → strategic, cross-product, conviction-led
 *   - Priya (Junior Quant Analyst)     → schema, joins, sample SQL, ontology
 *   - Marcus (Hedge Fund Multi-Asset) → terse, trade view, cross-asset
 *   - Sarah (Pension Strategist, Standard tier) → governance, ESG, fiduciary
 *   - Diana (Wealth Mgmt Analyst, Trial)        → exploratory, upgrade-curious
 */
const PERSONA_PROMPT_OVERRIDES: Record<string, Record<string, string[]>> = {
  "alice-acme": {
    "/": [
      "Synthesize the latest research themes across the corpus",
      "Which factor exposures look richest right now?",
      "Cross-asset: where are we vs neutral on risk?",
      "Recommend an ESG integration workflow for a 60/40 mandate",
    ],
    "/markets/equity": [
      "Which factor is leading and which sector embodies it most?",
      "Show me Quality vs Momentum dispersion across sectors",
      "Is Value vs Growth divergence consistent with the regime call?",
    ],
    "/markets/macro": [
      "What does this regime imply for my factor exposure?",
      "Which signals are aligning with the regime call vs disagreeing?",
      "If this shifted to Recovery, what would I rotate into?",
    ],
    "/research/inbox": [
      "Summarize the top 3 notes in my inbox",
      "Which notes touch ESG and my watchlist?",
      "Pin everything from Cross-Asset this week",
    ],
    product: [
      "How does this product fit a factor-model pipeline?",
      "What are the highest-conviction use cases for this?",
      "How does this join to ESG and climate datasets?",
      "What questions are best answered with the Genie space here?",
    ],
    "product-catalog": [
      "What's the strongest research-to-data play in the catalog?",
      "Recommend a 3-product bundle for cross-asset factor research",
      "Which products power our ESG integration story?",
    ],
  },
  "priya-acme": {
    "/": [
      "Show me sample SQL for a daily-return backtest",
      "What are the join keys between equity_universe and equity_prices_daily?",
      "What does GICS Sub-Industry mean?",
      "Take me to the Equity Prices product",
    ],
    "/markets/fixed-income": [
      "Show me the SQL behind the watchlist returns",
      "How is the 'stress P&L' calculated under +100bp?",
      "Open this in Workbench with the underlying query",
    ],
    "/markets/equity": [
      "Pull the SQL for the sector aggregates",
      "What's the join from equity_universe_enriched to prices_daily?",
      "Sample a query that reproduces the top-5 YTD list",
    ],
    "/markets/macro": [
      "Show me how each signal is bucketed (threshold table)",
      "Pull GDP YoY computation: which rows, which lag",
      "How would I reproduce the regime fingerprint match in SQL?",
    ],
    product: [
      "Show me all columns with types and descriptions",
      "What's the primary key and how do I join this?",
      "Write a starter SQL for the most common use case",
      "What ontology terms apply to this dataset?",
    ],
    "product-catalog": [
      "Which products have governed join keys to equity_universe?",
      "List products with sample SQL pre-loaded",
      "What's the smallest set of products I need for a factor backtest?",
    ],
  },
  "marcus-helios": {
    "/": [
      "Treasury 2s10s last 30 days",
      "IG vs HY OAS today vs 30d ago",
      "S&P 500 sector momentum last 5 sessions",
      "Summarize this week's research one-liner",
    ],
    "/markets/fixed-income": [
      "What's the trade today: curve, credit, or carry?",
      "Worst-case ETF under 2008 spread blowout — fast answer",
      "IG OAS percentile — where do I lean?",
    ],
    "/markets/macro": [
      "What's the regime and what's my trade?",
      "Which signal is the swing factor right now?",
      "If I'm wrong on the regime, what's the cheapest hedge?",
    ],
    "/markets/equity": [
      "Where's the relative-value opportunity by sector today?",
      "Which sector is most stretched on Momentum?",
    ],
    "/research/inbox": [
      "One-liner from the top unread note",
      "Anything in my watchlist worth a trade today?",
    ],
    product: [
      "Give me the data view, not the docs",
      "Cross-asset: how does this join with the rates data?",
      "Latest values and 30d change",
      "What's the fastest path to a trade signal here?",
    ],
    "product-catalog": [
      "Recommend products for cross-asset relative-value trading",
      "Which products refresh fastest?",
      "What's missing in my bundle for a macro overlay?",
    ],
  },
  "sarah-beacon": {
    "/": [
      "How are the metric views I use computed?",
      "What's the lineage from raw data to my market workspaces?",
      "What ESG and climate coverage is available?",
      "Show me the governance audit for last week",
    ],
    "/markets/macro": [
      "Does the current regime support my 60/30/10 policy mix?",
      "Which signals would I cite to trustees for a rebalance?",
      "Show me the lineage on each of the 5 inputs",
    ],
    "/markets/banks": [
      "Which banks are weakest under Severely Adverse?",
      "How is the leverage ratio computed?",
      "Trace this number back to its source line item",
    ],
    "/research/inbox": [
      "Which notes carry ESG implications for my plan?",
      "What's the citation chain on this analyst's claim?",
    ],
    product: [
      "What's the lineage and refresh cadence?",
      "Which metric views govern the numbers I see?",
      "How is PII handled in this dataset?",
      "What ESG / climate columns are available?",
    ],
    "product-catalog": [
      "Which products strengthen our fiduciary reporting?",
      "What's available for ESG and climate exposure?",
      "Are there products with certified metric views I should know about?",
    ],
  },
  "diana-compass": {
    "/": [
      "What's in my Trial subscription?",
      "Show me what I'd get with the next tier up",
      "Recommend a starter product for a wealth-mgmt practice",
      "What research is in the analyst-reports product?",
    ],
    "/markets/fixed-income": [
      "Explain what a 'stress scenario' does here in plain terms",
      "Is the bond data in my Trial? What would I unlock with the next tier?",
      "Walk me through one row of the watchlist",
    ],
    "/markets/macro": [
      "Explain what 'regime' means in this context",
      "Why would each of these signals matter to a wealth practice?",
      "What would a Trial user typically do here?",
    ],
    "/research/inbox": [
      "What's a typical 'note' look like in Helix?",
      "Show me the simplest way to scan for new research",
    ],
    product: [
      "Explain this product in plain English",
      "What would I do with this on day one?",
      "Is this in my Trial?",
      "What's a great example query to try?",
    ],
    "product-catalog": [
      "What products fit a wealth-management practice?",
      "What's a typical starter bundle?",
      "Which products are in my Trial vs require an upgrade?",
    ],
  },
};

function personaPromptOverride(
  pathname: string,
  base: Grounding,
  persona: Persona,
): string[] | null {
  const personaMap = PERSONA_PROMPT_OVERRIDES[persona.id];
  if (!personaMap) return null;
  // Prefer a kind-specific override (e.g., product, product-catalog) over a
  // pathname match, so detail pages get tailored prompts regardless of route.
  if (personaMap[base.kind]) return personaMap[base.kind];
  // Full-pathname match wins next (e.g. /markets/macro).
  const fullPath = "/" + pathname.replace(/\/+$/, "").split("/").filter(Boolean).join("/");
  if (personaMap[fullPath]) return personaMap[fullPath];
  // Then top-level route match.
  const route = "/" + (pathname.replace(/\/+$/, "").split("/").filter(Boolean)[0] ?? "");
  if (personaMap[route]) return personaMap[route];
  // Special-case the Home route — when on `/`, surface the persona's Home
  // overrides. Don't use Home as a generic fallback for OTHER routes:
  // surfacing "synthesize the research corpus" on /bundle-builder is
  // worse than just using the route's own prompts.
  if (pathname === "/" || pathname === "") return personaMap["/"] ?? null;
  return null;
}

function buildProductPrompts(product: Product): string[] {
  const out: string[] = [];
  out.push(`What columns matter for a ${productAngle(product)}?`);
  if (product.joins && product.joins.length) {
    const sib = product.joins[0].productId.replace(/-/g, " ");
    out.push(`How do I join this to ${sib}?`);
  } else if (product.related.length) {
    const sib = product.related[0].id.replace(/-/g, " ");
    out.push(`How does this relate to ${sib}?`);
  }
  if (product.sampleQueries.length) {
    out.push(`Show me sample SQL`);
  }
  if (product.concepts?.length) {
    out.push(`What does "${product.concepts[0].term}" mean?`);
  }
  return out.slice(0, 4);
}

function productAngle(product: Product): string {
  const tags = product.tags.map((t) => t.toLowerCase());
  if (tags.some((t) => t.includes("ohlcv") || t.includes("price") || t.includes("return"))) return "backtest";
  if (tags.some((t) => t.includes("esg") || t.includes("climate"))) return "sustainability analysis";
  if (tags.some((t) => t.includes("research") || t.includes("analyst"))) return "research workflow";
  if (tags.some((t) => t.includes("dfast") || t.includes("stress"))) return "stress test";
  if (tags.some((t) => t.includes("bond") || t.includes("treasury"))) return "fixed-income view";
  return "subscriber analysis";
}

function buildModelPrompts(model: Model): string[] {
  const out: string[] = [];
  out.push(`What inputs do I need to supply?`);
  out.push(`How is this model calibrated?`);
  if (model.productionMode === "clean-room") {
    out.push(`How does the Clean Room flow work?`);
  } else {
    out.push(`Show me an API call`);
  }
  out.push(`How is this priced?`);
  return out.slice(0, 4);
}
