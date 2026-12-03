import { describe, it, expect } from 'vitest';
import {
  navForRole,
  isPathAllowed,
  toRole,
  effectiveAdvisorId,
  resolveNavTarget,
  ROLE_ALLOWED_PATHS,
  type Role,
} from './roles';

describe('toRole', () => {
  it('passes through the three known roles', () => {
    expect(toRole('advisor')).toBe('advisor');
    expect(toRole('trust_officer')).toBe('trust_officer');
    expect(toRole('leader')).toBe('leader');
  });

  it('defaults unknown / missing values to advisor (safe superset, never leader)', () => {
    expect(toRole(undefined)).toBe('advisor');
    expect(toRole(null)).toBe('advisor');
    expect(toRole('')).toBe('advisor');
    expect(toRole('admin')).toBe('advisor');
  });
});

describe('navForRole', () => {
  // The confirmed mapping (labels the left nav should show per role).
  const EXPECTED: Record<Role, string[]> = {
    // Settings moved to the sidebar footer (2026-07-23 r5) — no longer in the
    // main nav list for any role.
    advisor: [
      'Home',
      'Insights',
      'Opportunities',
      'Trust & Estate',
      'Clause Intelligence',
      'Activities',
      'Agent Orchestration',
      'Reports',
    ],
    trust_officer: ['Home', 'Trust & Estate', 'Clause Intelligence', 'Activities', 'Agent Orchestration', 'Reports'],
    // Leader nav trimmed (2026-07-23 r5): dashboard + six report tabs + Family
    // Accounts, Insights, Activities. Operational advisor screens removed; Settings
    // moved to the sidebar footer.
    leader: [
      'Leadership Dashboard',
      'Advisor Productivity',
      'Created Opportunities',
      'Wallet Share Growth',
      'Attrition Coverage',
      'Trust Opp. Conversion',
      'Pipeline Forecast',
      'Family Accounts',
      'Insights',
      'Activities',
    ],
  };

  (['advisor', 'trust_officer', 'leader'] as Role[]).forEach((role) => {
    it(`${role} sees exactly its mapped nav items`, () => {
      const labels = navForRole(role).map((n) => n.label);
      expect(new Set(labels)).toEqual(new Set(EXPECTED[role]));
    });
  });

  it('advisor and trust officer share the Agent Orchestration + Reports chrome (Home for both)', () => {
    for (const role of ['advisor', 'trust_officer'] as Role[]) {
      const labels = navForRole(role).map((n) => n.label);
      expect(labels).toEqual(expect.arrayContaining(['Agent Orchestration', 'Reports', 'Home']));
    }
  });

  it('only the leader sees Leadership Dashboard; the trust officer sees neither Opportunities nor Insights; the leader nav is trimmed to reports + Family Accounts/Insights/Activities', () => {
    expect(navForRole('advisor').map((n) => n.label)).not.toContain('Leadership Dashboard');
    expect(navForRole('trust_officer').map((n) => n.label)).not.toContain('Opportunities');
    expect(navForRole('trust_officer').map((n) => n.label)).not.toContain('Insights');
    // The leader nav no longer includes operational advisor screens.
    const leaderLabels = navForRole('leader').map((n) => n.label);
    expect(leaderLabels).toEqual(
      expect.arrayContaining(['Leadership Dashboard', 'Family Accounts', 'Insights', 'Activities'])
    );
    for (const gone of ['Opportunities', 'Trust & Estate', 'Clause Intelligence', 'Agent Orchestration', 'Reports']) {
      expect(leaderLabels).not.toContain(gone);
    }
  });

  it('the advisor (relationship quarterback) sees Trust & Estate + Clause Intelligence for the hero flow', () => {
    const labels = navForRole('advisor').map((n) => n.label);
    expect(labels).toEqual(expect.arrayContaining(['Trust & Estate', 'Clause Intelligence']));
  });

  it('preserves the canonical nav order', () => {
    const labels = navForRole('advisor').map((n) => n.label);
    expect(labels.indexOf('Home')).toBeLessThan(labels.indexOf('Insights'));
    expect(labels.indexOf('Insights')).toBeLessThan(labels.indexOf('Opportunities'));
  });

  it('labels Home as Family Accounts for the leader only', () => {
    expect(navForRole('leader').find((i) => i.to === '/')?.label).toBe('Family Accounts');
    expect(navForRole('advisor').find((i) => i.to === '/')?.label).toBe('Home');
  });

  it('puts Leadership Dashboard first for the leader', () => {
    expect(navForRole('leader')[0].to).toBe('/leadership');
  });
});

describe('isPathAllowed', () => {
  it('allows a role its own base paths', () => {
    expect(isPathAllowed('leader', '/leadership')).toBe(true);
    expect(isPathAllowed('trust_officer', '/trust-estate')).toBe(true);
    expect(isPathAllowed('advisor', '/')).toBe(true);
  });

  it('every role can reach the drill-in-only /managed-assets detail', () => {
    expect(isPathAllowed('advisor', '/managed-assets')).toBe(true);
    expect(isPathAllowed('trust_officer', '/managed-assets')).toBe(true);
    expect(isPathAllowed('leader', '/managed-assets')).toBe(true);
  });

  it('the trimmed leader nav no longer reaches operational advisor screens', () => {
    expect(isPathAllowed('leader', '/opportunities')).toBe(false);
    expect(isPathAllowed('leader', '/trust-estate')).toBe(false);
    expect(isPathAllowed('leader', '/documents')).toBe(false);
    expect(isPathAllowed('leader', '/agents')).toBe(false);
    // but reaches its dashboard + report tabs
    expect(isPathAllowed('leader', '/leadership')).toBe(true);
    expect(isPathAllowed('leader', '/leadership/pipeline-forecast')).toBe(true);
  });

  it('blocks a role from another role-exclusive path', () => {
    expect(isPathAllowed('advisor', '/leadership')).toBe(false);
    expect(isPathAllowed('trust_officer', '/opportunities')).toBe(false);
    expect(isPathAllowed('trust_officer', '/relationships')).toBe(false);
  });

  it('prefix-matches nested routes under an allowed base', () => {
    expect(isPathAllowed('advisor', '/reports/r1')).toBe(true);
    // leader: /leadership/:metric report tabs resolve under the /leadership base
    expect(isPathAllowed('leader', '/leadership/wallet-share-growth')).toBe(true);
  });

  it('treats / as an exact match, not a prefix for everything', () => {
    expect(isPathAllowed('leader', '/')).toBe(true);
    // /leadership must NOT be allowed for advisor just because it starts with '/'
    expect(isPathAllowed('advisor', '/leadership')).toBe(false);
  });

  it('allows /genie for every role (floating assistant target)', () => {
    for (const role of ['advisor', 'trust_officer', 'leader'] as Role[]) {
      expect(isPathAllowed(role, '/genie')).toBe(true);
    }
  });

  it('advisor and trust officer share the full chrome path set', () => {
    for (const role of ['advisor', 'trust_officer'] as Role[]) {
      expect(ROLE_ALLOWED_PATHS[role]).toEqual(expect.arrayContaining(['/', '/agents', '/reports', '/settings']));
    }
  });

  it('leader keeps Home + Settings reachable (settings lives in the footer)', () => {
    expect(ROLE_ALLOWED_PATHS.leader).toEqual(expect.arrayContaining(['/', '/settings', '/leadership']));
  });
});

describe('effectiveAdvisorId', () => {
  it("uses the persona's own id for advisors", () => {
    expect(effectiveAdvisorId('advisor', 'ADV001')).toBe('ADV001');
    expect(effectiveAdvisorId('advisor', 'ADV002')).toBe('ADV002');
  });

  it('uses the firm-wide ALL scope for supervisory / fiduciary personas', () => {
    expect(effectiveAdvisorId('trust_officer', 'ADV003')).toBe('ALL');
    expect(effectiveAdvisorId('leader', 'ADV004')).toBe('ALL');
  });
});

describe('resolveNavTarget', () => {
  it('passes an allowed target through unchanged', () => {
    expect(resolveNavTarget('advisor', '/trust-estate')).toBe('/trust-estate');
    expect(resolveNavTarget('trust_officer', '/documents')).toBe('/documents');
    expect(resolveNavTarget('leader', '/insights')).toBe('/insights');
  });

  it('redirects a disallowed target to the role fallback (never bounces to Home)', () => {
    // trust_officer has no /relationships → routed to their Trust & Estate detail
    expect(resolveNavTarget('trust_officer', '/relationships')).toBe('/trust-estate');
    // trust_officer has no /opportunities → routed to their Trust & Estate detail
    expect(resolveNavTarget('trust_officer', '/opportunities')).toBe('/trust-estate');
    // advisor has no /leadership → routed to their (merged) Home
    expect(resolveNavTarget('advisor', '/leadership')).toBe('/');
  });

  it('preserves a query string on an allowed target and strips it before the allow-check', () => {
    expect(resolveNavTarget('advisor', '/trust-estate?focus=beneficiary')).toBe('/trust-estate?focus=beneficiary');
    // trust_officer disallowed base even with a query → fallback (no query carried over)
    expect(resolveNavTarget('trust_officer', '/opportunities?foo=bar')).toBe('/trust-estate');
  });
});
