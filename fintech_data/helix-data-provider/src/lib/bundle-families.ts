/**
 * Bundle families — the curated sets of products that can be combined into
 * a single Delta Share bundle. Cross-family combinations would require
 * separate shares (handled outside the Data Bundle Builder).
 *
 * Each family corresponds to a coherent buying motion — institutional
 * investors typically subscribe to a *family* of related data (e.g., all
 * the equity market data, or all the fixed-income macro signals), not to
 * random column slices across unrelated domains.
 */
import { PRODUCTS, type Product } from "@/lib/products";

export type BundleFamily = {
  id: string;
  name: string;
  tagline: string;
  description: string;
  /** Products that belong to this family. */
  productIds: string[];
  /** Per-family base monthly fee that overrides the per-product fee. */
  basePriceUsd?: number;
};

export const BUNDLE_FAMILIES: BundleFamily[] = [
  {
    id: "equity-insights",
    name: "Equity Insights",
    tagline: "S&P 500 reference data, daily prices, and corporate actions.",
    description:
      "The core equity market data stack. Ground-truthed constituent list, OHLCV+adjusted close history, and reconciled corporate actions — all joined on ticker so subscribers can reconstruct total returns, decompose dividend yield, or backtest sector tilts in one share.",
    productIds: ["equity-universe", "equity-prices-daily", "corporate-actions"],
    basePriceUsd: 800,
  },
  {
    id: "fixed-income",
    name: "Fixed Income & Macro",
    tagline: "Bond ETF universe + daily prices + FRED macro time series.",
    description:
      "End-to-end fixed-income coverage: bond ETF reference data, daily OHLCV with adjusted close for total-return work, and a curated FRED panel covering Treasury curves, corporate spreads, and core macro indicators. ETF prices join FRED series on date; ETF universe joins prices on ticker.",
    productIds: ["bond-etf-universe", "bond-etf-prices-daily", "fred-series"],
    basePriceUsd: 800,
  },
  {
    id: "stress-testing",
    name: "Stress Testing & Capital",
    tagline: "Top-25 US bank financials + DFAST-style supervisory scenarios.",
    description:
      "Top-25 US bank reference data, quarterly income statement & balance sheet line items in long format, and DFAST scenarios (Baseline / Adverse / Severely Adverse) sourced from real FRED historical paths. Bank universe joins quarterly financials on ticker; scenarios are applied conceptually across the bank set.",
    productIds: ["bank-universe", "bank-financials-quarterly", "macro-scenarios"],
    basePriceUsd: 1000,
  },
  {
    id: "research",
    name: "Helix Research",
    tagline: "Curated publisher-curated analyst research notes — text-heavy.",
    description:
      "Standalone family of unstructured research content. Best paired with a Vector Search index for semantic retrieval. Recipients typically subscribe alongside the relevant market-data family rather than instead of it.",
    productIds: ["analyst-reports"],
    basePriceUsd: 1500,
  },
];

export function getBundleFamily(id: string): BundleFamily | undefined {
  return BUNDLE_FAMILIES.find((f) => f.id === id);
}

export function getProductsForFamily(familyId: string): Product[] {
  const family = getBundleFamily(familyId);
  if (!family) return [];
  return family.productIds
    .map((id) => PRODUCTS.find((p) => p.id === id))
    .filter((p): p is Product => !!p);
}
