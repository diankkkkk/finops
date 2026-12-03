import { describe, it, expect } from 'vitest';
import { layoutFamily } from './familyMapLayout';
import type { Beneficiary } from './beneficiaryResolve';

const mk = (person_key: string, parent_key: string | null): Beneficiary => ({
  household_id: 'HH', person_key, person: person_key, role: 'r', parent_key,
  relationship_type: 'beneficiary', relationship: 'x', date_of_birth: '2000-01-01',
  age: 25, status: 'Confirmed', entitlement: '', entitlement_pct: null,
  linked_trust_id: null, source_document_id: null, source_article: null, notes: '',
});

describe('layoutFamily', () => {
  it('positions every real node and drops the virtual root', () => {
    const people = [mk('a', null), mk('b', 'a'), mk('c', 'a'), mk('d', 'b')];
    const { nodes, edges } = layoutFamily(people);
    expect(nodes.map((n) => n.person_key).sort()).toEqual(['a', 'b', 'c', 'd']);
    // parent is above its children
    const a = nodes.find((n) => n.person_key === 'a')!;
    const b = nodes.find((n) => n.person_key === 'b')!;
    expect(a.y).toBeLessThan(b.y);
    // one edge per non-root node
    expect(edges.length).toBe(3);
    expect(edges.every((e) => e.source && e.target)).toBe(true);
  });

  it('handles multiple roots without overlap in x', () => {
    const people = [mk('r1', null), mk('r2', null), mk('c1', 'r1'), mk('c2', 'r2')];
    const { nodes } = layoutFamily(people);
    const xs = nodes.map((n) => n.x);
    expect(new Set(xs).size).toBeGreaterThan(1);
  });

  it('returns an empty layout for no people', () => {
    expect(layoutFamily([])).toEqual({ nodes: [], edges: [], width: 0, height: 0 });
  });
});
