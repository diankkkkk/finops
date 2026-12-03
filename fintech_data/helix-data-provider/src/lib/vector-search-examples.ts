/**
 * Per-product canned Vector Search examples — the "Try it" widget shows
 * realistic-looking semantic search results without a real index. The user
 * picks (or types something close to) one of these example queries and
 * gets a ranked list back.
 *
 * Only products with meaningful text content are surfaced; pure-numeric
 * products (prices_daily, financials_quarterly, etc.) don't appear here.
 */

export type VectorResult = {
  id: string;          // e.g., "NVDA", "TLT", "T10Y2Y"
  title: string;       // primary display name
  subtitle?: string;   // secondary context — sector / category / etc.
  snippet?: string;    // optional one-line excerpt
  score: number;       // 0..1 similarity
};

export type VectorExample = {
  query: string;
  results: VectorResult[];
};

export type VectorSearchProductExamples = {
  /** Short hint used as the input placeholder. */
  placeholder: string;
  /** Text shown above the sample query chips. */
  chipLabel: string;
  examples: VectorExample[];
};

export const VECTOR_EXAMPLES: Record<string, VectorSearchProductExamples> = {
  "equity-universe": {
    placeholder: "Try: 'renewable energy companies'",
    chipLabel: "Examples",
    examples: [
      {
        query: "renewable energy and clean power",
        results: [
          { id: "ENPH", title: "Enphase Energy",       subtitle: "Information Technology · Solar inverters",          score: 0.94 },
          { id: "NEE",  title: "NextEra Energy",       subtitle: "Utilities · Largest US wind & solar utility",       score: 0.91 },
          { id: "FSLR", title: "First Solar",          subtitle: "Information Technology · Thin-film PV modules",     score: 0.89 },
          { id: "SEDG", title: "SolarEdge Technologies", subtitle: "Information Technology · Power optimizers",       score: 0.86 },
          { id: "PWR",  title: "Quanta Services",      subtitle: "Industrials · Electrical infra & renewables",       score: 0.83 },
        ],
      },
      {
        query: "AI semiconductors",
        results: [
          { id: "NVDA", title: "NVIDIA",               subtitle: "Information Technology · AI accelerators",          score: 0.96 },
          { id: "AVGO", title: "Broadcom",             subtitle: "Information Technology · Custom AI silicon",        score: 0.93 },
          { id: "AMD",  title: "Advanced Micro Devices", subtitle: "Information Technology · GPUs + datacenter CPUs", score: 0.90 },
          { id: "MRVL", title: "Marvell Technology",   subtitle: "Information Technology · AI networking",            score: 0.86 },
          { id: "ARM",  title: "Arm Holdings",         subtitle: "Information Technology · Chip IP for AI inference", score: 0.83 },
        ],
      },
      {
        query: "defense and aerospace",
        results: [
          { id: "LMT", title: "Lockheed Martin", subtitle: "Industrials · Defense systems",         score: 0.94 },
          { id: "RTX", title: "RTX",             subtitle: "Industrials · Pratt & Whitney, Collins", score: 0.92 },
          { id: "NOC", title: "Northrop Grumman", subtitle: "Industrials · Aerospace, missile defense", score: 0.90 },
          { id: "GD",  title: "General Dynamics", subtitle: "Industrials · Combat systems, IT",      score: 0.88 },
          { id: "BA",  title: "Boeing",          subtitle: "Industrials · Commercial + defense aircraft", score: 0.85 },
        ],
      },
    ],
  },

  "bond-etf-universe": {
    placeholder: "Try: 'inflation protection ETFs'",
    chipLabel: "Examples",
    examples: [
      {
        query: "inflation protection",
        results: [
          { id: "TIP",   title: "iShares TIPS Bond ETF",      subtitle: "TIPS · 7-yr avg duration",      score: 0.95 },
          { id: "SCHP",  title: "Schwab US TIPS ETF",         subtitle: "TIPS · Low expense ratio",      score: 0.91 },
          { id: "VTIP",  title: "Vanguard Short-Term TIPS",   subtitle: "TIPS · Short-end inflation",    score: 0.88 },
          { id: "STIP",  title: "iShares 0-5Y TIPS Bond ETF", subtitle: "TIPS · Front-end CPI hedge",    score: 0.84 },
        ],
      },
      {
        query: "high yield credit",
        results: [
          { id: "HYG",  title: "iShares iBoxx HY Corporate", subtitle: "High Yield · Most liquid HY ETF", score: 0.94 },
          { id: "JNK",  title: "SPDR Bloomberg HY Bond",     subtitle: "High Yield · Bloomberg index",    score: 0.91 },
          { id: "HYLB", title: "Xtrackers USD HY",           subtitle: "High Yield · Lower fees",         score: 0.87 },
          { id: "USHY", title: "iShares Broad USD HY",       subtitle: "High Yield · Broader universe",   score: 0.84 },
        ],
      },
      {
        query: "long duration treasury",
        results: [
          { id: "TLT",  title: "iShares 20+ Year Treasury",  subtitle: "Treasury · Long duration",    score: 0.95 },
          { id: "EDV",  title: "Vanguard Extended Duration", subtitle: "Treasury · STRIPS",          score: 0.92 },
          { id: "IEF",  title: "iShares 7-10 Year Treasury", subtitle: "Treasury · Belly of curve",   score: 0.88 },
          { id: "GOVT", title: "iShares US Treasury Bond",   subtitle: "Treasury · Full-curve",       score: 0.84 },
        ],
      },
    ],
  },

  "bank-universe": {
    placeholder: "Try: 'systemically important banks'",
    chipLabel: "Examples",
    examples: [
      {
        query: "global systemically important banks",
        results: [
          { id: "JPM", title: "JPMorgan Chase",            subtitle: "GSIB · Largest US bank",        score: 0.96 },
          { id: "BAC", title: "Bank of America",           subtitle: "GSIB · Universal banking",      score: 0.93 },
          { id: "C",   title: "Citigroup",                 subtitle: "GSIB · Global wholesale",       score: 0.91 },
          { id: "WFC", title: "Wells Fargo",               subtitle: "GSIB · Consumer + commercial",  score: 0.88 },
        ],
      },
      {
        query: "regional bank exposure",
        results: [
          { id: "TFC", title: "Truist Financial",   subtitle: "Large · Southeast US",     score: 0.92 },
          { id: "USB", title: "US Bancorp",         subtitle: "Large · Midwest US",        score: 0.90 },
          { id: "PNC", title: "PNC Financial",      subtitle: "Large · Mid-Atlantic",      score: 0.88 },
          { id: "KEY", title: "KeyCorp",            subtitle: "Regional · Ohio",           score: 0.84 },
          { id: "MTB", title: "M&T Bank",           subtitle: "Regional · NY/NJ/CT",       score: 0.82 },
        ],
      },
      {
        query: "custody and asset servicing",
        results: [
          { id: "BK",   title: "Bank of New York Mellon", subtitle: "Custodian · #1 by AUC",          score: 0.96 },
          { id: "STT",  title: "State Street",            subtitle: "Custodian · Asset servicing",     score: 0.94 },
          { id: "NTRS", title: "Northern Trust",          subtitle: "Custodian · Wealth + asset mgmt", score: 0.91 },
        ],
      },
    ],
  },

  "fred-series": {
    placeholder: "Try: 'yield curve inversion signal'",
    chipLabel: "Examples",
    examples: [
      {
        query: "yield curve inversion",
        results: [
          { id: "T10Y2Y", title: "10Y - 2Y Treasury Spread",     subtitle: "Treasury Yield · Recession signal", score: 0.96 },
          { id: "T10Y3M", title: "10Y - 3M Treasury Spread",     subtitle: "Treasury Yield · NY Fed indicator", score: 0.92 },
          { id: "DGS10",  title: "10Y Treasury Constant Maturity", subtitle: "Treasury Yield · Benchmark",      score: 0.88 },
          { id: "DGS2",   title: "2Y Treasury Constant Maturity", subtitle: "Treasury Yield · Short anchor",    score: 0.85 },
        ],
      },
      {
        query: "credit spreads",
        results: [
          { id: "BAMLH0A0HYM2",    title: "US HY Corporate Spread (Master)",       subtitle: "Corporate Spread · HY broad",    score: 0.94 },
          { id: "BAMLC0A0CM",      title: "US IG Corporate Spread (Master)",   subtitle: "Corporate Spread · IG broad",    score: 0.91 },
          { id: "BAMLH0A1HYBB",    title: "US HY Corporate Spread · BB tier",            subtitle: "Corporate Spread · HY BB tier",  score: 0.88 },
          { id: "BAMLC0A4CBBB",    title: "US IG Corporate Spread · BBB tier",         subtitle: "Corporate Spread · IG BBB tier", score: 0.85 },
        ],
      },
      {
        query: "inflation indicators",
        results: [
          { id: "CPIAUCSL", title: "Consumer Price Index for All Urban", subtitle: "Macro · Headline CPI",           score: 0.95 },
          { id: "CPILFESL", title: "Core CPI (less food + energy)",      subtitle: "Macro · Sticky inflation",       score: 0.92 },
          { id: "PCEPI",    title: "Personal Consumption Expenditures Price Index", subtitle: "Macro · Fed's preferred", score: 0.88 },
          { id: "MICH",     title: "University of Michigan Inflation Expectations", subtitle: "Macro · Survey-based",   score: 0.83 },
        ],
      },
      {
        query: "labor market",
        results: [
          { id: "UNRATE", title: "Unemployment Rate",          subtitle: "Macro · Headline U-3",      score: 0.95 },
          { id: "PAYEMS", title: "Total Nonfarm Payrolls",     subtitle: "Macro · Jobs added monthly", score: 0.91 },
          { id: "CIVPART", title: "Labor Force Participation", subtitle: "Macro · Workforce size",    score: 0.85 },
          { id: "ICSA",   title: "Initial Unemployment Claims", subtitle: "Macro · Weekly indicator",  score: 0.82 },
        ],
      },
    ],
  },
};

export function getVectorExamples(productId: string): VectorSearchProductExamples | undefined {
  return VECTOR_EXAMPLES[productId];
}

/**
 * Match a user query to the closest canned example. Falls back to the first
 * example if nothing matches well. For the demo this gives "live"-feeling
 * results from any input without needing a real embedding model.
 */
export function matchExample(productId: string, q: string): VectorExample | undefined {
  const product = VECTOR_EXAMPLES[productId];
  if (!product) return undefined;
  const lower = q.trim().toLowerCase();
  if (!lower) return product.examples[0];
  // Score each example by # of overlapping words.
  const queryWords = new Set(lower.split(/\s+/).filter(Boolean));
  let best: VectorExample | undefined;
  let bestScore = 0;
  for (const ex of product.examples) {
    const exWords = new Set(ex.query.toLowerCase().split(/\s+/));
    let overlap = 0;
    for (const w of queryWords) if (exWords.has(w)) overlap++;
    if (overlap > bestScore) {
      bestScore = overlap;
      best = ex;
    }
  }
  return best ?? product.examples[0];
}
