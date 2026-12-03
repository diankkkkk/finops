import { describe, it, expect } from 'vitest';
import { pivotKpis, donutData, toneForOutlook, latestRow, type KpiRow } from './LeadershipPrimitives';

const kpi = (over: Partial<KpiRow>): KpiRow => ({
  advisor_id: 'ADV002',
  metric: 'Advisor Productivity',
  value: '98',
  delta: '+7% vs prior 30 days',
  vs_target: 'Top Quartile 72+',
  period: '30d',
  ...over,
});

describe('pivotKpis', () => {
  it('maps each row by its metric string', () => {
    const rows = [kpi({ metric: 'Advisor Productivity', value: '98' }), kpi({ metric: 'Opportunities Created', value: '256' })];
    const map = pivotKpis(rows);
    expect(map['Advisor Productivity'].value).toBe('98');
    expect(map['Opportunities Created'].value).toBe('256');
  });

  it('returns empty object for no rows', () => {
    expect(pivotKpis([])).toEqual({});
  });
});

describe('donutData', () => {
  it('attaches an itemStyle with the mapped color', () => {
    const rows = [{ mix_label: 'Client Meetings', mix_pct: 46 }];
    const out = donutData(rows, () => '#123456');
    expect(out[0].itemStyle.color).toBe('#123456');
    expect(out[0].itemStyle.borderColor).toBe('var(--card)');
    expect(out[0].mix_pct).toBe(46);
  });
});

describe('toneForOutlook', () => {
  it('maps positive-signal statuses to positive', () => {
    expect(toneForOutlook('Strong')).toBe('positive');
    expect(toneForOutlook('Healthy')).toBe('positive');
    expect(toneForOutlook('Stable')).toBe('positive');
  });
  it('maps Improving to neutral', () => {
    expect(toneForOutlook('Improving')).toBe('neutral');
  });
  it('is case-insensitive and defaults to neutral', () => {
    expect(toneForOutlook('STRONG')).toBe('positive');
    expect(toneForOutlook('Unknown')).toBe('neutral');
  });
});

describe('latestRow', () => {
  it('returns the row with the max numeric key', () => {
    const rows = [{ sort_order: 1, v: 'a' }, { sort_order: 3, v: 'c' }, { sort_order: 2, v: 'b' }];
    expect(latestRow(rows, 'sort_order')?.v).toBe('c');
  });
  it('returns undefined for empty input', () => {
    expect(latestRow([], 'sort_order')).toBeUndefined();
  });
});
