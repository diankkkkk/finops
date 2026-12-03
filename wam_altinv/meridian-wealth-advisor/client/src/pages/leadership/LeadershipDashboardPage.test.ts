import { describe, it, expect } from 'vitest';
import { toCsv } from './LeadershipDashboardPage';

describe('toCsv', () => {
  it('returns empty string for no rows', () => {
    expect(toCsv([])).toBe('');
  });

  it('emits a header row from the first row keys plus one line per row', () => {
    const csv = toCsv([
      { metric: 'Advisor Productivity', value: '92' },
      { metric: 'Opportunities Created', value: '48' },
    ]);
    expect(csv).toBe('metric,value\nAdvisor Productivity,92\nOpportunities Created,48');
  });

  it('quotes values containing commas, quotes, or newlines (RFC-4180)', () => {
    const csv = toCsv([{ a: 'x,y', b: 'she said "hi"', c: 'line1\nline2' }]);
    expect(csv).toBe('a,b,c\n"x,y","she said ""hi""","line1\nline2"');
  });

  it('renders null/undefined as empty fields', () => {
    const csv = toCsv([{ a: null as unknown as string, b: undefined as unknown as string, c: 0 }]);
    expect(csv).toBe('a,b,c\n,,0');
  });
});
