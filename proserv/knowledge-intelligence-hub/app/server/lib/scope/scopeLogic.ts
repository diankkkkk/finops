/*
 * scopeLogic.ts
 * Faithful TypeScript port of the reference scope-logic.js. Derives the three
 * Discover scopes (Narrow, Recommended, Broaden) from a user's profile,
 * engagements, and relationship graphs for regions, industries, and practices.
 * Pure and dependency-free. Deterministic: same input always yields same output.
 *
 * Design rules
 *  - Narrow      = ONE region, ONE industry, ONE practice, and a specific set of sub-industries.
 *  - Recommended = Narrow + 1 adjacent region + ALL sub-industries of the industry
 *                  (+ a tightly coupled "companion" practice when the graph edge is >= 0.80).
 *  - Broaden     = Recommended + more regions / industries / practices, each admitted only if
 *                  related to the anchor (graph) or the user has worked in it (signal).
 *  - Strict nesting: Narrow ⊆ Recommended ⊆ Broaden, in every dimension.
 *
 * Per-user overrides (profile.overrides) are applied AROUND the derivation, never inside the graphs.
 * Graph edges, weights, thresholds, caps and the companion rule are admin-only config.
 *
 * The taxonomy / graphs / defaults below are the reference seed values. The admin
 * Configure flow (Phase 2) will supply them from versioned config via `options`.
 */

// ---------- Types ----------
export type Dim = 'region' | 'industry' | 'practice';
export type ScopeName = 'narrow' | 'recommended' | 'broaden';

export interface Primary { region?: string; practice?: string; industry?: string }
export interface Engagement {
  id?: string; name?: string; status?: string;
  region?: string; practice?: string; industry?: string; subIndustry?: string;
}
export interface OverridesInput {
  pins?: Partial<Record<'regions' | 'industries' | 'practices', string[]>>;
  hides?: Partial<Record<'regions' | 'industries' | 'practices', string[]>>;
  excludedEngagements?: string[];
  defaultScope?: ScopeName;
}
export interface Profile {
  name?: string; title?: string;
  primary?: Primary;
  engagements?: Engagement[];
  locks?: Partial<Record<Dim, boolean>>;
  overrides?: OverridesInput;
}

export interface Candidate {
  value: string; edge: number; signal: number; score: number;
  kind?: 'graph' | 'companion' | 'pinned'; pinned?: boolean; hidden?: boolean;
}
export interface Scope {
  regions: string[]; industries: string[]; practices: string[]; subIndustries: string[];
  available: boolean; count?: number;
  // `why` is a per-dimension list of Candidate reasons on recommended/broaden,
  // and a short string on narrow.subIndustries — kept loose to match the reference.
  why?: Record<string, unknown>;
}
export interface ScopeConfig {
  weights: { graph: number; signal: number };
  threshold: Record<Dim, number>;
  caps: {
    recommended: { extraRegions: number; extraIndustries: number; extraPractices: number; companionPractices: number };
    broaden: { extraRegions: number; extraIndustries: number; extraPractices: number };
  };
  companion: { practice: number };
  statusWeight: Record<string, number>;
  profileBonus: number;
  narrowSubCap: number;
  maxPins: number;
  relaxSteps: number[];
  firmSubPopularity: Record<string, string[]> | null;
  demo: {
    firmWide: number;
    region: Record<string, number>;
    industry: Record<string, number>;
    practice: Record<string, number>;
  };
}
export interface BuildResult {
  anchor: { region: string; industry: string; practice: string; subIndustries: string[] };
  scopes: Record<ScopeName, Scope>;
  warnings: string[];
  overrides: { pins: Record<Dim, string[]>; hides: Record<Dim, string[]>; excludedEngagements: string[] };
  debug: {
    ranks: Record<Dim, Candidate[]>;
    evidence: Evidence;
    relaxedBy: number;
    config: ScopeConfig;
  };
}

interface Evidence {
  region: Record<string, number>;
  practice: Record<string, number>;
  industry: Record<string, number>;
  sub: Record<string, Record<string, number>>;
}
export type GraphFn = ((x: string, y: string) => number) & { edges: Array<{ a: string; b: string; w: number }> };

// ---------- Taxonomy ----------
export const P = {
  CS: 'Corporate Strategy', MA: 'M&A / Corporate Finance', OP: 'Operations', TD: 'Technology / Digital',
  OR: 'Organization / People', MS: 'Marketing & Sales / Commercial', RC: 'Risk & Compliance',
  ES: 'Sustainability / ESG', PS: 'Public Sector / Government',
} as const;
export const I = {
  FS: 'Financial Services', HC: 'Healthcare & Life Sciences', MF: 'Manufacturing & Automotive',
  EU: 'Energy & Utilities', PU: 'Public & Social Sector', AD: 'Aerospace & Defense',
  ME: 'Media & Entertainment', TC: 'Telecommunications', DN: 'Digital Natives / Technology',
  GM: 'Gaming', CR: 'Consumer Goods & Retail', TH: 'Travel & Hospitality', PC: 'Private Capital',
} as const;
export const R = {
  EUR: 'Europe', NA: 'North America', EEMA: 'EEMA', APAC: 'APAC', LA: 'Latin America', GC: 'Greater China',
} as const;
export const PRACTICES: string[] = Object.values(P);
export const INDUSTRIES: string[] = Object.values(I);
export const REGIONS: string[] = Object.values(R);

export const SUBS: Record<string, string[]> = {
  [I.FS]: ['Banking', 'Insurance', 'Wealth & Asset Management', 'Capital Markets & Investment Banking', 'Payments & Payment Infrastructure', 'Fintech'],
  [I.HC]: ['Providers', 'Payers', 'Pharmaceuticals', 'Biotechnology', 'Medical Devices & Diagnostics', 'Digital Health / Health Tech'],
  [I.MF]: ['Industrial / Heavy Manufacturing', 'Automotive OEMs', 'Auto Suppliers & Components', 'EV & Mobility', 'Chemicals & Materials', 'Industrial Equipment & Machinery'],
  [I.EU]: ['Oil & Gas', 'Electric Power Generation', 'Utilities (T&D, water, gas)', 'Renewable Energy', 'Nuclear'],
  [I.PU]: ['Federal / National Government', 'State & Local Government', 'Education', 'Nonprofits & NGOs', 'International Development'],
  [I.AD]: ['Commercial Aerospace', 'Defense Primes', 'Defense Subcontractors', 'Space / Satellite'],
  [I.ME]: ['Film & TV Studios', 'Streaming Platforms', 'Music & Audio', 'Publishing', 'Advertising & AdTech'],
  [I.TC]: ['Wireless / Mobile Carriers', 'Fixed-Line / Broadband', 'Infrastructure (towers, fiber)', 'Telecom Equipment Vendors'],
  [I.DN]: ['Software (SaaS)', 'Cloud Infrastructure', 'E-commerce & Marketplaces', 'Social Media & Consumer Internet', 'AI / Machine Learning', 'Hardware & Semiconductors', 'Cybersecurity'],
  [I.GM]: ['Video Game Publishers & Studios', 'Mobile Gaming', 'Esports', 'Casino & Gambling Operators'],
  [I.CR]: ['Luxury', 'Grocery & Food Retail', 'Apparel & Fashion', 'Specialty & Big-Box Retail', 'E-commerce / DTC', 'Food & Beverage'],
  [I.TH]: ['Airlines', 'Hotels & Lodging', 'Online Travel Agencies', 'Restaurants & Food Service', 'Cruise Lines'],
  [I.PC]: ['Private Equity Funds', 'Venture Capital Funds', 'Hedge Funds', 'Family Offices', 'Fund Administration & Services'],
};

// ---------- Relationship graphs (symmetric affinity, 0..1; missing pair = 0) ----------
const PRACTICE_EDGES: Array<[keyof typeof P, keyof typeof P, number]> = [
  ['CS', 'MA', .85], ['CS', 'OP', .60], ['CS', 'MS', .65], ['CS', 'TD', .55], ['CS', 'ES', .55], ['CS', 'OR', .45], ['CS', 'RC', .35], ['CS', 'PS', .35],
  ['MA', 'RC', .55], ['MA', 'OP', .50], ['MA', 'OR', .40], ['MA', 'TD', .35], ['MA', 'MS', .30], ['MA', 'ES', .25], ['MA', 'PS', .10],
  ['OP', 'TD', .60], ['OP', 'OR', .50], ['OP', 'ES', .55], ['OP', 'RC', .40], ['OP', 'MS', .35], ['OP', 'PS', .25],
  ['TD', 'RC', .60], ['TD', 'OR', .45], ['TD', 'MS', .45], ['TD', 'PS', .50], ['TD', 'ES', .30],
  ['OR', 'MS', .30], ['OR', 'PS', .40], ['OR', 'RC', .25], ['OR', 'ES', .25],
  ['MS', 'RC', .20], ['MS', 'ES', .25], ['MS', 'PS', .10],
  ['RC', 'PS', .50], ['RC', 'ES', .45],
  ['ES', 'PS', .40],
];
const INDUSTRY_EDGES: Array<[keyof typeof I, keyof typeof I, number]> = [
  ['FS', 'PC', .80], ['FS', 'DN', .45], ['FS', 'CR', .30], ['FS', 'PU', .30],
  ['HC', 'PU', .50], ['HC', 'PC', .45], ['HC', 'DN', .40], ['HC', 'CR', .30],
  ['MF', 'EU', .65], ['MF', 'AD', .65], ['MF', 'CR', .50], ['MF', 'PC', .40], ['MF', 'DN', .35],
  ['EU', 'PU', .40], ['EU', 'PC', .40],
  ['AD', 'PU', .60], ['AD', 'DN', .35],
  ['ME', 'GM', .70], ['ME', 'TC', .65], ['ME', 'DN', .55], ['ME', 'CR', .40],
  ['TC', 'DN', .65], ['TC', 'GM', .35],
  ['DN', 'GM', .60], ['DN', 'CR', .45], ['DN', 'PC', .40],
  ['CR', 'TH', .65], ['CR', 'PC', .45],
  ['TH', 'GM', .35], ['TH', 'PC', .35],
];
const REGION_EDGES: Array<[keyof typeof R, keyof typeof R, number]> = [
  ['EUR', 'EEMA', .80], ['EUR', 'NA', .75], ['EUR', 'APAC', .45], ['EUR', 'LA', .35], ['EUR', 'GC', .30],
  ['NA', 'LA', .55], ['NA', 'APAC', .55], ['NA', 'GC', .40], ['NA', 'EEMA', .30],
  ['APAC', 'GC', .70], ['APAC', 'EEMA', .40],
  ['EEMA', 'GC', .30],
];

function makeGraph(dict: Record<string, string>, edges: Array<[string, string, number]>): GraphFn {
  const m = new Map<string, number>();
  edges.forEach(([a, b, w]) => {
    const A = dict[a], B = dict[b];
    if (!A || !B) throw new Error('Unknown node in edge ' + a + '-' + b);
    m.set(A + '|' + B, w); m.set(B + '|' + A, w);
  });
  const weight = ((x: string, y: string) => (x === y ? 1 : (m.get(x + '|' + y) || 0))) as GraphFn;
  weight.edges = edges.map(([a, b, w]) => ({ a: dict[a], b: dict[b], w }));
  return weight;
}
export const GRAPHS: Record<Dim, GraphFn> = {
  practice: makeGraph(P as unknown as Record<string, string>, PRACTICE_EDGES as Array<[string, string, number]>),
  industry: makeGraph(I as unknown as Record<string, string>, INDUSTRY_EDGES as Array<[string, string, number]>),
  region: makeGraph(R as unknown as Record<string, string>, REGION_EDGES as Array<[string, string, number]>),
};

// ---------- Defaults (every knob lives here) ----------
export const DEFAULTS: ScopeConfig = {
  weights: { graph: 0.6, signal: 0.4 },
  threshold: { region: 0.30, industry: 0.30, practice: 0.30 },
  caps: {
    recommended: { extraRegions: 1, extraIndustries: 0, extraPractices: 0, companionPractices: 1 },
    broaden: { extraRegions: 2, extraIndustries: 2, extraPractices: 2 },
  },
  companion: { practice: 0.80 },
  statusWeight: { active: 3, recent: 2, past: 1 },
  profileBonus: 2,
  narrowSubCap: 3,
  maxPins: 3,
  relaxSteps: [0, 0.10, 0.20],
  firmSubPopularity: null,
  demo: {
    firmWide: 4680,
    region: { Europe: .28, 'North America': .30, EEMA: .09, APAC: .16, 'Latin America': .08, 'Greater China': .09 },
    industry: {
      'Financial Services': .16, 'Healthcare & Life Sciences': .13, 'Manufacturing & Automotive': .11, 'Energy & Utilities': .08,
      'Public & Social Sector': .07, 'Aerospace & Defense': .04, 'Media & Entertainment': .04, 'Telecommunications': .05,
      'Digital Natives / Technology': .10, Gaming: .02, 'Consumer Goods & Retail': .12, 'Travel & Hospitality': .04, 'Private Capital': .04,
    },
    practice: {
      'Corporate Strategy': .20, 'M&A / Corporate Finance': .12, Operations: .14, 'Technology / Digital': .14,
      'Organization / People': .07, 'Marketing & Sales / Commercial': .10, 'Risk & Compliance': .12,
      'Sustainability / ESG': .05, 'Public Sector / Government': .06,
    },
  },
};

/* eslint-disable @typescript-eslint/no-explicit-any */
function merge(base: any, over: any): any {
  if (!over) return base;
  const out: any = Array.isArray(base) ? base.slice() : Object.assign({}, base);
  Object.keys(over).forEach((k) => {
    const v = over[k];
    out[k] = v && typeof v === 'object' && !Array.isArray(v) && base[k] && typeof base[k] === 'object' && !Array.isArray(base[k])
      ? merge(base[k], v) : v;
  });
  return out;
}
/* eslint-enable @typescript-eslint/no-explicit-any */

// ---------- Evidence and anchor ----------
function evidence(profile: Profile, cfg: ScopeConfig): Evidence {
  const ev: Evidence = { region: {}, practice: {}, industry: {}, sub: {} };
  const add = (obj: Record<string, number>, key: string | undefined, w: number) => { if (key) obj[key] = (obj[key] || 0) + w; };
  const pr = profile.primary || {};
  add(ev.region, pr.region, cfg.profileBonus);
  add(ev.practice, pr.practice, cfg.profileBonus);
  add(ev.industry, pr.industry, cfg.profileBonus);
  (profile.engagements || []).forEach((e) => {
    const w = e.status != null && cfg.statusWeight[e.status] != null ? cfg.statusWeight[e.status] : 1;
    add(ev.region, e.region, w); add(ev.practice, e.practice, w); add(ev.industry, e.industry, w);
    if (e.industry && e.subIndustry) {
      ev.sub[e.industry] = ev.sub[e.industry] || {};
      add(ev.sub[e.industry], e.subIndustry, w);
    }
  });
  return ev;
}
function shares(weights: Record<string, number>): Record<string, number> {
  const total = Object.values(weights).reduce((a, b) => a + b, 0);
  const out: Record<string, number> = {};
  Object.keys(weights).forEach((k) => { out[k] = total ? weights[k] / total : 0; });
  return out;
}
function argmax(weights: Record<string, number>, primary: string | undefined, fallback: string): string {
  const e = Object.entries(weights);
  if (!e.length) return fallback;
  e.sort((a, b) => b[1] - a[1] || (Number(b[0] === primary) - Number(a[0] === primary)) || a[0].localeCompare(b[0]));
  return e[0][0];
}
const sortedKeys = (obj: Record<string, number>): string[] =>
  Object.entries(obj).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map((e) => e[0]);

function rank(nodes: string[], anchor: string, graph: GraphFn, signal: Record<string, number>, cfg: ScopeConfig): Candidate[] {
  return nodes.filter((n) => n !== anchor).map((n) => {
    const edge = graph(anchor, n), sig = signal[n] || 0;
    return { value: n, edge, signal: sig, score: cfg.weights.graph * edge + cfg.weights.signal * sig };
  }).sort((x, y) => y.score - x.score || y.edge - x.edge || x.value.localeCompare(y.value));
}

const same = (a: Scope, b: Scope): boolean => (['regions', 'industries', 'practices', 'subIndustries'] as const).every((k) =>
  JSON.stringify((a[k] as string[]).slice().sort()) === JSON.stringify((b[k] as string[]).slice().sort()));
const uniq = (arr: string[]): string[] => arr.filter((v, i) => arr.indexOf(v) === i);
const allSubs = (inds: string[]): string[] => inds.reduce<string[]>((acc, i) => acc.concat(SUBS[i] || []), []);

// ---------- Overrides ----------
const DIMS: Dim[] = ['region', 'industry', 'practice'];
const DIM_KEYS: Record<Dim, 'regions' | 'industries' | 'practices'> = { region: 'regions', industry: 'industries', practice: 'practices' };
const VALID: Record<Dim, string[]> = { region: REGIONS, industry: INDUSTRIES, practice: PRACTICES };

function normalizeOverrides(ov: OverridesInput | undefined, cfg: ScopeConfig, warnings: string[]) {
  const src = ov || {};
  const out = {
    pins: {} as Record<Dim, string[]>,
    hides: {} as Record<Dim, string[]>,
    excludedEngagements: (src.excludedEngagements || []).slice(),
  };
  DIMS.forEach((d) => {
    const key = DIM_KEYS[d];
    const pins = uniq(((src.pins || {})[key] || []).filter((v) => VALID[d].indexOf(v) >= 0));
    const hides = uniq(((src.hides || {})[key] || []).filter((v) => VALID[d].indexOf(v) >= 0));
    if (pins.length > cfg.maxPins) warnings.push('Only the first ' + cfg.maxPins + ' pinned ' + key + ' are used.');
    out.pins[d] = pins.slice(0, cfg.maxPins);
    out.hides[d] = hides.filter((v) => {
      if (out.pins[d].indexOf(v) >= 0) { warnings.push('"' + v + '" is both pinned and hidden; the pin wins.'); return false; }
      return true;
    });
  });
  return out;
}

// Build a graph lookup fn from an admin-published edge list. Lets the Configure
// mode swap in edited graphs without touching the baked seed above.
export function buildGraphFromEdges(edges: Array<{ a: string; b: string; w: number } | [string, string, number]>): GraphFn {
  const m = new Map<string, number>();
  const norm = edges.map((e) => (Array.isArray(e) ? { a: e[0], b: e[1], w: e[2] } : e));
  norm.forEach(({ a, b, w }) => { m.set(a + '|' + b, w); m.set(b + '|' + a, w); });
  const weight = ((x: string, y: string) => (x === y ? 1 : (m.get(x + '|' + y) || 0))) as GraphFn;
  weight.edges = norm;
  return weight;
}

// ---------- Main ----------
export function buildScopes(
  profile: Profile,
  options?: Partial<ScopeConfig>,
  graphOverride?: Partial<Record<Dim, GraphFn>>,
): BuildResult {
  const cfg: ScopeConfig = merge(DEFAULTS, options);
  const graphs: Record<Dim, GraphFn> = {
    region: graphOverride?.region ?? GRAPHS.region,
    industry: graphOverride?.industry ?? GRAPHS.industry,
    practice: graphOverride?.practice ?? GRAPHS.practice,
  };
  const warnings: string[] = [];
  const ovn = normalizeOverrides(profile.overrides, cfg, warnings);

  // Excluded engagements never reach the evidence
  const excluded = new Set(ovn.excludedEngagements);
  const effective: Profile = Object.assign({}, profile, {
    engagements: (profile.engagements || []).filter((e) => !excluded.has(e.id || e.name || '')),
  });
  const ev = evidence(effective, cfg);
  const pr = profile.primary || {};
  const locks = profile.locks || {};

  const pickAnchor = (d: Dim, weights: Record<string, number>) =>
    (locks[d] && pr[d]) ? (pr[d] as string) : argmax(weights, pr[d], VALID[d][0]);
  const anchor = {
    region: pickAnchor('region', ev.region),
    practice: pickAnchor('practice', ev.practice),
    industry: pickAnchor('industry', ev.industry),
  };

  // The anchor can be neither hidden nor meaningfully pinned
  DIMS.forEach((d) => {
    const i = ovn.hides[d].indexOf(anchor[d]);
    if (i >= 0) { ovn.hides[d].splice(i, 1); warnings.push('"' + anchor[d] + '" is your anchor and cannot be hidden.'); }
    ovn.pins[d] = ovn.pins[d].filter((v) => v !== anchor[d]);
  });
  const hid: Record<Dim, Set<string>> = { region: new Set(), industry: new Set(), practice: new Set() };
  DIMS.forEach((d) => { hid[d] = new Set(ovn.hides[d]); });
  const avail = (ranked: Candidate[], d: Dim) => ranked.filter((c) => !hid[d].has(c.value));

  // Narrow sub-industries: those the user has actually worked in, else firm-popular defaults
  let narrowSubs = sortedKeys(ev.sub[anchor.industry] || {}).slice(0, cfg.narrowSubCap);
  let subSource = 'engagements';
  if (!narrowSubs.length) {
    const pop = (cfg.firmSubPopularity && cfg.firmSubPopularity[anchor.industry]) || SUBS[anchor.industry];
    narrowSubs = pop.slice(0, 2);
    subSource = 'firm-popularity';
  }

  const sig = { region: shares(ev.region), practice: shares(ev.practice), industry: shares(ev.industry) };
  const ranks: Record<Dim, Candidate[]> = {
    region: rank(REGIONS, anchor.region, graphs.region, sig.region, cfg),
    industry: rank(INDUSTRIES, anchor.industry, graphs.industry, sig.industry, cfg),
    practice: rank(PRACTICES, anchor.practice, graphs.practice, sig.practice, cfg),
  };

  const narrow: Scope = {
    regions: [anchor.region], industries: [anchor.industry], practices: [anchor.practice],
    subIndustries: narrowSubs, available: true,
    why: { subIndustries: subSource },
  };

  function compute(shift: number) {
    const tau = {
      region: cfg.threshold.region - shift, industry: cfg.threshold.industry - shift, practice: cfg.threshold.practice - shift,
    };
    const ok = (c: Candidate, t: number) => c.score + 1e-9 >= t;
    const top = (ranked: Candidate[], n: number, t: number, exclude: string[]) =>
      ranked.filter((c) => exclude.indexOf(c.value) < 0 && ok(c, t)).slice(0, Math.max(0, n));
    const tag = (list: Candidate[], kind: Candidate['kind']): Candidate[] => list.map((c) => Object.assign({ kind }, c));

    // Recommended extras (hidden values are never candidates)
    const rc = cfg.caps.recommended;
    const rankR = avail(ranks.region, 'region'), rankI = avail(ranks.industry, 'industry'), rankP = avail(ranks.practice, 'practice');
    const recR = top(rankR, rc.extraRegions, tau.region, []);
    const recI = top(rankI, rc.extraIndustries, tau.industry, []);
    const comp = rankP.filter((c) => c.edge + 1e-9 >= cfg.companion.practice).slice(0, rc.companionPractices);
    const recP = tag(comp, 'companion').concat(tag(top(rankP, rc.extraPractices, tau.practice, comp.map((c) => c.value)), 'graph'));

    // Broaden extras (totals include the Recommended extras)
    const bc = cfg.caps.broaden;
    const extend = (recX: Candidate[], ranked: Candidate[], cap: number, t: number) =>
      recX.concat(tag(top(ranked, cap - recX.length, t, recX.map((c) => c.value)), 'graph'));
    const bR = extend(tag(recR, 'graph'), rankR, bc.extraRegions, tau.region);
    const bI = extend(tag(recI, 'graph'), rankI, bc.extraIndustries, tau.industry);
    const bP = extend(recP, rankP, bc.extraPractices, tau.practice);

    const mk = (rX: Candidate[], iX: Candidate[], pX: Candidate[]): Scope => {
      // Pins sit on top of the caps and never displace a graph-selected value
      const build = (anchorVal: string, extras: Candidate[], pins: string[]) => {
        const vals = [anchorVal].concat(extras.map((c) => c.value));
        const added = pins.filter((v) => vals.indexOf(v) < 0);
        return {
          values: vals.concat(added),
          why: extras.map((c) => Object.assign({}, c, pins.indexOf(c.value) >= 0 ? { pinned: true } : {}))
            .concat(added.map((v) => ({ value: v, kind: 'pinned', pinned: true } as Candidate))),
        };
      };
      const R_ = build(anchor.region, rX, ovn.pins.region);
      const I_ = build(anchor.industry, iX, ovn.pins.industry);
      const P_ = build(anchor.practice, pX, ovn.pins.practice);
      return {
        regions: R_.values, industries: I_.values, practices: P_.values,
        subIndustries: allSubs(I_.values), available: true,
        why: { regions: R_.why, industries: I_.why, practices: P_.why, subIndustries: 'all sub-industries of ' + I_.values.join(', ') },
      };
    };
    return { recommended: mk(recR, recI, recP), broaden: mk(bR, bI, bP), shift };
  }

  let result = compute(cfg.relaxSteps[0] ?? 0);
  for (const shift of cfg.relaxSteps) {
    result = compute(shift);
    if (!same(result.recommended, narrow) && !same(result.broaden, result.recommended)) break;
  }
  result.recommended.available = !same(result.recommended, narrow);
  result.broaden.available = !same(result.broaden, result.recommended);

  const scopes: Record<ScopeName, Scope> = { narrow, recommended: result.recommended, broaden: result.broaden };
  (Object.keys(scopes) as ScopeName[]).forEach((k) => { scopes[k].count = estimateCount(scopes[k], cfg); });

  const markHidden = (list: Candidate[], d: Dim) => list.map((c) => Object.assign({}, c, { hidden: hid[d].has(c.value) }));
  return {
    anchor: Object.assign({ subIndustries: narrowSubs }, anchor),
    scopes,
    warnings,
    overrides: ovn,
    debug: {
      ranks: {
        region: markHidden(ranks.region, 'region'),
        industry: markHidden(ranks.industry, 'industry'),
        practice: markHidden(ranks.practice, 'practice'),
      },
      evidence: ev, relaxedBy: result.shift, config: cfg,
    },
  };
}

// Demo-only estimate. In production replace with a real count query on the asset index.
export function estimateCount(scope: Scope, cfg?: ScopeConfig): number {
  const d = (cfg || DEFAULTS).demo;
  const sum = (list: string[], table: Record<string, number>) => list.reduce((a, k) => a + (table[k] || 0), 0);
  const indShare = scope.industries.reduce((a, ind) => {
    const total = (SUBS[ind] || []).length || 1;
    const picked = (SUBS[ind] || []).filter((s) => scope.subIndustries.indexOf(s) >= 0).length;
    return a + (d.industry[ind] || 0) * (picked / total);
  }, 0);
  return Math.round(d.firmWide * sum(scope.regions, d.region) * sum(scope.practices, d.practice) * indShare);
}

// ---------- Sample personas (for tests and demos) ----------
const eng = (name: string, status: string, region: string, practice: string, industry: string, subIndustry: string): Engagement =>
  ({ name, status, region, practice, industry, subIndustry });
export const PERSONAS: Profile[] = [
  { name: 'Emily Carter', title: 'Strategy consultant, consumer', primary: { region: R.EUR, practice: P.CS, industry: I.CR },
    engagements: [
      eng('Northstar — EMEA Market Entry', 'active', R.EUR, P.CS, I.CR, 'Luxury'),
      eng('Nordic Grocery Growth Strategy', 'active', R.EUR, P.CS, I.CR, 'Grocery & Food Retail'),
      eng('DACH Cost Transformation', 'recent', R.EUR, P.OP, I.MF, 'Industrial / Heavy Manufacturing'),
      eng('UK Consumer M&A Screen', 'recent', R.EUR, P.MA, I.CR, 'Specialty & Big-Box Retail')] },
  { name: 'Raj Patel', title: 'Deal advisor, private equity', primary: { region: R.NA, practice: P.MA, industry: I.PC },
    engagements: [
      eng('Atlas Roll-up Diligence', 'active', R.NA, P.MA, I.PC, 'Private Equity Funds'),
      eng('Fund III Valuation', 'recent', R.NA, P.MA, I.PC, 'Private Equity Funds'),
      eng('Family Office Review', 'past', R.NA, P.MA, I.PC, 'Family Offices'),
      eng('Harbor Carve-out', 'recent', R.NA, P.MA, I.MF, 'Industrial / Heavy Manufacturing')] },
  { name: 'Priya Raman', title: 'Technology lead, APAC', primary: { region: R.APAC, practice: P.TD, industry: I.DN },
    engagements: [
      eng('Sunrise Cloud Migration', 'active', R.APAC, P.TD, I.DN, 'Cloud Infrastructure'),
      eng('Lotus AI Platform', 'active', R.APAC, P.TD, I.DN, 'AI / Machine Learning'),
      eng('Telco Data Platform', 'recent', R.APAC, P.TD, I.TC, 'Wireless / Mobile Carriers')] },
  { name: 'Fatima Al-Mansouri', title: 'Risk lead, financial services', primary: { region: R.EEMA, practice: P.RC, industry: I.FS },
    engagements: [
      eng('Gulf Bank AML Uplift', 'active', R.EEMA, P.RC, I.FS, 'Banking'),
      eng('Insurer Model Risk Review', 'recent', R.EEMA, P.RC, I.FS, 'Insurance')] },
  { name: 'Anna Weber', title: 'Public sector lead', primary: { region: R.EUR, practice: P.PS, industry: I.PU },
    engagements: [
      eng('Digital Services Roadmap', 'active', R.EUR, P.PS, I.PU, 'State & Local Government'),
      eng('Education Reform Review', 'recent', R.EUR, P.PS, I.PU, 'Education'),
      eng('Defense Procurement Study', 'recent', R.EUR, P.PS, I.AD, 'Defense Primes')] },
  { name: 'Marco Silva', title: 'Commercial lead, Latin America', primary: { region: R.LA, practice: P.MS, industry: I.CR },
    engagements: [
      eng('Pricing Reset', 'active', R.LA, P.MS, I.CR, 'Grocery & Food Retail'),
      eng('Loyalty Relaunch', 'active', R.LA, P.MS, I.CR, 'Apparel & Fashion'),
      eng('E-commerce Channel Strategy', 'recent', R.LA, P.MS, I.CR, 'E-commerce / DTC')] },
];
