import { describe, it, expect } from 'vitest';
import { reportTemplateKind } from './ReportDetailPage';

describe('reportTemplateKind', () => {
  it('maps dashboard format to dashboard', () => {
    expect(reportTemplateKind('dashboard', 'Portfolio Analytics')).toBe('dashboard');
  });
  it('is case-insensitive on the format', () => {
    expect(reportTemplateKind('Dashboard', 'Portfolio Analytics')).toBe('dashboard');
    expect(reportTemplateKind('DASHBOARD', 'Anything')).toBe('dashboard');
  });
  it('maps document format to document', () => {
    expect(reportTemplateKind('document', 'Trust Summary')).toBe('document');
  });
  it('defaults any non-dashboard format to document', () => {
    expect(reportTemplateKind('pdf', 'Compliance Review')).toBe('document');
    expect(reportTemplateKind('', 'Trust Summary')).toBe('document');
  });
});
