import { describe, it, expect } from 'vitest';
import { groupClausesByArticle, clauseTypeTabs, type ClauseItem } from './ClauseIntelligencePrimitives';

const c = (over: Partial<ClauseItem>): ClauseItem => ({
  clause_id: 'x', article: 'ARTICLE III', clause_type: 'Distribution',
  clause_text: 't', plain_english: 'p', page: 1, lines: 'Lines 1–2', risk_level: 'Low', ...over,
});

describe('groupClausesByArticle', () => {
  it('groups by article preserving first-seen order', () => {
    const rows = [
      c({ clause_id: '1', article: 'ARTICLE III', clause_type: 'Distribution' }),
      c({ clause_id: '2', article: 'ARTICLE III', clause_type: 'Spendthrift' }),
      c({ clause_id: '3', article: 'ARTICLE VI', clause_type: 'Trustee Powers' }),
    ];
    const groups = groupClausesByArticle(rows);
    expect(groups.map((g) => g.article)).toEqual(['ARTICLE III', 'ARTICLE VI']);
    expect(groups[0].clauses).toHaveLength(2);
    expect(groups[1].clauses).toHaveLength(1);
  });

  it('returns empty array for no clauses', () => {
    expect(groupClausesByArticle([])).toEqual([]);
  });
});

describe('clauseTypeTabs', () => {
  it('produces All-Clauses first then one tab per distinct type with counts', () => {
    const rows = [
      c({ clause_type: 'Distribution' }),
      c({ clause_type: 'Distribution' }),
      c({ clause_type: 'Spendthrift' }),
      c({ clause_type: 'Trustee Powers' }),
    ];
    expect(clauseTypeTabs(rows)).toEqual([
      { label: 'All Clauses', count: 4 },
      { label: 'Distribution', count: 2 },
      { label: 'Spendthrift', count: 1 },
      { label: 'Trustee Powers', count: 1 },
    ]);
  });

  it('All Clauses count is zero for empty input', () => {
    expect(clauseTypeTabs([])).toEqual([{ label: 'All Clauses', count: 0 }]);
  });
});
