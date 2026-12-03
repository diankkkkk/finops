import {
  Home,
  Lightbulb,
  Target,
  Landmark,
  FileText,
  Activity,
  Bot,
  BarChart3,
  Trophy,
  Settings,
  Users,
  Compass,
  TrendingUp,
  ShieldAlert,
  Layers,
  type LucideIcon,
} from 'lucide-react';

export interface NavItem {
  to: string;
  end: boolean;
  icon: LucideIcon;
  label: string;
  /** Extra terms the ⌘K search should match beyond the label. */
  keywords: string[];
}

// Left-rail order is fixed by the design spec §3 (Relationships merged into Home).
// Leadership Dashboard is pinned first so the leader persona lands on it immediately.
export const NAV_ITEMS: NavItem[] = [
  {
    to: '/leadership',
    end: false,
    icon: Trophy,
    label: 'Leadership Dashboard',
    keywords: ['private bank', 'leaderboard', 'kpi', 'forecast'],
  },
  { to: '/', end: true, icon: Home, label: 'Home', keywords: ['morning brief', 'dashboard', 'greeting'] },
  { to: '/insights', end: false, icon: Lightbulb, label: 'Insights', keywords: ['agent', 'feed', 'signals'] },
  {
    to: '/opportunities',
    end: false,
    icon: Target,
    label: 'Opportunities',
    keywords: ['pipeline', 'wallet share', 'conversion'],
  },
  {
    to: '/trust-estate',
    end: false,
    icon: Landmark,
    label: 'Trust & Estate',
    keywords: ['trusts', 'estate', 'beneficiaries', 'complex assets'],
  },
  {
    to: '/documents',
    end: false,
    icon: FileText,
    label: 'Clause Intelligence',
    keywords: ['clause intelligence', 'documents', 'queue', 'extraction'],
  },
  { to: '/activities', end: false, icon: Activity, label: 'Activities', keywords: ['action log', 'timeline'] },
  {
    to: '/agents',
    end: false,
    icon: Bot,
    label: 'Agent Orchestration',
    keywords: ['cascade', 'proactive agents', 'human in the loop'],
  },
  { to: '/reports', end: false, icon: BarChart3, label: 'Reports', keywords: ['saved', 'gallery'] },
];

// Settings lives in the sidebar footer (see App.tsx), not the main nav list, but
// stays searchable from ⌘K so the route remains discoverable.
export const SETTINGS_NAV_ITEM: NavItem = {
  to: '/settings',
  end: false,
  icon: Settings,
  label: 'Settings',
  keywords: ['theme', 'advisor picker', 'governance', 'responsible ai', 'dark mode', 'light mode'],
};

// Tech Stack ("Behind the demo") also lives in the sidebar footer, not the main
// nav list. It surfaces click-through deep-links into the underlying Databricks
// assets (Genie space, jobs, Agent Bricks, MLflow traces, Unity Catalog lineage)
// so a viewer can inspect what powers the demo. Searchable from ⌘K.
export const TECH_STACK_NAV_ITEM: NavItem = {
  to: '/tech-stack',
  end: false,
  icon: Layers,
  label: 'Tech Stack',
  keywords: ['databricks', 'genie', 'unity catalog', 'lineage', 'mlflow', 'agent bricks', 'jobs', 'behind the demo'],
};

// Leader-only report tabs, shown directly under Leadership Dashboard in the order
// the six top-row dashboard KPI cards appear. Each routes to /leadership/<metric>.
export const LEADER_REPORT_ITEMS: NavItem[] = [
  {
    to: '/leadership/advisor-productivity',
    end: false,
    icon: Users,
    label: 'Advisor Productivity',
    keywords: ['productivity', 'leaderboard'],
  },
  {
    to: '/leadership/opportunities-created',
    end: false,
    icon: Compass,
    label: 'Created Opportunities',
    keywords: ['opportunities', 'pipeline'],
  },
  {
    to: '/leadership/wallet-share-growth',
    end: false,
    icon: TrendingUp,
    label: 'Wallet Share Growth',
    keywords: ['wallet share', 'growth'],
  },
  {
    to: '/leadership/attrition-coverage',
    end: false,
    icon: ShieldAlert,
    label: 'Attrition Coverage',
    keywords: ['attrition', 'risk', 'retention'],
  },
  {
    to: '/leadership/trust-opp-conversion',
    end: false,
    icon: Landmark,
    label: 'Trust Opp. Conversion',
    keywords: ['trust', 'conversion'],
  },
  {
    to: '/leadership/pipeline-forecast',
    end: false,
    icon: BarChart3,
    label: 'Pipeline Forecast',
    keywords: ['pipeline', 'forecast', '90 days'],
  },
];

/** Light client-side filter over the nav model for the ⌘K palette.
 *  Empty/whitespace query returns every item; otherwise matches label or keywords
 *  as a case-insensitive substring. Not a backend search service (YAGNI). */
export function filterNav(query: string, items: NavItem[] = NAV_ITEMS): NavItem[] {
  const q = query.trim().toLowerCase();
  if (!q) return items;
  return items.filter(
    (item) => item.label.toLowerCase().includes(q) || item.keywords.some((kw) => kw.toLowerCase().includes(q))
  );
}

// ── ⌘K entity search (households / trusts / documents) ──────────────────────

/** A single entity result rendered in the palette. `id` is the entity key,
 *  `label` the primary line, `caption` the small type/context line. */
export interface EntityMatch {
  id: string;
  label: string;
  caption: string;
}

export interface EntityMatches {
  households: EntityMatch[];
  trusts: EntityMatch[];
  documents: EntityMatch[];
}

/** Minimal shapes matchEntities reads — deliberately structural so callers can
 *  pass raw query rows or context objects without adapters. */
export interface HouseholdLike {
  householdId: string;
  name: string;
}
export interface TrustLike {
  trust_id: string;
  trust_name: string;
  trust_type: string;
}
export interface DocumentLike {
  document_id: string;
  doc_name: string;
  doc_type: string;
}

/** Case-insensitive substring match of a ⌘K query across households, trusts and
 *  documents. An empty/whitespace query returns no entity matches (the palette
 *  shows the full nav list until the user starts typing). Pure + node-testable. */
export function matchEntities(
  query: string,
  sources: {
    households?: HouseholdLike[];
    trusts?: TrustLike[];
    documents?: DocumentLike[];
  }
): EntityMatches {
  const q = query.trim().toLowerCase();
  if (!q) return { households: [], trusts: [], documents: [] };
  const hit = (s: string | undefined | null) => (s ?? '').toLowerCase().includes(q);
  return {
    households: (sources.households ?? [])
      .filter((h) => hit(h.name))
      .map((h) => ({ id: h.householdId, label: h.name, caption: 'Household' })),
    trusts: (sources.trusts ?? [])
      .filter((t) => hit(t.trust_name) || hit(t.trust_type))
      .map((t) => ({ id: t.trust_id, label: t.trust_name, caption: t.trust_type })),
    documents: (sources.documents ?? [])
      .filter((d) => hit(d.doc_name) || hit(d.doc_type))
      .map((d) => ({ id: d.document_id, label: d.doc_name, caption: d.doc_type })),
  };
}
