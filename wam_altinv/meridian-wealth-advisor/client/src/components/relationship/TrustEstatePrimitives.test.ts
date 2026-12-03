import { describe, it, expect } from 'vitest';
import { scoreTone, buildBeneficiaryTree } from './TrustEstatePrimitives';

describe('scoreTone', () => {
  it('maps score bands to tones', () => {
    expect(scoreTone(87)).toBe('positive');
    expect(scoreTone(80)).toBe('positive');
    expect(scoreTone(74)).toBe('warning');
    expect(scoreTone(60)).toBe('warning');
    expect(scoreTone(48)).toBe('critical');
    expect(scoreTone(1)).toBe('critical');
    expect(scoreTone(0)).toBe('neutral');
  });
});

describe('buildBeneficiaryTree', () => {
  it('nests children under their parent and keeps roots in order', () => {
    const rows = [
      { person: 'John Miller', role: 'Grantor', parent_id: null, relationship_type: 'grantor' },
      { person: 'Susan Miller', role: 'Grantor', parent_id: null, relationship_type: 'grantor' },
      { person: 'Robert Miller', role: 'Trustee', parent_id: 'John Miller', relationship_type: 'trustee' },
      { person: 'Emily Carter', role: 'Beneficiary', parent_id: 'John Miller', relationship_type: 'beneficiary' },
      { person: 'Olivia Carter', role: 'Beneficiary', parent_id: 'Emily Carter', relationship_type: 'beneficiary' },
    ];
    const tree = buildBeneficiaryTree(rows);
    expect(tree.map((n) => n.person)).toEqual(['John Miller', 'Susan Miller']);
    expect(tree[0].children.map((n) => n.person)).toEqual(['Robert Miller', 'Emily Carter']);
    const emily = tree[0].children.find((n) => n.person === 'Emily Carter');
    expect(emily?.children.map((n) => n.person)).toEqual(['Olivia Carter']);
  });

  it('treats an unknown parent_id as a root (defensive)', () => {
    const rows = [{ person: 'Orphan', role: 'Beneficiary', parent_id: 'Ghost', relationship_type: 'beneficiary' }];
    const tree = buildBeneficiaryTree(rows);
    expect(tree.map((n) => n.person)).toEqual(['Orphan']);
  });

  it('returns an empty forest for no rows', () => {
    expect(buildBeneficiaryTree([])).toEqual([]);
  });
});
