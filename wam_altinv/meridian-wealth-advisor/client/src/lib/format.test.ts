import { describe, it, expect } from 'vitest';
import { fmtMoney, fmtMoneyExact, fmtPct, fmtSignedPct, riskTone, priorityTone, fmtDate } from './format';

describe('fmtMoney', () => {
  it('abbreviates billions / millions / thousands', () => {
    expect(fmtMoney(240_000_000_000)).toBe('$240.0B');
    expect(fmtMoney(312_400_000)).toBe('$312M');
    expect(fmtMoney(48_700_000, { decimals: 1 })).toBe('$48.7M');
    expect(fmtMoney(18_900_000)).toBe('$19M');
    expect(fmtMoney(6_000)).toBe('$6K');
  });

  it('renders zero and sub-thousand without abbreviating', () => {
    expect(fmtMoney(0)).toBe('$0');
    expect(fmtMoney(750)).toBe('$750');
  });
});

describe('fmtMoneyExact', () => {
  it('formats with grouping and no abbreviation', () => {
    expect(fmtMoneyExact(312_400_000)).toBe('$312,400,000');
  });
});

describe('fmtPct / fmtSignedPct', () => {
  it('formats percentages', () => {
    expect(fmtPct(62)).toBe('62%');
    expect(fmtPct(1.3, 1)).toBe('1.3%');
    expect(fmtSignedPct(1.4, 1)).toBe('+1.4%');
    expect(fmtSignedPct(-0.6, 1)).toBe('-0.6%');
  });
});

describe('fmtDate', () => {
  it('returns the yyyy-mm-dd date portion of a timestamp', () => {
    expect(fmtDate('2026-07-20T14:03:00Z')).toBe('2026-07-20');
  });
  it('handles a bare date', () => {
    expect(fmtDate('2026-07-20')).toBe('2026-07-20');
  });
  it('returns empty string for null/empty input', () => {
    expect(fmtDate('')).toBe('');
    // @ts-expect-error null tolerated at runtime like the original fmtWhen
    expect(fmtDate(null)).toBe('');
  });
});

describe('riskTone / priorityTone', () => {
  it('maps risk levels case-insensitively', () => {
    expect(riskTone('High')).toBe('critical');
    expect(riskTone('elevated')).toBe('critical');
    expect(riskTone('Moderate')).toBe('warning');
    expect(riskTone('Low')).toBe('positive');
    expect(riskTone('unknown')).toBe('neutral');
  });

  it('maps priorities case-insensitively', () => {
    expect(priorityTone('High')).toBe('critical');
    expect(priorityTone('Medium')).toBe('warning');
    expect(priorityTone('low')).toBe('positive');
  });
});
