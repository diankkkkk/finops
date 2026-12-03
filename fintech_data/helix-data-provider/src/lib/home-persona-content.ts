/**
 * Per-persona Home page content.
 *
 * Home is reframed as a real-time signal inbox + workflow launcher tailored
 * to the active subscriber. It's NOT a catalog directory — links go to the
 * actual consumption surface for the workflow type:
 *   - market move / spread / sector → /markets
 *   - company-specific signal       → /companies/<TICKER>
 *   - research note hit             → /research#<RPT-ID>
 *   - desk alert                    → /desks
 *   - data-prep / SQL               → /workbench
 *   - new dataset / subscription    → /products/<id>   (catalog, sparingly)
 *
 * Each persona gets:
 *   - greeting blurb
 *   - market KPI row (4 tiles)
 *   - SIGNALS feed (5-6 timestamped real-time signals)
 *   - WATCHLIST (5-8 tickers — from persona_watchlists data we loaded)
 *   - WORKFLOWS (3 AI-curated tiles, deep-linked)
 *   - "what's new" notes
 */

export type HomeKpi = {
  label: string;
  value: string;
  delta: string;
  tone: "up" | "down" | "neutral";
  sub: string;
};

export type HomeSignalKind =
  | "earnings"
  | "spread"
  | "sector"
  | "research"
  | "factor"
  | "esg"
  | "vol"
  | "macro"
  | "data"
  | "trial"
  | "ontology"
  | "watchlist";

export type HomeSignal = {
  /** Drives the icon + accent color */
  kind: HomeSignalKind;
  /** When it happened — human readable. */
  when: string;
  /** The headline subscribers actually scan. Lead with the move/fact. */
  headline: string;
  /** One-line supporting context. */
  detail?: string;
  /** Where clicking the signal takes them. Goes to the workflow surface,
   *  not /products unless explicitly catalog-discovery. */
  href: string;
  /** Optional action label that overrides the default "Investigate →". */
  action?: string;
};

export type HomeWatchlistItem = {
  ticker: string;
  name: string;
  /** Recent price action — short to fit the rail. */
  change: string;
  tone: "up" | "down" | "neutral";
};

export type HomeWorkflow = {
  title: string;
  category: string;
  blurb: string;
  href: string;
  spark: number[];
  sparkTone: "up" | "down" | "neutral";
  /** When true, the card renders with a "preview" stamp (out-of-entitlement). */
  preview?: boolean;
};

export type HomeWhatsNew = {
  tag: string;
  toneClass: string;
  body: string;
};

export type PersonaHomeContent = {
  blurb: string;
  kpis: HomeKpi[];
  signals: HomeSignal[];
  watchlist: HomeWatchlistItem[];
  workflows: HomeWorkflow[];
  whatsNew: HomeWhatsNew[];
};

/**
 * Time-of-day greeting. Computed at CALL TIME, not module load. Callers
 * should invoke this from a `useEffect` (or other client-side hook) and
 * pass the result into state — otherwise the SSR render uses the
 * server's hour and the client hydrates with its own hour, producing a
 * React hydration mismatch (e.g., server says "Good afternoon" while
 * the user's browser computes "Good evening"). A simple `"Hello"` is
 * used as the SSR-safe fallback when called server-side / during the
 * first render.
 */
export function homeGreetingFor(firstName: string): string {
  if (typeof window === "undefined") return `Hello, ${firstName}`;
  const h = new Date().getHours();
  const tod =
    h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
  return `${tod}, ${firstName}`;
}

/* ── per-persona content ─────────────────────────────────────────── */

const ALICE: PersonaHomeContent = {
  blurb:
    "Five signals worth your attention this morning — biggest factor + ESG shifts across the names you cover, and a research drop on AI infrastructure.",
  kpis: [
    { label: "S&P 500",          value: "5,932", delta: "+0.74%", tone: "up",   sub: "last close" },
    { label: "Quality factor",   value: "+0.42σ", delta: "+0.08σ", tone: "up",   sub: "1w" },
    { label: "ESG Leaders Index", value: "118.4", delta: "+1.2%",  tone: "up",   sub: "1w" },
    { label: "10Y Treasury",     value: "4.32%", delta: "-3bp",   tone: "down", sub: "intraday" },
  ],
  signals: [
    { kind: "factor",   when: "2m ago",  headline: "Quality factor +0.18σ in IT over the last 3 sessions",            detail: "Driven by AAPL, MSFT, NVDA. May change your factor model's IT overweight.", href: "/markets",                                action: "Open factor view →" },
    { kind: "research", when: "12m ago", headline: "RPT-001: AI capex cycle reshaping S&P 500 sector weights",        detail: "Touches 6 names you cover. Helix Research's most-cited note this quarter.",     href: "/research#RPT-001",                       action: "Read note →" },
    { kind: "esg",      when: "1h ago",  headline: "XOM climate score drops F → was D last quarter",                  detail: "Scope-3 disclosure flagged. May affect your ESG screen.",                        href: "/companies/XOM",                          action: "Open issuer →" },
    { kind: "earnings", when: "this morning", headline: "AAPL beat Q2 by 50bps — quality + low-vol exposures stable", detail: "Revenue +5% YoY. Factor exposures unchanged from last review.",                   href: "/companies/AAPL",                          action: "Open profile →" },
    { kind: "sector",   when: "3h ago",  headline: "Energy sector ESG dispersion widening — XOM vs CVX gap at 12pts", detail: "Useful for relative-value pair trades in your sustainability mandate.",          href: "/markets",                                 action: "Investigate →" },
  ],
  watchlist: [
    { ticker: "AAPL", name: "Apple Inc.",              change: "+0.74%", tone: "up" },
    { ticker: "MSFT", name: "Microsoft Corporation",   change: "+0.37%", tone: "up" },
    { ticker: "NVDA", name: "NVIDIA Corporation",      change: "+0.71%", tone: "up" },
    { ticker: "JPM",  name: "JPMorgan Chase & Co.",    change: "-0.72%", tone: "down" },
    { ticker: "JNJ",  name: "Johnson & Johnson",       change: "-0.58%", tone: "down" },
    { ticker: "XOM",  name: "Exxon Mobil Corporation", change: "-1.79%", tone: "down" },
    { ticker: "BLK",  name: "BlackRock, Inc.",         change: "+1.24%", tone: "up" },
    { ticker: "TSLA", name: "Tesla, Inc.",             change: "-1.50%", tone: "down" },
  ],
  workflows: [
    { title: "Cross-sector factor monitor", category: "Markets",   blurb: "Today's biggest factor moves across the names in your portfolio.",                  href: "/markets",       spark: [12, 15, 11, 14, 18, 16, 19, 22, 20, 24], sparkTone: "up" },
    { title: "Research synthesis",          category: "Research",  blurb: "Top 5 themes Helix research is writing about this week, cross-referenced to AAPL.", href: "/research",      spark: [9, 10, 11, 12, 14, 16, 15, 17, 18, 19],  sparkTone: "up" },
    { title: "ESG portfolio scan",          category: "Risk",      blurb: "Score changes for your top-25 holdings since last review.",                          href: "/markets",    spark: [22, 19, 17, 18, 14, 12, 13, 11, 10, 12], sparkTone: "down" },
  ],
  whatsNew: [
    { tag: "New",    toneClass: "text-emerald-700 bg-emerald-50", body: "Factor signal pack now live in the Equity Markets Genie space." },
    { tag: "Data",   toneClass: "text-blue-700 bg-blue-50",       body: "ESG Leaders Index + Climate scores joined to S&P 500 — query via SQL or Genie." },
  ],
};

const PRIYA: PersonaHomeContent = {
  blurb:
    "Pick up where you left off. Backtest data is refreshed, two new join keys are ready, and your last sample SQL is one click away.",
  kpis: [
    { label: "S&P 500",          value: "5,932",  delta: "+0.74%", tone: "up",   sub: "last close" },
    { label: "IT sector 5d",     value: "+1.6%",  delta: "+0.4pp", tone: "up",   sub: "leading" },
    { label: "Quality factor",   value: "+0.42σ", delta: "+0.08σ", tone: "up",   sub: "1w" },
    { label: "10Y Treasury",     value: "4.32%",  delta: "-3bp",   tone: "down", sub: "intraday" },
  ],
  signals: [
    { kind: "data",      when: "8m ago",  headline: "equity_prices_daily refreshed with the latest close",     detail: "All 503 constituents updated. Backtests using close-of-business are now current.",  href: "/workbench",                action: "Open workbench →" },
    { kind: "ontology",  when: "1h ago",  headline: "New join key declared: equity_universe ↔ news_events",      detail: "Faster lookup for ticker-by-event research. Sample SQL added.",                       href: "/products/equity-universe", action: "See schema →" },
    { kind: "research",  when: "2h ago",  headline: "Alice asked: 'pull AAPL + MSFT + NVDA factor exposures'",   detail: "Working set she sent over for the AI-capex memo. Pre-populated query in workbench.",  href: "/workbench",                action: "Open query →" },
    { kind: "factor",    when: "yesterday", headline: "Quality factor methodology updated — see RPT-019",         detail: "Recalibration affects 14 names in your working set. Alice flagged this.",            href: "/research#RPT-019",         action: "Read note →" },
    { kind: "watchlist", when: "yesterday", headline: "NVDA filed corporate action — 4-for-1 split announced",    detail: "Survivorship-adjustment update needed on your backtest. Lookup pattern in workbench.", href: "/companies/NVDA",         action: "Check NVDA →" },
  ],
  watchlist: [
    { ticker: "AAPL", name: "Apple Inc.",              change: "+0.74%", tone: "up" },
    { ticker: "MSFT", name: "Microsoft Corporation",   change: "+0.37%", tone: "up" },
    { ticker: "NVDA", name: "NVIDIA Corporation",      change: "+0.71%", tone: "up" },
    { ticker: "JPM",  name: "JPMorgan Chase & Co.",    change: "-0.72%", tone: "down" },
  ],
  workflows: [
    { title: "Daily total-return query",    category: "Workbench", blurb: "Window-functions + QUALIFY pattern. Pre-loaded with today's data refresh.", href: "/workbench",                            spark: [10, 12, 11, 13, 14, 16, 15, 18, 17, 20], sparkTone: "up" },
    { title: "Corporate actions check",      category: "Data prep", blurb: "Survivorship-safe join for dividends + splits on Alice's tickers.",        href: "/products/corporate-actions",            spark: [5, 6, 7, 7, 9, 8, 10, 11, 10, 12],       sparkTone: "up" },
    { title: "Research → ticker lookup",     category: "Retrieval", blurb: "Find every analyst note that mentions a specific name, with one SQL.",     href: "/products/analyst-reports",              spark: [9, 10, 11, 12, 14, 16, 15, 17, 18, 19],  sparkTone: "up" },
  ],
  whatsNew: [
    { tag: "Schema", toneClass: "text-blue-700 bg-blue-50",       body: "equity_prices_daily added `adj_close_change` derived column." },
    { tag: "Sample", toneClass: "text-emerald-700 bg-emerald-50", body: "Three new sample SQL queries on the Corporate Actions page." },
  ],
};

const MARCUS: PersonaHomeContent = {
  blurb:
    "Cross-asset signals, fast. Spreads, curve, sector dispersion — anything notable you'd want a 60-second look at before the open.",
  kpis: [
    { label: "S&P 500", value: "5,932",  delta: "+0.74%", tone: "up",   sub: "last close" },
    { label: "2s10s",   value: "+18bp",  delta: "+3bp",   tone: "up",   sub: "1d" },
    { label: "DXY",     value: "104.8",  delta: "-0.3%",  tone: "down", sub: "1d" },
    { label: "VIX",     value: "14.6",   delta: "-0.8",   tone: "down", sub: "intraday" },
  ],
  signals: [
    { kind: "spread",   when: "5m ago",  headline: "IG OAS +4bp this morning — first widening since rate-cut",     detail: "Watch HY for follow-through; HYG/LQD pair re-stretching.",                       href: "/markets",                   action: "Open curve →" },
    { kind: "sector",   when: "20m ago", headline: "Tech +1.1% vs Energy -0.8% — dispersion at 6-week wide",       detail: "Cross-sectional momentum at a regime-change threshold per RPT-043.",             href: "/markets",                   action: "Sector view →" },
    { kind: "macro",    when: "1h ago",  headline: "10y vs 2y un-inversion continuing — +18bp",                    detail: "Steepening playbook live in RPT-010. Bond-ETF positioning likely shifting.",      href: "/research#RPT-010",          action: "Read note →" },
    { kind: "vol",      when: "this morning", headline: "VIX -0.8 to 14.6 — implied < realized for the first time", detail: "Compressed vol regime. Look for breakout vs continuation in the next 5 sessions.", href: "/markets",                action: "Open dashboard →" },
    { kind: "earnings", when: "yesterday", headline: "NVDA Q1 beat 80bps, but guidance flat — momentum decelerating", detail: "Combined with sector-momentum decel signal: consider trimming.",                  href: "/companies/NVDA",            action: "Open NVDA →" },
  ],
  watchlist: [
    { ticker: "NVDA", name: "NVIDIA Corporation",   change: "+0.71%", tone: "up" },
    { ticker: "TSLA", name: "Tesla, Inc.",          change: "-1.50%", tone: "down" },
    { ticker: "AAPL", name: "Apple Inc.",           change: "+0.74%", tone: "up" },
    { ticker: "JPM",  name: "JPMorgan Chase & Co.", change: "-0.72%", tone: "down" },
    { ticker: "XOM",  name: "Exxon Mobil",          change: "-1.79%", tone: "down" },
    { ticker: "META", name: "Meta Platforms, Inc.", change: "-1.27%", tone: "down" },
    { ticker: "BLK",  name: "BlackRock, Inc.",      change: "+1.24%", tone: "up" },
    { ticker: "GS",   name: "Goldman Sachs Group",  change: "-0.43%", tone: "down" },
  ],
  workflows: [
    { title: "Cross-asset relative value",  category: "Markets",     blurb: "IG vs HY, equities vs bonds, sector dispersion. Today vs 30d.",             href: "/markets",     spark: [16, 14, 18, 17, 20, 19, 22, 21, 23, 25], sparkTone: "up" },
    { title: "Curve + spread cockpit",       category: "Fixed Income", blurb: "2s10s, OAS, bond ETFs. The morning view in one canvas.",                   href: "/markets",  spark: [12, 11, 13, 12, 14, 13, 15, 14, 16, 17], sparkTone: "up" },
    { title: "Stress-test scenarios",        category: "Risk",        blurb: "Preview — not in your bundle. Add via Data Bundle Builder.",                    href: "/bundle-builder", spark: [22, 19, 17, 18, 14, 12, 13, 11, 10, 12], sparkTone: "down", preview: true },
  ],
  whatsNew: [
    { tag: "New",   toneClass: "text-emerald-700 bg-emerald-50", body: "Cross-asset views refresh hourly during market hours." },
    { tag: "Macro", toneClass: "text-blue-700 bg-blue-50",       body: "FRED yield-curve series joined to bond ETF spreads — one SQL." },
  ],
};

const SARAH: PersonaHomeContent = {
  blurb:
    "Today's flags worth surfacing to the IC. Lineage attached on every number, climate scenarios refreshed, audit log clean.",
  kpis: [
    { label: "60/40 1y",     value: "+7.4%", delta: "+0.2%", tone: "up",   sub: "vs target" },
    { label: "Funded ratio", value: "102%",  delta: "+1pp",  tone: "up",   sub: "Q-end" },
    { label: "10Y Treasury", value: "4.32%", delta: "-3bp",  tone: "down", sub: "intraday" },
    { label: "ESG coverage", value: "78%",   delta: "+4pp",  tone: "up",   sub: "of AUM" },
  ],
  signals: [
    { kind: "esg",     when: "30m ago", headline: "XOM climate score F — falls below your fiduciary minimum",        detail: "Triggers IC review per your investment policy. Lineage attached.",                  href: "/companies/XOM",     action: "Open issuer →" },
    { kind: "data",    when: "1h ago",  headline: "Total-return Metric View v2 published — certified by governance", detail: "Replaces the ad-hoc query. Drift report shows max diff of 0.02% vs old method.",     href: "/ontology",          action: "Review lineage →" },
    { kind: "macro",   when: "2h ago",  headline: "Climate scenario refreshed: severely-adverse path -8.4%",         detail: "Affects your 30-year horizon stress test. Run the rebuilt scenario.",               href: "/markets",        action: "Open scenario →" },
    { kind: "vol",     when: "yesterday", headline: "Duration drift from policy target widened to 0.6yr",            detail: "Trigger threshold is 0.5yr. Rebalance memo template pre-filled.",                    href: "/markets",        action: "Open dashboard →" },
    { kind: "watchlist", when: "yesterday", headline: "BLK announced new climate stewardship policy",                detail: "Impacts your aligned-investor strategy. Worth a board note.",                        href: "/companies/BLK",     action: "Open BLK →" },
  ],
  watchlist: [
    { ticker: "AAPL", name: "Apple Inc.",          change: "+0.74%", tone: "up" },
    { ticker: "JNJ",  name: "Johnson & Johnson",   change: "-0.58%", tone: "down" },
    { ticker: "MSFT", name: "Microsoft Corp.",     change: "+0.37%", tone: "up" },
    { ticker: "WMT",  name: "Walmart Inc.",        change: "+1.94%", tone: "up" },
    { ticker: "BLK",  name: "BlackRock, Inc.",     change: "+1.24%", tone: "up" },
    { ticker: "PG",   name: "Procter & Gamble Co.", change: "-0.99%", tone: "down" },
    { ticker: "JPM",  name: "JPMorgan Chase & Co.", change: "-0.72%", tone: "down" },
  ],
  workflows: [
    { title: "Strategic allocation review", category: "Allocation", blurb: "Drift from policy targets, with lineage to source.",                href: "/markets", spark: [9, 10, 10, 11, 12, 12, 13, 14, 14, 15],  sparkTone: "up" },
    { title: "ESG & climate scan",           category: "ESG",        blurb: "Score changes by holding — flagged vs your fiduciary minimum.",     href: "/markets", spark: [10, 11, 12, 11, 13, 14, 13, 15, 14, 16],  sparkTone: "up" },
    { title: "Research access add-on",        category: "Trial",      blurb: "Preview — analyst notes coverage isn't in your bundle yet.",       href: "/bundle-builder", spark: [11, 12, 13, 14, 15, 17, 16, 18, 19, 20], sparkTone: "up", preview: true },
  ],
  whatsNew: [
    { tag: "Audit", toneClass: "text-blue-700 bg-blue-50",        body: "Every Genie query logged to system.access.audit with lineage." },
    { tag: "New",   toneClass: "text-emerald-700 bg-emerald-50",  body: "Certified Metric Views available for total return + drawdown." },
  ],
};

const DIANA: PersonaHomeContent = {
  blurb:
    "Welcome to your Helix trial. A few notable things in the data you DO have access to, and a preview of what unlocks next.",
  kpis: [
    { label: "Trial days left",   value: "12",     delta: "of 14",  tone: "neutral", sub: "renewal: free" },
    { label: "Products in trial", value: "2",      delta: "of 12",  tone: "neutral", sub: "available to unlock" },
    { label: "S&P 500",           value: "5,932",  delta: "+0.74%", tone: "up",      sub: "covered in your trial" },
    { label: "FTSE 100",          value: "8,210",  delta: "+0.4%",  tone: "up",      sub: "available to add" },
  ],
  signals: [
    { kind: "trial",     when: "now",      headline: "12 days left in your trial — extend free for another 14",        detail: "Use the request form. No card required.",                                         href: "/licenses",                  action: "Manage trial →" },
    { kind: "research",  when: "1h ago",   headline: "RPT-019 published — 'Quality factor in mega-cap tech'",          detail: "Free to read in your trial. Touches AAPL + MSFT (which you have access to).",     href: "/research#RPT-019",          action: "Read note →" },
    { kind: "earnings",  when: "this morning", headline: "AAPL Q2 beat — short version of what changed",                detail: "Apple is in your equity_universe trial. Want a deeper look?",                     href: "/companies/AAPL",            action: "Open profile →" },
    { kind: "watchlist", when: "yesterday", headline: "MSFT factor exposures unlocked in preview",                     detail: "See an example of what the Equity Universe Enriched product looks like.",        href: "/companies/MSFT",            action: "Open MSFT →" },
    { kind: "data",      when: "yesterday", headline: "Try the Genie space — natural language SQL over S&P 500",       detail: "Included in your trial. Ask 'show me top 10 tickers by return YTD' to get started.", href: "/products/equity-universe", action: "Try Genie →" },
  ],
  watchlist: [
    { ticker: "AAPL",  name: "Apple Inc.",            change: "+0.74%", tone: "up" },
    { ticker: "MSFT",  name: "Microsoft Corporation", change: "+0.37%", tone: "up" },
    { ticker: "GOOGL", name: "Alphabet Inc.",         change: "+0.25%", tone: "up" },
  ],
  workflows: [
    { title: "Explore your trial data",       category: "Reference",   blurb: "Equity Universe + Analyst Reports. What's available right now.",  href: "/products/equity-universe", spark: [10, 11, 12, 13, 13, 14, 15, 16, 17, 18], sparkTone: "up" },
    { title: "Preview a research note",       category: "Research",    blurb: "Five of the 50 notes are unlocked in your trial.",                href: "/products/analyst-reports", spark: [8, 9, 11, 12, 13, 15, 14, 16, 17, 19],   sparkTone: "up" },
    { title: "See a Bond Risk dashboard",     category: "Preview",     blurb: "Preview only — upgrade to add fixed-income coverage.",            href: "/bundle-builder",            spark: [12, 11, 14, 13, 16, 15, 17, 16, 18, 17], sparkTone: "up", preview: true },
  ],
  whatsNew: [
    { tag: "Trial", toneClass: "text-amber-700 bg-amber-50",     body: "12 days remaining. Add Bond Risk + Stress Testing to extend coverage." },
    { tag: "Tip",   toneClass: "text-blue-700 bg-blue-50",       body: "Try the right-side Helix AI — ask 'what's in my trial?'" },
  ],
};

export function homeContentFor(personaId: string): PersonaHomeContent {
  switch (personaId) {
    case "alice-acme":
      return ALICE;
    case "priya-acme":
      return PRIYA;
    case "marcus-helios":
      return MARCUS;
    case "sarah-beacon":
      return SARAH;
    case "diana-compass":
      return DIANA;
    default:
      return ALICE;
  }
}
