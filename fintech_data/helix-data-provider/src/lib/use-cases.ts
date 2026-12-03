/**
 * Helix demo use cases. Each maps to a Databricks Genie space.
 *
 * The /genie page now renders these via the Conversation API (custom UI),
 * not the iframe embed. Each space still has a "View in Databricks" link in
 * the panel header that builds `${NEXT_PUBLIC_DATABRICKS_HOST}/genie/rooms/<id>`
 * for direct workspace access during demos.
 *
 * Spaces live in the deployment workspace and ground on the demo schema
 * (equity markets, bond risk, stress test, research). The schema also hosts
 * the metric views the spaces query via MEASURE().
 *
 * IDs differ per workspace, so they are NOT in source: scripts/setup.sh
 * records the ones it creates in helix.config.env and scripts/deploy.sh bakes
 * them in as NEXT_PUBLIC_HELIX_* at build time. (Literal process.env.X access
 * is required for Next.js to inline them.)
 */
export type UseCase = {
  id: string;
  title: string;
  category: string;
  blurb: string;
  /** Genie space UUID. Build URL as `${host}/genie/rooms/${id}`. */
  genieSpaceId: string;
  /**
   * Databricks AI/BI Dashboard UUID for this use-case family. When set,
   * the product detail page renders a "Dashboard" tab that iframe-embeds
   * the published dashboard. Shared across all products in this use case.
   */
  dashboardId?: string;
  /** Tags rendered on tiles + detail page. */
  tags: string[];
};

export const USE_CASES: UseCase[] = [
  {
    id: "bond-risk",
    title: "Bond Risk Insights",
    category: "Fixed Income",
    blurb:
      "Explore US fixed income — bond ETF performance across IG, HY, Treasury, MBS, muni, EM, TIPS; Treasury yield curves; corporate spread indices.",
    genieSpaceId: process.env.NEXT_PUBLIC_HELIX_GENIE_BOND_RISK ?? "",
    dashboardId: process.env.NEXT_PUBLIC_HELIX_DASHBOARD_BOND_RISK || undefined,
    tags: ["Genie", "Bond ETFs", "Yield curves"],
  },
  {
    id: "equity-markets",
    title: "Equity Markets",
    category: "Equities",
    blurb:
      "Explore the S&P 500 with natural-language queries — daily returns, sector breakdowns, dividends, splits, and corporate actions.",
    genieSpaceId: process.env.NEXT_PUBLIC_HELIX_GENIE_EQUITY_MARKETS ?? "",
    dashboardId: process.env.NEXT_PUBLIC_HELIX_DASHBOARD_EQUITY_MARKETS || undefined,
    tags: ["Genie", "S&P 500", "Corporate actions"],
  },
  {
    id: "stress-testing",
    title: "Stress Testing & Capital",
    category: "Risk",
    blurb:
      "Top-25 US bank financials + DFAST-style supervisory scenarios (Baseline, Adverse, Severely Adverse) built from real FRED historical paths.",
    genieSpaceId: process.env.NEXT_PUBLIC_HELIX_GENIE_STRESS_TESTING ?? "",
    dashboardId: process.env.NEXT_PUBLIC_HELIX_DASHBOARD_STRESS_TESTING || undefined,
    tags: ["Genie", "Bank financials", "DFAST"],
  },
  {
    id: "research",
    title: "Research & Insights",
    category: "Research",
    blurb:
      "50 publisher-curated analyst notes joined to the S&P 500 universe and daily prices — combines unstructured research text with structured market data so Genie can answer cross-domain questions in one prompt.",
    genieSpaceId: process.env.NEXT_PUBLIC_HELIX_GENIE_RESEARCH ?? "",
    dashboardId: process.env.NEXT_PUBLIC_HELIX_DASHBOARD_RESEARCH || undefined,
    tags: ["Genie", "Analyst notes", "Cross-table"],
  },
];

export function getUseCase(id: string): UseCase | undefined {
  return USE_CASES.find((u) => u.id === id);
}
