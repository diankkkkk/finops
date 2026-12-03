/**
 * Discover keyword search — scores a card against the query terms over its own
 * text AND its classified taxonomy labels (so "cloud migration" hits a card
 * whose derived sub-practice is "Cloud migration" even if the title doesn't say
 * it). Matching is word-start prefix ("migrat" → "migration", "bank" → "banking")
 * so short filler never matches inside other words.
 *
 * Ranking blends: distinct terms matched (coverage) → weighted field score →
 * Vector Search rank → the existing reuse/freshness relevance.
 */
import type { DiscoverCard } from '@/shared/types';
import { classify } from './taxonomy';

const STOPWORDS = new Set([
  'a', 'an', 'the', 'and', 'or', 'of', 'in', 'on', 'at', 'to', 'for', 'by', 'with', 'from', 'into',
  'about', 'our', 'any', 'all', 'how', 'what', 'which', 'who', 'show', 'find', 'give', 'get', 'me',
  'need', 'want', 'that', 'this', 'these', 'those', 'have', 'has', 'are', 'is', 'was', 'were', 'can',
  'you', 'your', 'we', 'us', 'some', 'docs', 'documents', 'document', 'examples', 'example',
]);

/** Lower-cased, de-duplicated search terms (stopwords dropped, naive plural strip). */
export function queryTerms(q: string): string[] {
  const out = new Set<string>();
  for (const raw of q.toLowerCase().split(/[^a-z0-9&]+/)) {
    if (raw.length < 2 || STOPWORDS.has(raw)) continue;
    out.add(raw.length > 3 && raw.endsWith('s') && !raw.endsWith('ss') ? raw.slice(0, -1) : raw);
  }
  return [...out];
}

type Field = { text: (c: DiscoverCard) => string; weight: number; label: string };

const FIELDS: Field[] = [
  { label: 'title', weight: 5, text: (c) => c.title ?? '' },
  { label: 'sub-practice', weight: 4, text: (c) => c.tax?.subPractice ?? classify(c).subLabel },
  { label: 'sub-industry', weight: 3, text: (c) => c.tax?.subIndustry ?? '' },
  { label: 'topic', weight: 3, text: (c) => `${c.topicArea ?? ''} ${c.topicSub ?? ''}` },
  { label: 'engagement', weight: 3, text: (c) => c.engagementName ?? '' },
  { label: 'author', weight: 3, text: (c) => c.authorName ?? '' },
  { label: 'type', weight: 2, text: (c) => `${c.assetCategory ?? ''} ${c.format ?? ''} ${c.contentType ?? ''}` },
  {
    label: 'taxonomy',
    weight: 1,
    text: (c) => {
      const t = c.tax;
      if (t) return `${t.practice ?? ''} ${t.industry ?? ''} ${t.geography ?? ''} ${c.practice ?? ''} ${c.industry ?? ''} ${c.geography ?? ''}`;
      const f = classify(c);
      return `${f.practiceLabel} ${f.industryLabel} ${f.subIndustryLabel} ${f.regionLabel} ${f.engagementLabel} ${c.practice ?? ''} ${c.industry ?? ''} ${c.geography ?? ''}`;
    },
  },
];

const RE_CACHE = new Map<string, RegExp>();
function termRe(term: string): RegExp {
  let re = RE_CACHE.get(term);
  if (!re) {
    re = new RegExp(`(^|[^a-z0-9])${term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`, 'i');
    RE_CACHE.set(term, re);
  }
  return re;
}

export type KeywordMatch = {
  /** Distinct query terms matched anywhere on the card. */
  coverage: number;
  /** Weighted field score (higher = stronger match). */
  score: number;
  /** Which fields matched (for the "matched in" hint). */
  fields: string[];
};

export function scoreCard(card: DiscoverCard, terms: string[]): KeywordMatch {
  let coverage = 0;
  let score = 0;
  const fields = new Set<string>();
  for (const t of terms) {
    const re = termRe(t);
    let hit = false;
    for (const f of FIELDS) {
      if (re.test(f.text(card))) {
        score += f.weight;
        fields.add(f.label);
        hit = true;
      }
    }
    if (hit) coverage++;
  }
  return { coverage, score, fields: [...fields] };
}

/** True if any of `terms` matches the card (used to enforce residual terms). */
export function matchesAny(card: DiscoverCard, terms: string[]): boolean {
  return terms.some((t) => FIELDS.some((f) => termRe(t).test(f.text(card))));
}

/** Split `text` into plain / highlighted segments for the query terms. */
export function highlightSegments(text: string, terms: string[]): { text: string; hit: boolean }[] {
  if (!terms.length || !text) return [{ text, hit: false }];
  const alt = terms
    .map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
    .sort((a, b) => b.length - a.length)
    .join('|');
  // Highlight the matched word through its end ("migrat" → "migration").
  const re = new RegExp(`(?<![a-z0-9])((?:${alt})[a-z0-9]*)`, 'gi');
  const out: { text: string; hit: boolean }[] = [];
  let last = 0;
  for (const m of text.matchAll(re)) {
    const i = m.index ?? 0;
    if (i > last) out.push({ text: text.slice(last, i), hit: false });
    out.push({ text: m[0], hit: true });
    last = i + m[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last), hit: false });
  return out;
}
