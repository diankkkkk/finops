/**
 * Helix navigation — icon rail modules and their per-module drawer contents.
 *
 * Five-module IA. AI deliberately ISN'T a top-level module: customers don't
 * visit "AI" as a destination, they use it ambiently — the right-side dock
 * is on every page, agent tiles are inline on Work surfaces, and Home
 * carries an "AI-curated" tag on its recommendation rail. The /agents
 * inventory page exists for buyers + admins, and lives as a sub-item under
 * Governance (admin lens) and Tools → Connect AI (developer lens).
 *
 *   1. Home       — personalized landing.
 *   2. Work       — daily-use app surfaces (Companies / Markets / Assets /
 *                   Research / Dashboards).
 *   3. Store      — catalog + provisioning (Products / Models / Bundles /
 *                   Cross-cloud).
 *   4. Tools      — drill into raw data (Workbench / Data Explorer /
 *                   Connect AI / Developer).
 *   5. Governance — admin / accounting (Licenses / Audit / Ontology / AI
 *                   inventory).
 *
 * Each module has its own drawer of sub-items. Disabled items (no href)
 * render as muted placeholders.
 */
import type { LucideIcon } from "lucide-react";
import {
  Briefcase,
  Code2,
  Home,
  ShieldCheck,
  Store,
} from "lucide-react";

export type DrawerItem = {
  label: string;
  href?: string;
  indent?: boolean;
};

export type DrawerSection = {
  label: string;
  items: DrawerItem[];
};

export type Module = {
  id: string;
  label: string;
  icon: LucideIcon;
  href: string;
  drawer?: DrawerSection[];
};

export const MODULES: Module[] = [
  {
    id: "home",
    label: "Home",
    icon: Home,
    href: "/",
    drawer: [
      {
        label: "Quick Links",
        items: [
          { label: "Welcome", href: "/" },
          { label: "What's New" },
          { label: "Recent Activity" },
        ],
      },
      {
        label: "Saved Views",
        items: [
          { label: "Top-25 Banks Watchlist" },
          { label: "IG Spread Tracker" },
          { label: "S&P 500 Sector Heatmap" },
        ],
      },
    ],
  },

  {
    id: "work",
    label: "Work",
    icon: Briefcase,
    href: "/companies",
    drawer: [
      {
        label: "Companies",
        items: [
          { label: "All companies", href: "/companies" },
          { label: "Search by name / ticker" },
        ],
      },
      {
        label: "Markets",
        items: [
          { label: "Market snapshot", href: "/markets" },
          { label: "Fixed Income", href: "/markets/fixed-income" },
          { label: "Equity", href: "/markets/equity" },
          { label: "Banks", href: "/markets/banks" },
          { label: "Macro & Regime", href: "/markets/macro" },
        ],
      },
      {
        label: "Workbench",
        items: [
          { label: "Screener", href: "/assets" },
          { label: "Genie spaces", href: "/genie" },
          { label: "SQL workbench", href: "/workbench" },
          { label: "Data Explorer", href: "/data-explorer" },
        ],
      },
      {
        label: "Portfolios",
        items: [
          { label: "Portfolio overview", href: "/portfolios" },
          { label: "Risk decomposition" },
          { label: "ESG & climate" },
        ],
      },
      {
        label: "Research",
        items: [
          { label: "Inbox", href: "/research/inbox" },
          { label: "Library", href: "/research" },
        ],
      },
      {
        // Marketplace apps (purchasable add-ons). Greyed out by virtue of
        // having no `href` until the subscriber licenses them. Default apps
        // (Companies / Markets / Workbench / Assets / Research) ARE apps
        // too but ship with the base subscription; they live in the sections
        // above so their sub-views (Fixed Income, Inbox, etc.) stay
        // scannable. Licensed add-ons would get their own href + a real
        // route under /apps/<id> once subscribed.
        label: "More apps",
        items: [
          { label: "Climate VaR Studio" },
          { label: "Issuer ESG Browser" },
          { label: "Factor Lab" },
          { label: "Index Reviews Tracker" },
          { label: "Bond Risk Cockpit" },
          { label: "Research Co-Pilot" },
        ],
      },
    ],
  },

  {
    id: "store",
    label: "Store",
    icon: Store,
    href: "/products",
    drawer: [
      {
        label: "Catalog",
        items: [
          { label: "Datasets", href: "/products" },
          { label: "Models", href: "/models" },
          { label: "Indexes", href: "/indexes" },
          { label: "Apps", href: "/apps" },
        ],
      },
      {
        label: "Build",
        items: [
          { label: "Data Bundle Builder", href: "/bundle-builder" },
          { label: "Index Builder", href: "/index-builder" },
        ],
      },
      {
        label: "Distribute",
        items: [
          { label: "Cross-cloud sharing", href: "/cross-cloud" },
        ],
      },
    ],
  },

  {
    id: "tools",
    label: "Tools",
    icon: Code2,
    href: "/connect-ai",
    drawer: [
      {
        label: "Build with Helix",
        items: [
          { label: "Connect your AI", href: "/connect-ai" },
          { label: "Agents exposed via MCP", href: "/agents", indent: true },
          { label: "SDKs & APIs", href: "/developer" },
        ],
      },
    ],
  },

  {
    id: "governance",
    label: "Governance",
    icon: ShieldCheck,
    href: "/licenses",
    drawer: [
      {
        label: "Account",
        items: [
          { label: "My licenses", href: "/licenses" },
          { label: "Activity & audit", href: "/audit" },
        ],
      },
      {
        label: "AI inventory",
        items: [
          { label: "Agents roster", href: "/agents" },
          { label: "What's running for me", href: "/agents", indent: true },
        ],
      },
      {
        label: "Definitions",
        items: [
          { label: "Ontology", href: "/ontology" },
          { label: "Ontology schema", href: "/ontology/schema" },
        ],
      },
    ],
  },
];

/** Map a pathname to its owning module id (for icon-rail active state). */
export function activeModuleFor(pathname: string): string {
  if (pathname === "/") return "home";

  if (
    pathname.startsWith("/companies") ||
    pathname.startsWith("/markets") ||
    pathname.startsWith("/assets") ||
    pathname.startsWith("/portfolios") ||
    pathname.startsWith("/research") ||
    // /desks/* and /dashboards/* are legacy routes — keep matching for the
    // brief window before all redirects propagate, but they all resolve to
    // /markets/* or /research/inbox via next.config redirects now.
    pathname.startsWith("/desks") ||
    pathname.startsWith("/dashboards") ||
    // Workbench + Data Explorer moved into Work — they're daily-use surfaces
    // for analysts (Priya etc.), not just developer tooling.
    pathname.startsWith("/workbench") ||
    pathname.startsWith("/data-explorer") ||
    pathname.startsWith("/genie")
  ) {
    return "work";
  }

  if (
    pathname.startsWith("/products") ||
    pathname.startsWith("/models") ||
    pathname.startsWith("/indexes") ||
    pathname.startsWith("/bundle-builder") ||
    pathname.startsWith("/index-builder") ||
    pathname.startsWith("/cross-cloud") ||
    pathname.startsWith("/apps")
  ) {
    return "store";
  }

  if (
    pathname.startsWith("/connect-ai") ||
    pathname.startsWith("/developer")
  ) {
    return "tools";
  }

  // /agents lives under Governance (admin lens) — daily users don't visit
  // AI as a destination; it shows up ambiently via the dock + inline tiles.
  if (
    pathname.startsWith("/licenses") ||
    pathname.startsWith("/audit") ||
    pathname.startsWith("/ontology") ||
    pathname.startsWith("/agents")
  ) {
    return "governance";
  }

  return "home";
}

export function getModule(id: string): Module | undefined {
  return MODULES.find((m) => m.id === id);
}
