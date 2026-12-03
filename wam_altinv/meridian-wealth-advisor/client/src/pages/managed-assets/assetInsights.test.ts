import { describe, it, expect } from 'vitest';
import {
  consolidationInsight,
  concentrationInsight,
  liquidityInsight,
  oversightInsight,
  buildAssetInsights,
} from './assetInsights';

describe('consolidationInsight', () => {
  it('fires when held-away assets exist and reports the held-away total', () => {
    const ins = consolidationInsight([
      { category: 'Investment Management', managed_value: 6_100_000_000, held_away_value: 0 },
      { category: 'Family Office Services', managed_value: 0, held_away_value: 12_400_000_000 },
    ]);
    expect(ins).not.toBeNull();
    expect(ins?.kind).toBe('consolidation');
    expect(ins?.chipValue).toContain('B'); // $12.4B held-away
  });

  it('returns null when nothing is held away', () => {
    expect(
      consolidationInsight([{ category: 'Investment Management', managed_value: 100, held_away_value: 0 }])
    ).toBeNull();
  });

  it('coerces string numerics from the warehouse', () => {
    const ins = consolidationInsight([{ category: 'x', managed_value: '1000', held_away_value: '3000' }]);
    expect(ins).not.toBeNull();
    // 3000 / 4000 = 75%
    expect(ins?.body).toContain('75%');
  });
});

describe('concentrationInsight', () => {
  it('fires on the largest slice at or above threshold and escalates tone past 60%', () => {
    const ins = concentrationInsight([
      { asset_class: 'Concentrated Single-Stock', value: 2_960_000_000, pct: 88 },
      { asset_class: 'Private Equity', value: 252_000_000, pct: 7 },
    ]);
    expect(ins?.kind).toBe('concentration');
    expect(ins?.tone).toBe('critical'); // 88% >= 60
    expect(ins?.chipValue).toBe('88%');
  });

  it('stays null below the threshold (well-diversified book)', () => {
    expect(
      concentrationInsight([
        { asset_class: 'Real Estate', value: 45, pct: 30 },
        { asset_class: 'Private Equity', value: 30, pct: 25 },
      ])
    ).toBeNull();
  });

  it('returns null with no complex assets', () => {
    expect(concentrationInsight([])).toBeNull();
  });
});

describe('liquidityInsight', () => {
  it('compares illiquid value against available liquidity and includes the note', () => {
    const ins = liquidityInsight(
      [{ asset_class: 'Commercial Real Estate', value: 5_580_000_000, pct: 45 }],
      [{ available: 9_400_000, sufficiency_note: 'Ample liquidity for planning actions' }]
    );
    expect(ins?.kind).toBe('liquidity');
    expect(ins?.body).toContain('Ample liquidity for planning actions');
  });

  it('returns null when there are no illiquid assets', () => {
    expect(liquidityInsight([], [{ available: 100 }])).toBeNull();
  });
});

describe('oversightInsight', () => {
  it('counts alert+watch holdings and leads with an alert name', () => {
    const ins = oversightInsight([
      { name: 'Blackstone PE Strategic Capital IV', risk_flag: 'alert' },
      { name: 'Owl Rock Technology Finance', risk_flag: 'watch' },
      { name: 'Apple Inc.', risk_flag: 'none' },
    ]);
    expect(ins?.kind).toBe('oversight');
    expect(ins?.chipValue).toBe('2');
    expect(ins?.tone).toBe('critical'); // has an alert
    expect(ins?.body).toContain('Blackstone');
  });

  it('returns null when nothing is flagged', () => {
    expect(oversightInsight([{ name: 'Apple Inc.', risk_flag: 'none' }])).toBeNull();
  });
});

describe('buildAssetInsights', () => {
  it('assembles applicable insights in order and drops nulls', () => {
    const insights = buildAssetInsights({
      categories: [{ category: 'x', managed_value: 1000, held_away_value: 3000 }],
      complex: [{ asset_class: 'Founding Brand Equity', value: 180, pct: 76 }],
      liquidity: [{ available: 48, sufficiency_note: 'Ample' }],
      holdings: [{ name: 'Castellano Brands', risk_flag: 'alert' }],
    });
    expect(insights.map((i) => i.kind)).toEqual(['consolidation', 'concentration', 'liquidity', 'oversight']);
  });

  it('returns an empty list for a clean, fully-managed household with no complex assets', () => {
    const insights = buildAssetInsights({
      categories: [{ category: 'x', managed_value: 1000, held_away_value: 0 }],
      complex: [],
      liquidity: [],
      holdings: [{ name: 'Apple Inc.', risk_flag: 'none' }],
    });
    expect(insights).toEqual([]);
  });
});
