import { describe, expect, test } from 'vitest';
import type { DiscoverCard } from '@/shared/types';
import { highlightSegments, matchesAny, queryTerms, scoreCard } from './keywordSearch';
import { residualQuery } from './taxonomy';

function card(over: Partial<DiscoverCard>): DiscoverCard {
  return {
    id: over.id ?? 'AST-T',
    title: '',
    contentType: null,
    format: null,
    practice: null,
    industry: null,
    geography: null,
    confidentialityTier: 1,
    sourceSystem: null,
    nativeFileType: null,
    previewUri: null,
    authorName: null,
    engagementName: null,
    reuseCount: 0,
    freshnessScore: 0,
    createdDate: null,
    assetCategory: null,
    topicArea: null,
    topicSub: null,
    template: null,
    entitled: true,
    gated: false,
    ...over,
  } as DiscoverCard;
}

describe('queryTerms', () => {
  test('drops stopwords and strips plurals', () => {
    expect(queryTerms('cloud migration for banks in Europe')).toEqual(['cloud', 'migration', 'bank', 'europe']);
  });
  test('keeps short meaningful terms and de-duplicates', () => {
    expect(queryTerms('M&A m&a pricing')).toEqual(['m&a', 'pricing']);
  });
});

describe('residualQuery', () => {
  test('facet synonyms are consumed, free words remain', () => {
    expect(queryTerms(residualQuery('cloud migration for banks in Europe'))).toEqual([]);
    expect(queryTerms(residualQuery('Northstar pricing benchmark'))).toEqual(['northstar', 'benchmark']);
  });
});

describe('scoreCard', () => {
  test('matches at word starts only (no "for" inside "transformation")', () => {
    const c = card({ title: 'Cost transformation playbook' });
    expect(matchesAny(c, ['for'])).toBe(false);
    expect(matchesAny(c, ['transform'])).toBe(true);
  });
  test('title hits outrank taxonomy-only hits, coverage counts distinct terms', () => {
    const inTitle = card({ id: 'A', title: 'Retail banking pricing benchmark', industry: 'Financial Services' });
    const inTaxonomy = card({ id: 'B', title: 'Operating plan', industry: 'Financial Services' });
    const a = scoreCard(inTitle, ['bank', 'pricing']);
    const b = scoreCard(inTaxonomy, ['bank', 'pricing']);
    expect(a.coverage).toBe(2);
    expect(a.score).toBeGreaterThan(b.score);
    expect(a.fields).toContain('title');
  });
  test('matches engagement and author names', () => {
    const c = card({ title: 'Board readout', engagementName: 'NORTHSTAR', authorName: 'Elena Petrova' });
    expect(scoreCard(c, ['northstar', 'petrova']).fields).toEqual(expect.arrayContaining(['engagement', 'author']));
  });
});

describe('highlightSegments', () => {
  test('highlights whole words from a prefix term', () => {
    const segs = highlightSegments('Cloud Migration runbook', ['migrat', 'cloud']);
    expect(segs.filter((s) => s.hit).map((s) => s.text)).toEqual(['Cloud', 'Migration']);
    expect(segs.map((s) => s.text).join('')).toBe('Cloud Migration runbook');
  });
});
