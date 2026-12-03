import { describe, it, expect } from 'vitest';
import { filterNav, matchEntities, NAV_ITEMS } from './nav';
import { navForRole, isPathAllowed } from './roles';

describe('filterNav', () => {
  it('returns all items for an empty or whitespace query', () => {
    expect(filterNav('')).toHaveLength(NAV_ITEMS.length);
    expect(filterNav('   ')).toHaveLength(NAV_ITEMS.length);
  });

  it('matches on label, case-insensitively', () => {
    const hits = filterNav('LEADER');
    expect(hits.map((i) => i.label)).toContain('Leadership Dashboard');
  });

  it('matches on keywords, not just the label', () => {
    // "morning brief" is a keyword of Home, whose label is "Home".
    const hits = filterNav('morning');
    expect(hits.map((i) => i.label)).toContain('Home');
  });

  it('returns an empty array when nothing matches', () => {
    expect(filterNav('zzzznomatch')).toEqual([]);
  });
});

describe('matchEntities', () => {
  const households = [
    { householdId: 'HH001', name: 'Miller Family' },
    { householdId: 'HH002', name: 'Whitfield Family' },
  ];
  const trusts = [
    { trust_id: 'T1', trust_name: 'Miller Dynasty Trust', trust_type: 'Dynasty' },
    { trust_id: 'T2', trust_name: 'Whitfield Marital Trust', trust_type: 'QTIP' },
  ];
  const documents = [
    { document_id: 'D1', doc_name: 'MILLER_Will.pdf', doc_type: 'Will' },
    { document_id: 'D2', doc_name: 'WHITFIELD_Prenup.pdf', doc_type: 'Prenuptial Agreement' },
  ];

  it('returns no matches for an empty/whitespace query', () => {
    const r = matchEntities('   ', { households, trusts, documents });
    expect(r.households).toHaveLength(0);
    expect(r.trusts).toHaveLength(0);
    expect(r.documents).toHaveLength(0);
  });

  it('matches households by name, case-insensitively', () => {
    const r = matchEntities('miller', { households, trusts, documents });
    expect(r.households.map((h) => h.id)).toEqual(['HH001']);
    expect(r.households[0].caption).toBe('Household');
  });

  it('matches trusts by name or type', () => {
    expect(matchEntities('dynasty', { trusts }).trusts.map((t) => t.id)).toEqual(['T1']);
    expect(matchEntities('qtip', { trusts }).trusts.map((t) => t.id)).toEqual(['T2']);
  });

  it('matches documents by name or type and carries the type as caption', () => {
    const r = matchEntities('prenup', { documents });
    expect(r.documents.map((d) => d.id)).toEqual(['D2']);
    expect(matchEntities('will', { documents }).documents[0].caption).toBe('Will');
  });

  it('is resilient to missing sources', () => {
    const r = matchEntities('miller', {});
    expect(r).toEqual({ households: [], trusts: [], documents: [] });
  });
});

describe('navForRole', () => {
  it('Settings is not in the main nav for any role (it lives in the footer)', () => {
    for (const role of ['advisor', 'trust_officer', 'leader'] as const) {
      expect(navForRole(role).map((i) => i.to)).not.toContain('/settings');
    }
  });

  it('Tech Stack is footer chrome: reachable by every role but not in the main nav', () => {
    for (const role of ['advisor', 'trust_officer', 'leader'] as const) {
      expect(navForRole(role).map((i) => i.to)).not.toContain('/tech-stack');
      expect(isPathAllowed(role, '/tech-stack')).toBe(true);
    }
  });

  it('leader nav is ordered: dashboard, 6 report tabs, Family Accounts, Insights, Activities', () => {
    const leader = navForRole('leader');
    expect(leader.map((i) => i.to)).toEqual([
      '/leadership',
      '/leadership/advisor-productivity',
      '/leadership/opportunities-created',
      '/leadership/wallet-share-growth',
      '/leadership/attrition-coverage',
      '/leadership/trust-opp-conversion',
      '/leadership/pipeline-forecast',
      '/',
      '/insights',
      '/activities',
    ]);
    // Home relabelled for the leader persona.
    expect(leader.find((i) => i.to === '/')?.label).toBe('Family Accounts');
  });

  it('leader nav excludes operational advisor screens', () => {
    const tos = navForRole('leader').map((i) => i.to);
    for (const p of ['/opportunities', '/trust-estate', '/documents', '/agents', '/reports']) {
      expect(tos).not.toContain(p);
    }
  });

  it('advisor nav still includes Opportunities/Trust & Estate/Clause Intelligence/Agents', () => {
    const tos = navForRole('advisor').map((i) => i.to);
    expect(tos).toContain('/opportunities');
    expect(tos).toContain('/trust-estate');
    expect(tos).toContain('/documents');
    expect(tos).toContain('/agents');
  });

  it('leadership report routes are leader-only', () => {
    expect(isPathAllowed('leader', '/leadership/pipeline-forecast')).toBe(true);
    expect(isPathAllowed('advisor', '/leadership/pipeline-forecast')).toBe(false);
    expect(isPathAllowed('trust_officer', '/leadership/trust-opp-conversion')).toBe(false);
  });
});
