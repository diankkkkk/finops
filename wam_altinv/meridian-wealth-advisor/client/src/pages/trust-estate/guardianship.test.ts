import { describe, it, expect } from 'vitest';
import { isMinorBeneficiary, guardianshipStatus, type MinorCandidate } from './guardianship';

const TODAY = new Date('2025-05-14T00:00:00Z');

describe('isMinorBeneficiary', () => {
  it('treats an explicit age < 18 as a minor', () => {
    expect(isMinorBeneficiary({ age: 12 }, TODAY)).toBe(true);
    expect(isMinorBeneficiary({ age: 17 }, TODAY)).toBe(true);
  });

  it('treats an explicit age >= 18 as an adult', () => {
    expect(isMinorBeneficiary({ age: 18 }, TODAY)).toBe(false);
    expect(isMinorBeneficiary({ age: 45 }, TODAY)).toBe(false);
  });

  it('derives age from date_of_birth when age is missing or zero', () => {
    expect(isMinorBeneficiary({ age: 0, date_of_birth: '2015-01-01' }, TODAY)).toBe(true);
    expect(isMinorBeneficiary({ date_of_birth: '1980-01-01' }, TODAY)).toBe(false);
  });

  it('does not treat unknown age/dob as a minor (no false positive)', () => {
    expect(isMinorBeneficiary({}, TODAY)).toBe(false);
    expect(isMinorBeneficiary({ age: null, date_of_birth: null }, TODAY)).toBe(false);
  });

  it('ignores removed people', () => {
    expect(isMinorBeneficiary({ age: 10, status: 'Removed' }, TODAY)).toBe(false);
  });
});

describe('guardianshipStatus', () => {
  it('reports active considerations with a minor count', () => {
    const rows: MinorCandidate[] = [{ age: 45 }, { age: 12 }, { age: 8 }];
    const s = guardianshipStatus(rows, TODAY);
    expect(s.hasMinors).toBe(true);
    expect(s.minorCount).toBe(2);
    expect(s.label).toBe('Active');
    expect(s.tone).toBe('warning');
    expect(s.headline).toContain('2 minor beneficiaries');
  });

  it('uses singular copy for exactly one minor', () => {
    const s = guardianshipStatus([{ age: 6 }], TODAY);
    expect(s.headline).toContain('1 minor beneficiary');
    expect(s.headline).not.toContain('beneficiaries');
  });

  it('reports standby when no minors are on file', () => {
    const s = guardianshipStatus([{ age: 45 }, { age: 30 }], TODAY);
    expect(s.hasMinors).toBe(false);
    expect(s.minorCount).toBe(0);
    expect(s.label).toBe('Standby');
    expect(s.tone).toBe('neutral');
    expect(s.headline).toContain('No active guardianship');
  });

  it('handles an empty beneficiary list', () => {
    const s = guardianshipStatus([], TODAY);
    expect(s.hasMinors).toBe(false);
    expect(s.minorCount).toBe(0);
  });
});
