import type { Tone } from '../../lib/format';

/** Minimal shape needed to reason about guardianship — a subset of Beneficiary. */
export interface MinorCandidate {
  age?: number | null;
  date_of_birth?: string | null;
  status?: string;
}

/** A person counts as a minor when we can positively establish age < 18.
 *  Prefer the explicit `age` field; fall back to deriving from date_of_birth.
 *  An unknown/zero age is NOT treated as a minor (avoids false positives). */
export function isMinorBeneficiary(b: MinorCandidate, today: Date = new Date()): boolean {
  if ((b.status ?? '').toLowerCase() === 'removed') return false;
  const age = Number(b.age);
  if (Number.isFinite(age) && age > 0) return age < 18;
  // fall back to date_of_birth when age is missing/zero
  const dob = b.date_of_birth ? new Date(b.date_of_birth) : null;
  if (dob && !Number.isNaN(dob.getTime())) {
    let derived = today.getFullYear() - dob.getFullYear();
    const m = today.getMonth() - dob.getMonth();
    if (m < 0 || (m === 0 && today.getDate() < dob.getDate())) derived--;
    if (derived >= 0) return derived < 18;
  }
  return false;
}

export interface GuardianshipStatus {
  minorCount: number;
  hasMinors: boolean;
  /** short status label for the chip, e.g. "Active" | "Standby". */
  label: string;
  /** one-line descriptor for the card/chip. */
  headline: string;
  tone: Tone;
}

/** Derive the household's guardianship posture from its beneficiaries.
 *  Pure + node-testable — no React, no DOM. */
export function guardianshipStatus(beneficiaries: MinorCandidate[], today: Date = new Date()): GuardianshipStatus {
  const minorCount = beneficiaries.filter((b) => isMinorBeneficiary(b, today)).length;
  if (minorCount > 0) {
    return {
      minorCount,
      hasMinors: true,
      label: 'Active',
      headline: `Active guardianship considerations — ${minorCount} minor ${
        minorCount === 1 ? 'beneficiary' : 'beneficiaries'
      } on file.`,
      tone: 'warning',
    };
  }
  return {
    minorCount: 0,
    hasMinors: false,
    label: 'Standby',
    headline: 'No active guardianship — no minor beneficiaries on file.',
    tone: 'neutral',
  };
}
