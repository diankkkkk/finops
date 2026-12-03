import { describe, it, expect } from 'vitest';
import { reportBadgeTone } from './ReportsPage';

describe('reportBadgeTone', () => {
  it('maps Compliance to critical', () => {
    expect(reportBadgeTone('Compliance')).toBe('critical');
  });
  it('maps Trust & Estate Summary to warning', () => {
    expect(reportBadgeTone('Trust & Estate Summary')).toBe('warning');
  });
  it('maps Portfolio Analytics to positive', () => {
    expect(reportBadgeTone('Portfolio Analytics')).toBe('positive');
  });
  it('maps anything else to neutral', () => {
    expect(reportBadgeTone('Quarterly Review')).toBe('neutral');
  });
});
