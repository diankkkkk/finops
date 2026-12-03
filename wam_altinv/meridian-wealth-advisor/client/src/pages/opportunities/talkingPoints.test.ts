import { describe, it, expect } from 'vitest';
import { deriveTalkingPoints, type TalkingPointActivity, type TalkingPointOpp } from './talkingPoints';

const opp: TalkingPointOpp = {
  title: 'Trust & Estate Expansion',
  conversion_prob: 78,
  responsiveness: 'High',
  held_away_value: 18_700_000,
  managed_value: 42_000_000,
  total_potential: 60_700_000,
  engagement_score: 88,
};

describe('deriveTalkingPoints', () => {
  it('references recent activity rows and opportunity signals', () => {
    const activity: TalkingPointActivity[] = [
      {
        activity_date: '2025-05-14',
        event: 'Discussed dynasty trust funding',
        actor: 'A. Stone',
        icon_type: 'meeting',
      },
      {
        activity_date: '2025-05-01',
        event: 'Reviewed held-away 401k rollover',
        actor: 'M. Jones',
        icon_type: 'document',
      },
    ];
    const points = deriveTalkingPoints(activity, opp);

    expect(points.length).toBeGreaterThanOrEqual(3);
    expect(points.length).toBeLessThanOrEqual(5);
    // Cites an actual activity event + actor.
    expect(points.some((p) => p.includes('A. Stone') && p.includes('dynasty trust funding'))).toBe(true);
    // Cites the opportunity title.
    expect(points.some((p) => p.includes('Trust & Estate Expansion'))).toBe(true);
    // Cites conversion probability.
    expect(points.some((p) => p.includes('78%'))).toBe(true);
    // Cites held-away figure.
    expect(points.some((p) => p.toLowerCase().includes('held-away'))).toBe(true);
    // Not the old hardcoded literal.
    expect(points).not.toContain('Emphasize Meridian Partners experience with complex family structures.');
  });

  it('returns a non-empty sensible fallback when activity is empty', () => {
    const points = deriveTalkingPoints([], opp);
    expect(points.length).toBeGreaterThanOrEqual(3);
    expect(points.length).toBeLessThanOrEqual(5);
    expect(points.every((p) => p.trim().length > 0)).toBe(true);
    // Still anchors on the opportunity.
    expect(points.some((p) => p.includes('Trust & Estate Expansion'))).toBe(true);
  });

  it('never returns an empty array even with null inputs', () => {
    const points = deriveTalkingPoints(null, null);
    expect(points.length).toBeGreaterThanOrEqual(3);
    expect(points.some((p) => p.includes('this relationship expansion opportunity'))).toBe(true);
  });
});
