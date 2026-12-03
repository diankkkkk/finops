import { describe, it, expect } from 'vitest';
import { statusTone, activitySummary, groupByAdvisor, type ActivityRow } from './ActivitiesPage';

const row = (over: Partial<ActivityRow>): ActivityRow => ({
  client_id: 'HH_MILLER',
  client_name: 'The Miller Family',
  advisor_id: 'ADV001',
  signal_id: 'SIG-MILLER-TRUST',
  signal_type: 'Trust Review',
  symbol: '',
  status: 'success',
  generated_at: '2026-05-03T07:15:00',
  ...over,
});

describe('statusTone', () => {
  it('maps success to positive', () => {
    expect(statusTone('success')).toBe('positive');
  });
  it('maps failed/error to critical', () => {
    expect(statusTone('failed')).toBe('critical');
    expect(statusTone('error')).toBe('critical');
  });
  it('maps anything else to neutral', () => {
    expect(statusTone('pending')).toBe('neutral');
  });
});

describe('activitySummary', () => {
  it('counts total and successful actions', () => {
    const rows = [row({ status: 'success' }), row({ status: 'success' }), row({ status: 'pending' })];
    expect(activitySummary(rows)).toEqual({ total: 3, success: 2 });
  });
  it('returns zeros for an empty list', () => {
    expect(activitySummary([])).toEqual({ total: 0, success: 0 });
  });
});

describe('groupByAdvisor', () => {
  const name = (id: string) => ({ ADV001: 'Alex Smith', ADV002: 'Sarah Johnson' })[id] ?? id;

  it('groups rows by owning advisor and resolves display names', () => {
    const rows = [
      row({ advisor_id: 'ADV001', signal_id: 'a' }),
      row({ advisor_id: 'ADV002', signal_id: 'b', client_id: 'HH_DELGADO' }),
      row({ advisor_id: 'ADV001', signal_id: 'c' }),
    ];
    const groups = groupByAdvisor(rows, name);
    expect(groups).toHaveLength(2);
    const alex = groups.find((g) => g.advisorId === 'ADV001');
    expect(alex?.advisorName).toBe('Alex Smith');
    expect(alex?.rows).toHaveLength(2);
    expect(groups.find((g) => g.advisorId === 'ADV002')?.rows).toHaveLength(1);
  });

  it('sorts groups by advisor name', () => {
    const rows = [row({ advisor_id: 'ADV002' }), row({ advisor_id: 'ADV001' })];
    expect(groupByAdvisor(rows, name).map((g) => g.advisorName)).toEqual(['Alex Smith', 'Sarah Johnson']);
  });
});
