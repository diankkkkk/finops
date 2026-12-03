import { describe, it, expect } from 'vitest';
import { attritionConfidence, opportunityConfidence } from './HomePage';

describe('attritionConfidence', () => {
  it('reads a clear high/elevated/low risk signal as High confidence', () => {
    expect(attritionConfidence('High')).toBe('High');
    expect(attritionConfidence('elevated')).toBe('High');
    expect(attritionConfidence('Low')).toBe('High');
  });
  it('reads an ambiguous moderate signal as Medium confidence', () => {
    expect(attritionConfidence('Moderate')).toBe('Medium');
  });
  it('falls back to Medium for unknown/empty input', () => {
    expect(attritionConfidence('')).toBe('Medium');
    expect(attritionConfidence('whatever')).toBe('Medium');
  });
});

describe('opportunityConfidence', () => {
  it('scales confidence with opportunity magnitude', () => {
    expect(opportunityConfidence(30_000_000)).toBe('High');
    expect(opportunityConfidence(25_000_000)).toBe('High');
    expect(opportunityConfidence(10_000_000)).toBe('Medium');
    expect(opportunityConfidence(5_000_000)).toBe('Medium');
    expect(opportunityConfidence(1_000_000)).toBe('Low');
  });
  it('is Low for zero, negative, or non-finite values', () => {
    expect(opportunityConfidence(0)).toBe('Low');
    expect(opportunityConfidence(-5_000_000)).toBe('Low');
    expect(opportunityConfidence(NaN)).toBe('Low');
  });
});
