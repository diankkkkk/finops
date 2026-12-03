// Lightweight semantic-similarity ranking over research-memory model configs.
// Powers the AltSig "find models similar in nature" live search — framed in-UI as
// Databricks Vector Search over the research-memory embeddings. Deterministic and
// client-side so it's stage-reliable: each config is reduced to a feature token
// set, the query is expanded through a small synonym vocabulary, and we score by
// weighted overlap (cosine-like) normalised to 0..1.

export interface SimRow {
  run_id: string;
  universe?: unknown;
  lookback_days?: unknown;
  objective?: unknown;
  sharpe?: unknown;
  turnover_pct?: unknown;
  is_recommended?: unknown;
  summary?: unknown;
  tags?: unknown;
}

const num = (v: unknown) => Number(v ?? 0);
const str = (v: unknown) => String(v ?? '').toLowerCase();

// Feature vocabulary — the universe of tokens a config or query can express.
// Universe / objective / lookback / sharpe / turnover buckets + behaviour flags.
function featureSet(r: SimRow): Set<string> {
  const f = new Set<string>();
  const uni = str(r.universe);
  if (uni.includes('ig') && uni.includes('hy')) {
    ['ig', 'hy', 'investment-grade', 'high-yield', 'broad'].forEach((t) => f.add(t));
  } else if (uni.includes('ig')) {
    ['ig', 'investment-grade'].forEach((t) => f.add(t));
  } else if (uni.includes('full')) {
    ['full', 'broad', 'hy', 'ig', 'all-issuers'].forEach((t) => f.add(t));
  }

  const obj = str(r.objective);
  if (obj) f.add(obj); // momentum | value | blended
  if (obj === 'blended') f.add('combined');

  const lb = num(r.lookback_days);
  if (lb && lb < 60) f.add('short-lookback');
  else if (lb && lb <= 90) f.add('mid-lookback');
  else if (lb) f.add('long-lookback');

  const s = num(r.sharpe);
  if (s >= 0.85) ['sharpe-high', 'strong', 'top'].forEach((t) => f.add(t));
  else if (s >= 0.7) f.add('sharpe-mid');
  else f.add('sharpe-low');

  const to = num(r.turnover_pct);
  if (to <= 10) ['turnover-low', 'low-turnover'].forEach((t) => f.add(t));
  else if (to <= 15) f.add('turnover-mid');
  else f.add('turnover-high');

  if (r.is_recommended === true || str(r.is_recommended) === 'true') {
    ['recommended', 'champion', 'certified'].forEach((t) => f.add(t));
  }
  if (str(r.summary).includes('caught the boeing') || str(r.summary).includes('blowout')) {
    ['catches-event', 'credit-event', 'boeing', 'early', 'lead'].forEach((t) => f.add(t));
  }
  return f;
}

// Map free-text → the same feature vocabulary, via phrase + token synonyms.
const PHRASES: [RegExp, string[]][] = [
  [/investment[\s-]?grade|\big\b/, ['ig', 'investment-grade']],
  [/high[\s-]?yield|\bhy\b|junk/, ['hy', 'high-yield']],
  [/broad|whole|all[\s-]?issuers|full/, ['broad', 'all-issuers']],
  [/momentum|trend/, ['momentum']],
  [/\bvalue\b|carry|reversion/, ['value']],
  [/blend|combined|mixed/, ['blended', 'combined']],
  [/short[\s-]?(lookback|window)|fast/, ['short-lookback']],
  [/(mid|medium)[\s-]?(lookback|window)|90[\s-]?day/, ['mid-lookback']],
  [/long[\s-]?(lookback|window)|slow/, ['long-lookback']],
  [/high[\s-]?sharpe|strong|best|top[\s-]?perform/, ['sharpe-high', 'strong', 'top']],
  [/low[\s-]?turnover|tight[\s-]?turnover|cheap[\s-]?to[\s-]?trade/, ['turnover-low', 'low-turnover']],
  [/high[\s-]?turnover/, ['turnover-high']],
  [/credit[\s-]?event|blowout|caught|early[\s-]?warning|lead/, ['catches-event', 'credit-event', 'early', 'lead']],
  [/boeing|\bba\b/, ['boeing', 'catches-event']],
  [/recommend|champion|certified/, ['recommended', 'champion', 'certified']],
];

function queryFeatures(text: string): Set<string> {
  const q = text.toLowerCase();
  const f = new Set<string>();
  for (const [re, feats] of PHRASES) {
    if (re.test(q)) feats.forEach((t) => f.add(t));
  }
  return f;
}

/** A natural-language profile of a config — used to seed the search box when the
 *  desk asks "find models like my certified champion". */
export function profileText(r: SimRow): string {
  const uni = str(r.universe).includes('hy')
    ? 'IG+HY'
    : str(r.universe).includes('full')
      ? 'broad'
      : 'IG';
  const parts = [`${uni} ${str(r.objective)}`, `${num(r.lookback_days)}-day lookback`];
  if (num(r.sharpe) >= 0.85) parts.push('high Sharpe');
  if (num(r.turnover_pct) <= 10) parts.push('low turnover');
  if (str(r.summary).includes('caught the boeing') || str(r.summary).includes('blowout'))
    parts.push('catches credit events early');
  return parts.join(', ');
}

export interface Scored<T> {
  row: T;
  score: number; // 0..1 similarity
}

/** Rank rows by similarity to the query. Empty query → score 0 for all (caller
 *  falls back to its default ordering). */
export function rankBySimilarity<T extends SimRow>(rows: T[], query: string): Scored<T>[] {
  const qf = queryFeatures(query);
  if (qf.size === 0) return rows.map((row) => ({ row, score: 0 }));
  return rows
    .map((row) => {
      const rf = featureSet(row);
      let hits = 0;
      qf.forEach((t) => {
        if (rf.has(t)) hits += 1;
      });
      // cosine-like: overlap normalised by the geometric mean of the two sizes,
      // so a tight config that matches most of the query scores high.
      const score = hits === 0 ? 0 : hits / Math.sqrt(qf.size * Math.max(rf.size, 1));
      return { row, score };
    })
    .sort((a, b) => b.score - a.score);
}
