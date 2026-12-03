/**
 * Marketplace listings — the public-facing bundles a data provider publishes
 * to Databricks Marketplace. Each listing groups multiple data products
 * together with supporting assets (notebooks, dashboards, Genie spaces,
 * Vector Search indexes, AI agents).
 *
 * Bundle composition is derived from each product's `genieUseCaseId` so the
 * three demo listings line up with the three Genie use cases.
 */
import { PRODUCTS, type Product } from "@/lib/products";
import { USE_CASES, getUseCase, type UseCase } from "@/lib/use-cases";

export type NotebookAsset = { name: string; description: string };
export type DashboardAsset = { name: string; description: string };
export type AiAsset = {
  name: string;
  type: "Genie Space" | "Vector Search Index" | "AI Agent";
  description: string;
};

export type MarketplaceListing = {
  id: string;
  title: string;
  tagline: string;
  provider: string;
  category: string;
  description: string;
  highlights: string[];
  /** Tables included in the share. */
  tables: Product[];
  notebooks: NotebookAsset[];
  dashboards: DashboardAsset[];
  aiAssets: AiAsset[];
  pricing: {
    tier: "Free Preview" | "Standard" | "Premium";
    mode: "instant" | "request";
    description: string;
  };
  ratings: { stars: number; count: number };
  useCase: UseCase;
  /**
   * URL to the real Databricks Marketplace listing. Set per-listing as the
   * listings are published. Falls back to the workspace's Marketplace landing
   * page when unset.
   */
  externalUrl: string;
};

const NOTEBOOK_BUNDLES: Record<string, NotebookAsset[]> = {
  "equity-markets": [
    { name: "01_sector_attribution.ipynb", description: "Daily P&L attribution across GICS sectors with sub-industry drill-down." },
    { name: "02_factor_backtest.ipynb",   description: "Backtest a Value / Momentum / Quality factor sleeve across the S&P 500." },
    { name: "03_corporate_action_audit.ipynb", description: "Reconstruct adjusted prices from raw OHLCV + corporate actions; verify total-return math." },
  ],
  "bond-risk": [
    { name: "01_yield_curve_inversion.ipynb", description: "Track 10Y-2Y inversion as a recession signal; cross-check with credit spread regimes." },
    { name: "02_ig_vs_hy_total_return.ipynb",  description: "Rolling total-return analysis of IG vs HY across rate regimes." },
    { name: "03_fixed_income_factor_lens.ipynb", description: "Decompose bond ETF returns into duration, credit, and FX exposures." },
  ],
  "stress-testing": [
    { name: "01_capital_under_severely_adverse.ipynb", description: "Apply the DFAST Severely Adverse path to top-25 bank balance sheets." },
    { name: "02_revenue_sensitivity.ipynb",            description: "Quarterly net interest income sensitivity by scenario × bank." },
    { name: "03_systemic_concentration.ipynb",         description: "Concentration risk in GSIB vs Regional banks across scenarios." },
  ],
};

const DASHBOARD_BUNDLES: Record<string, DashboardAsset[]> = {
  "equity-markets": [
    { name: "S&P 500 Sector Heatmap",        description: "Daily and YTD sector returns, breadth indicators, momentum signals." },
    { name: "Dividend Coverage Monitor",     description: "Trailing 12-month dividends paid by sector with payout-ratio rails." },
  ],
  "bond-risk": [
    { name: "Treasury Curve Live",           description: "1M-30Y constant-maturity yields, 2Y/10Y inversion signal, daily moves." },
    { name: "Credit Spread Dashboard",       description: "IG/HY corporate spreads by rating tier with regime overlays." },
    { name: "Bond ETF Performance",          description: "OHLCV + total return across IG, HY, Treasury, MBS, muni, EM, TIPS." },
  ],
  "stress-testing": [
    { name: "Bank Capital & Earnings",       description: "Top-25 US banks: capital ratios, ROE, NIM, period-over-period deltas." },
    { name: "DFAST Scenario Browser",        description: "9-quarter projection paths for Baseline / Adverse / Severely Adverse scenarios." },
  ],
};

const AI_BUNDLES: Record<string, AiAsset[]> = {
  "equity-markets": [
    { name: "Equity Markets Genie",       type: "Genie Space",          description: "Natural-language exploration of S&P 500 returns, sector trends, and corporate actions." },
    { name: "Company Description VS Index", type: "Vector Search Index", description: "Embeddings over company names + sectors for semantic similarity + RAG." },
    { name: "Equity Analyst Agent",       type: "AI Agent",             description: "Supervisor agent that combines SQL, VS, and external news to answer multi-step research questions." },
  ],
  "bond-risk": [
    { name: "Bond Risk Genie",            type: "Genie Space",          description: "Natural-language exploration of bond ETFs, Treasury curves, and credit spread regimes." },
    { name: "FRED Series VS Index",       type: "Vector Search Index",  description: "Embeddings over FRED series names + descriptions for finding relevant macro signals." },
  ],
  "stress-testing": [
    { name: "Stress Testing Genie",       type: "Genie Space",          description: "Natural-language exploration of bank financials and DFAST scenarios." },
    { name: "Capital Planning Agent",     type: "AI Agent",             description: "Multi-step agent that runs scenario impact analyses and drafts capital memo summaries." },
  ],
};

const TAGLINES: Record<string, string> = {
  "equity-markets": "S&P 500 reference data, daily OHLCV, and corporate actions — fully ground-truthed and reconciled.",
  "bond-risk":      "US fixed income coverage: bond ETF universe, Treasury yields, corporate spreads, and FRED macro signals.",
  "stress-testing": "Top-25 US bank financials with DFAST-style supervisory stress scenarios derived from real historical paths.",
};

const HIGHLIGHTS: Record<string, string[]> = {
  "equity-markets": [
    "503 S&P 500 constituents with GICS sector + sub-industry classification",
    "2 years of daily OHLCV + adjusted close for total-return analysis",
    "50K+ corporate-action events: dividends and splits, fully reconciled",
    "Includes a pre-built sector heatmap dashboard, 3 sample notebooks, and a Genie space",
  ],
  "bond-risk": [
    "20 curated bond ETFs spanning IG, HY, Treasury, MBS, muni, EM, TIPS",
    "166K+ FRED observations: Treasury yields, corporate spreads, macro indicators",
    "10K+ rows of daily ETF OHLCV — total return ready",
    "Includes Treasury curve + credit spread dashboards and a Vector Search index over FRED",
  ],
  "stress-testing": [
    "25 US bank holding companies covering the CCAR/DFAST regulatory universe",
    "9K+ quarterly income statement + balance sheet line items",
    "3 DFAST-style scenarios (Baseline / Adverse / Severely Adverse) derived from real FRED paths",
    "Capital Planning Agent: a supervisor agent for scenario impact analyses",
  ],
};

// Workspace-scoped Marketplace landing — falls back here when a specific
// listing URL hasn't been set on a bundle yet. Once each listing is
// published, replace with the listing-specific URL on the LISTING below.
const MARKETPLACE_FALLBACK_URL = `${
  process.env.NEXT_PUBLIC_DATABRICKS_HOST ?? ""
}/marketplace`;

const EXTERNAL_URLS: Record<string, string> = {
  // Add real listing URLs here as they're published, e.g.:
  // "equity-markets": "https://<workspace-host>/marketplace/consumer/listings/<uuid>",
};

export const LISTINGS: MarketplaceListing[] = USE_CASES.map((uc) => {
  const tables = PRODUCTS.filter((p) => p.genieUseCaseId === uc.id);
  const listingId = `helix-${uc.id}`;
  return {
    id: listingId,
    title: `Helix — ${uc.title}`,
    tagline: TAGLINES[uc.id] ?? uc.blurb,
    provider: "Helix Data Solutions",
    category: uc.category,
    description: uc.blurb,
    highlights: HIGHLIGHTS[uc.id] ?? [],
    tables,
    notebooks: NOTEBOOK_BUNDLES[uc.id] ?? [],
    dashboards: DASHBOARD_BUNDLES[uc.id] ?? [],
    aiAssets: AI_BUNDLES[uc.id] ?? [],
    pricing: {
      tier: "Free Preview",
      mode: "instant",
      description: "Self-serve access for the demo period; full subscription plans available at GA.",
    },
    ratings: { stars: 4.8, count: 27 + (uc.id.length % 9) }, // deterministic
    useCase: uc,
    externalUrl: EXTERNAL_URLS[uc.id] ?? MARKETPLACE_FALLBACK_URL,
  };
});

export function getListing(id: string): MarketplaceListing | undefined {
  return LISTINGS.find((l) => l.id === id);
}

export function getListingForProduct(productId: string): MarketplaceListing | undefined {
  const product = PRODUCTS.find((p) => p.id === productId);
  if (!product?.genieUseCaseId) return undefined;
  return getListing(`helix-${product.genieUseCaseId}`);
}

void getUseCase; // keep import for re-export potential
