import { describe, it, expect } from 'vitest';
import { severityTone, insightsSummary, type InsightRow } from './InsightsPage';

const row = (over: Partial<InsightRow>): InsightRow => ({
  signal_id: 'SIG-1',
  household_id: 'HH_TEST',
  symbol: 'TCPC',
  company_name: 'BlackRock TCP Capital',
  signal_date: '2026-02-27',
  source_type: 'Credit Event',
  source_description: 'desc',
  sentiment: 'Negative',
  severity_score: 0.9,
  advisor_action_needed: true,
  signal_type: 'Credit Event',
  signal: 'Credit Event',
  signal_value: 0,
  total_exposure: 0,
  rationale: 'why',
  ...over,
});

describe('severityTone', () => {
  it('is critical at or above 0.8', () => {
    expect(severityTone(0.95)).toBe('critical');
    expect(severityTone(0.8)).toBe('critical');
  });
  it('is warning between 0.5 and 0.8', () => {
    expect(severityTone(0.6)).toBe('warning');
  });
  it('is neutral below 0.5', () => {
    expect(severityTone(0.2)).toBe('neutral');
  });
});

describe('insightsSummary', () => {
  it('counts total, action-needed, high-severity, and negative rows', () => {
    const rows = [
      row({ severity_score: 0.9, advisor_action_needed: true, sentiment: 'Negative' }),
      row({ severity_score: 0.4, advisor_action_needed: false, sentiment: 'Positive' }),
      row({ severity_score: 0.85, advisor_action_needed: true, sentiment: 'Neutral' }),
    ];
    expect(insightsSummary(rows)).toEqual({ total: 3, actionNeeded: 2, highSeverity: 2, negative: 1 });
  });
  it('returns all zeros for an empty list', () => {
    expect(insightsSummary([])).toEqual({ total: 0, actionNeeded: 0, highSeverity: 0, negative: 0 });
  });
});
