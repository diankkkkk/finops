import { NAV_ITEMS, LEADER_REPORT_ITEMS, type NavItem } from './nav';

/** The three PRD personas' roles. `advisor` = Financial Advisor,
 *  `trust_officer` = Trust Officer, `leader` = Head of Business / Regional Leader. */
export type Role = 'advisor' | 'trust_officer' | 'leader';

export const ROLES: Role[] = ['advisor', 'trust_officer', 'leader'];

/** Human-readable role label for Settings / menus. */
export const ROLE_LABEL: Record<Role, string> = {
  advisor: 'Financial Advisor',
  trust_officer: 'Trust Officer',
  leader: 'Head of Business / Regional Leader',
};

/** Coerce an arbitrary stored value into a known Role, defaulting to the safe
 *  `advisor` superset (never the leader-only dashboard) for unknown/missing. */
export function toRole(value: string | undefined | null): Role {
  return value === 'trust_officer' || value === 'leader' ? value : 'advisor';
}

/** Base nav paths every role can see (shared chrome). `/managed-assets` is a
 *  drill-in-only detail (no nav item) reachable from the Home "Total Managed
 *  Assets" KPI and the Trust & Estate "Complex Assets Overview" card. */
const SHARED_PATHS = ['/', '/agents', '/reports', '/settings', '/tech-stack', '/managed-assets'];

/** Settings and Tech Stack are always reachable (both live in the sidebar footer
 *  for every role). `/managed-assets` is drilled from the leader's
 *  "Family Accounts" (Home) view. */
const LEADER_BASE_PATHS = ['/', '/settings', '/tech-stack', '/managed-assets'];

/** Role → the set of base nav paths that role may see, per the confirmed mapping.
 *  These are the left-nav destinations; unlisted routes (e.g. `/genie`,
 *  `/reports/:id`) are handled by isPathAllowed's prefix logic below. */
export const ROLE_ALLOWED_PATHS: Record<Role, string[]> = {
  // The Financial Advisor is the relationship quarterback with the
  // widest operational view — every household-level screen, including Trust &
  // Estate + Documents (they coordinate the fiduciary picture even though the
  // trust officer owns administration). This keeps the flagship demo flow intact
  // (Home trust-review card → Trust & Estate → Beneficiary Family Map → Agent
  // cascade) and exposes the Beneficiary Family Map to the primary persona. Only
  // the executive Leadership Dashboard is withheld.
  advisor: [...SHARED_PATHS, '/opportunities', '/insights', '/trust-estate', '/documents', '/activities'],
  trust_officer: [...SHARED_PATHS, '/trust-estate', '/documents', '/activities'],
  // The Head of Business / Regional Leader gets a focused executive view: the
  // Leadership Dashboard + its six report tabs (all under the `/leadership`
  // prefix), plus Family Accounts (Home), Insights, and Activities. Operational
  // advisor screens (Opportunities, Trust & Estate, Clause Intelligence, Agent
  // Orchestration, Reports) are intentionally withheld from the leader nav.
  leader: [...LEADER_BASE_PATHS, '/insights', '/activities', '/leadership'],
};

/** Routes reachable by any role regardless of the nav mapping: the floating
 *  Portfolio Assistant target. (`/reports/:id` is covered by the `/reports`
 *  prefix check in isPathAllowed.) */
const ALWAYS_ALLOWED_PREFIXES = ['/genie'];

/** The left-nav items a given role should see, in the canonical nav order.
 *  The leader sees the Home item relabelled as "Family Accounts" to reflect
 *  the firm-wide family-browsing intent of that screen for their persona. */
export function navForRole(role: Role, items: NavItem[] = NAV_ITEMS): NavItem[] {
  // The leader nav is built explicitly to fix its order — Leadership Dashboard,
  // then the six report tabs, then Family Accounts, Insights, Activities — and to
  // exclude every operational advisor screen regardless of NAV_ITEMS ordering.
  if (role === 'leader') {
    const byPath = new Map(items.map((i) => [i.to, i]));
    const dashboard = byPath.get('/leadership');
    const home = byPath.get('/');
    const insights = byPath.get('/insights');
    const activities = byPath.get('/activities');
    const ordered: (NavItem | undefined)[] = [
      dashboard,
      ...LEADER_REPORT_ITEMS,
      home ? { ...home, label: 'Family Accounts' } : undefined,
      insights,
      activities,
    ];
    return ordered.filter((i): i is NavItem => Boolean(i));
  }

  const allowed = new Set(ROLE_ALLOWED_PATHS[role]);
  return items.filter((item) => allowed.has(item.to));
}

/** True if `pathname` is reachable by `role`. Prefix-aware so nested routes like
 *  `/reports/r1` resolve under their `/reports` base. `/` matches only exactly
 *  (every other path also starts with `/`). */
export function isPathAllowed(role: Role, pathname: string): boolean {
  if (ALWAYS_ALLOWED_PREFIXES.some((p) => pathname === p || pathname.startsWith(p + '/'))) {
    return true;
  }
  return ROLE_ALLOWED_PATHS[role].some((base) => {
    if (base === '/') return pathname === '/';
    return pathname === base || pathname.startsWith(base + '/');
  });
}

/** Data-scoping indirection: which advisor's book backs each role's screens.
 *  `null` = use the selected persona's own advisor_id. The two supervisory /
 *  fiduciary personas see the whole firm, so they use the firm-wide `'ALL'`
 *  sentinel — advisor-scoped queries return every family when `:advisor_id`
 *  is `'ALL'` (see the `('ALL' = :advisor_id OR …)` predicate in the SQL):
 *   - trust_officer → 'ALL' (firm-wide fiduciary oversight across all 6 families).
 *   - leader → 'ALL' (firm-wide leadership view across all 6 families).
 *  This keeps every existing advisor-scoped query populated without a migration;
 *  it is a demo affordance, not a security boundary. */
export const ROLE_EFFECTIVE_ADVISOR: Record<Role, string | null> = {
  advisor: null,
  trust_officer: 'ALL',
  leader: 'ALL',
};

/** Resolve the advisor_id that should back data queries for a persona. */
export function effectiveAdvisorId(role: Role, selectedId: string): string {
  return ROLE_EFFECTIVE_ADVISOR[role] ?? selectedId;
}

/** Each role's primary detail screen — where a cross-link to a screen the role
 *  cannot see is redirected instead of bouncing to a blank Home via RouteGuard.
 *  advisor → the merged Home (their relationship home); trust_officer →
 *  Trust & Estate (their household-detail screen); leader → the Leadership
 *  Dashboard (their landing screen). All three are in the role's own nav, so the
 *  redirect never re-bounces. */
export const ROLE_FALLBACK_PATH: Record<Role, string> = {
  advisor: '/',
  trust_officer: '/trust-estate',
  leader: '/leadership',
};

/** Resolve a navigation target for a role: pass it through when the role may see
 *  it, otherwise redirect to the role's primary detail screen. Preserves any
 *  query string on an allowed target and strips it before the allow-check so
 *  `/trust-estate?focus=beneficiary` resolves under its `/trust-estate` base.
 *  This is the demo-continuity backstop for shared/cross-role cross-links — the
 *  deliberate per-persona nav boundaries stay intact; only dead-ends are healed. */
export function resolveNavTarget(role: Role, target: string): string {
  const pathname = target.split('?')[0];
  return isPathAllowed(role, pathname) ? target : ROLE_FALLBACK_PATH[role];
}
