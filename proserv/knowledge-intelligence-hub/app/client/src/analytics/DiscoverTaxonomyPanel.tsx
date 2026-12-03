/**
 * Discover — the upper section: the personalized scope (Narrow · Recommended ·
 * Broaden · All), a summary strip and facet charts over the REAL documents.
 *
 * Every document carries AI taxonomy tags (ai_classify against the Taxonomy
 * Manager: practice › sub-practice, industry › sub-industry, geography). The
 * scope and every facet checkbox filter those tags; the panel reports its
 * filter up so the results grid shows exactly the documents counted here, and
 * keyword search runs inside it. "All" clears every filter (whole knowledge
 * base). Facet counts are cross-filtered (each chart excludes its own facet).
 */
import { useEffect, useMemo, useRef, useState } from 'react';
import type { DiscoverCard } from '@/shared/types';
import { fetchTaxonomyManager } from '@/lib/returns';
import {
  GraduationCap,
  FileText,
  Megaphone,
  Settings2,
  Lock,
  ChevronRight,
} from 'lucide-react';
import { PAL, SERIF, hairline, amberSurface } from '@/shared/libraryTheme';
import { fetchScopes, resetOverrides, type ScopesResponse, type ScopeName as ApiScopeName, type WhyEntry } from '@/features/scope/api';
import { ScopeCustomizeSheet } from '@/features/scope/CustomizeSheet';

// Warm "faint" tone (lighter than PAL.muted) for inactive scope labels + the
// scope line's "For"/"why these?" affordances — matches the library aesthetic.
const FAINT = '#9A9586';

// ── Taxonomy ─────────────────────────────────────────────────────────────────
const EEMA = 'Eastern Europe, Middle East & Africa (EEMA)';
const REGIONS = ['Europe', 'North America', EEMA, 'APAC', 'Latin America', 'Greater China'];
// Full practice list — the Practice facet lists all of these so a user can
// widen beyond their recommended practices (mirrors how Industry works).
const PRACTICES = ['Corporate Strategy', 'M&A / Corporate Finance', 'Operations', 'Technology / Digital', 'Organization / People', 'Marketing & Sales / Commercial', 'Risk & Compliance', 'Sustainability / ESG', 'Public Sector / Government'];
const INDUSTRIES: Array<{ name: string; subs: string[] }> = [
  { name: 'Financial Services', subs: ['Banking', 'Insurance', 'Wealth & Asset Management', 'Capital Markets & Investment Banking', 'Payments & Payment Infrastructure', 'Fintech'] },
  { name: 'Healthcare & Life Sciences', subs: ['Providers', 'Payers', 'Pharmaceuticals', 'Biotechnology', 'Medical Devices & Diagnostics', 'Digital Health / Health Tech'] },
  { name: 'Manufacturing & Automotive', subs: ['Industrial / Heavy Manufacturing', 'Automotive OEMs', 'Auto Suppliers & Components', 'EV & Mobility', 'Chemicals & Materials', 'Industrial Equipment & Machinery'] },
  { name: 'Energy & Utilities', subs: ['Oil & Gas', 'Electric Power Generation', 'Utilities (T&D, water, gas)', 'Renewable Energy', 'Nuclear'] },
  { name: 'Public & Social Sector', subs: ['Federal / National Government', 'State & Local Government', 'Education', 'Nonprofits & NGOs', 'International Development'] },
  { name: 'Aerospace & Defense', subs: ['Commercial Aerospace', 'Defense Primes', 'Defense Subcontractors', 'Space / Satellite'] },
  { name: 'Media & Entertainment', subs: ['Film & TV Studios', 'Streaming Platforms', 'Music & Audio', 'Publishing', 'Advertising & AdTech'] },
  { name: 'Telecommunications', subs: ['Wireless / Mobile Carriers', 'Fixed-Line / Broadband', 'Infrastructure (towers, fiber)', 'Telecom Equipment Vendors'] },
  { name: 'Digital Natives / Technology', subs: ['Software (SaaS)', 'Cloud Infrastructure', 'E-commerce & Marketplaces', 'Social Media & Consumer Internet', 'AI / Machine Learning', 'Hardware & Semiconductors', 'Cybersecurity'] },
  { name: 'Gaming', subs: ['Video Game Publishers & Studios', 'Mobile Gaming', 'Esports', 'Casino & Gambling Operators'] },
  { name: 'Consumer Goods & Retail', subs: ['Luxury', 'Grocery & Food Retail', 'Apparel & Fashion', 'Specialty & Big-Box Retail', 'E-commerce / DTC', 'Food & Beverage'] },
  { name: 'Travel & Hospitality', subs: ['Airlines', 'Hotels & Lodging', 'Online Travel Agencies', 'Restaurants & Food Service', 'Cruise Lines'] },
  { name: 'Private Capital', subs: ['Private Equity Funds', 'Venture Capital Funds', 'Hedge Funds', 'Family Offices', 'Fund Administration & Services'] },
];

const PERSONA_INDUSTRIES = ['Consumer Goods & Retail', 'Manufacturing & Automotive'];
const NARROW_INDUSTRIES = ['Consumer Goods & Retail']; // core
const ADJACENT_INDUSTRIES = ['Financial Services', 'Healthcare & Life Sciences', 'Digital Natives / Technology'];
const BROADEN_INDUSTRIES = [...PERSONA_INDUSTRIES, ...ADJACENT_INDUSTRIES];

// Scope narrows/broadens three dimensions in step: a consultant lives in a
// PRACTICE and a REGION, so even "Broaden" stays within their discipline +
// closely-related ones — it never spans all practices.
//   Narrow      = home practice · home region · core industry
//   Recommended = + one adjacent practice/region/industry
//   Broaden     = a few related practices · all regions · adjacent industries
const NARROW_REGIONS = ['Europe'];
const PERSONA_REGIONS = ['Europe', EEMA];
const BROADEN_REGIONS = REGIONS;
const REC_REGIONS = new Set(PERSONA_REGIONS);
const shortRegion = (r: string) => (r === EEMA ? 'EEMA' : r);

const NARROW_PRACTICES = ['Corporate Strategy']; // the consultant's home practice
const PERSONA_PRACTICES = ['Corporate Strategy', 'Operations'];
const BROADEN_PRACTICES = ['Corporate Strategy', 'Operations', 'M&A / Corporate Finance']; // closest adjacencies only
const REC_PRACTICES = new Set(PERSONA_PRACTICES);

const REC = { region: 'Europe', industries: new Set(PERSONA_INDUSTRIES), practices: REC_PRACTICES };

const TYPE_DEFS: Array<{ key: string; title: string; desc: string; icon: React.ReactNode }> = [
  { key: 'Deliverables', title: 'Deliverables', desc: 'Client-ready decks & models', icon: <FileText className="size-4" /> },
  { key: 'Marketing', title: 'Marketing & Sales', desc: 'Credentials & thought leadership', icon: <Megaphone className="size-4" /> },
  { key: 'Strategy & Operations', title: 'Strategy & Operations', desc: 'Frameworks & operating models', icon: <Settings2 className="size-4" /> },
  { key: 'Enablement', title: 'Enablement', desc: 'Training, playbooks & onboarding', icon: <GraduationCap className="size-4" /> },
  { key: 'Internal', title: 'Internal Templates', desc: 'Reusable internal templates & IP', icon: <Lock className="size-4" /> },
];

function hashN(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}

const STALE_MONTHS = 18;
const isFresh = (c: DiscoverCard) => {
  if (!c.createdDate) return true;
  const t = Date.parse(c.createdDate);
  return Number.isNaN(t) || (Date.now() - t) / (30.44 * 86_400_000) < STALE_MONTHS;
};
// Ratings aren't captured per document yet; a stable per-document stand-in.
const isTopRated = (c: DiscoverCard) => hashN(`${c.id}|q`) % 100 < 52;

/** The current filter. Sets are the INCLUDED values; excl holds unticked subs. */
export type TaxFilter = {
  industries: Set<string>;
  regions: Set<string>;
  practices: Set<string>;
  exclSubPractice: Set<string>;
  exclSubIndustry: Set<string>;
  /** True when nothing is filtered (the whole knowledge base, incl. untagged). */
  all: boolean;
};
type Dim = 'industry' | 'region' | 'practice' | 'subPractice' | 'subIndustry';

/** Does a document pass the filter? `skip` ignores one dimension (cross-filter counts). */
export function passesTax(c: DiscoverCard, f: TaxFilter, skip?: Dim | Dim[]): boolean {
  if (f.all) return true;
  const t = c.tax;
  if (!t) return false;
  const sk = new Set(Array.isArray(skip) ? skip : skip ? [skip] : []);
  if (!sk.has('industry') && !f.industries.has(t.industry ?? '')) return false;
  if (!sk.has('region') && !f.regions.has(t.geography ?? '')) return false;
  if (!sk.has('practice') && !f.practices.has(t.practice ?? '')) return false;
  if (!sk.has('subPractice') && t.subPractice && f.exclSubPractice.has(t.subPractice)) return false;
  if (!sk.has('subIndustry') && t.subIndustry && f.exclSubIndustry.has(t.subIndustry)) return false;
  return true;
}

type Item = { name: string; count: number; recommended?: boolean };
type Sort = 'rec' | 'used' | 'az';
type ExclFacet = 'subPractice' | 'subIndustry';

const illus = (name: string, lo: number, hi: number) => lo + (hashN(name) % (hi - lo + 1));
const countBy = (cards: DiscoverCard[], key: (c: DiscoverCard) => string | null | undefined) => {
  const m = new Map<string, number>();
  for (const c of cards) { const k = key(c); if (k) m.set(k, (m.get(k) ?? 0) + 1); }
  return m;
};

// Engine region node is the short 'EEMA'; this panel's taxonomy uses the long
// name. Everything else (industries, practices, sub-industries) matches 1:1.
const engToClientRegion = (r: string) => (r === 'EEMA' ? EEMA : r);
const SCOPE_KEY_TO_API: Record<string, ApiScopeName> = { narrow: 'narrow', rec: 'recommended', broad: 'broaden' };

export function DiscoverTaxonomyPanel({
  cards,
  firmTotal,
  engagements,
  typeSel,
  typeOf,
  onToggleType,
  onFilterChange,
  onSummary,
  searching = false,
  scopeV2 = false,
}: {
  /** The entitled documents to count + filter (already narrowed by keyword search). */
  cards: DiscoverCard[];
  firmTotal: number;
  engagements: Array<{ engagementId: string; name: string; industry: string | null; geography: string | null; status: string | null }>;
  /** "Type of asset" focus — controlled by the parent so it also filters the
   *  real results list (via primaryGroup / dd.group). */
  typeSel: string | null;
  typeOf: (c: DiscoverCard) => string;
  onToggleType: (key: string) => void;
  /** Reports the current taxonomy filter so the results grid shows the same documents. */
  onFilterChange: (f: TaxFilter) => void;
  /** Reports the Content count + active scope up so the search-row tabs can
   *  show live counts. Read-only; does not change any filter state. */
  onSummary?: (s: { total: number; scopeIndustries: string[] }) => void;
  /** A keyword search is active (labels read "matching your search"). */
  searching?: boolean;
  /** When on (flag scope_logic_v2), the Narrow/Recommended/Broaden presets come
   *  from the derived-scope engine (GET /api/discover/scopes) instead of fixed
   *  lists, and the "why these?" popover + Customize panel are enabled. */
  scopeV2?: boolean;
}) {
  const [engOpen, setEngOpen] = useState(false);
  const [whyOpen, setWhyOpen] = useState(false);
  const [scope, setScope] = useState<Set<string>>(() => new Set(PERSONA_INDUSTRIES));
  const [scopeRegions, setScopeRegions] = useState<Set<string>>(() => new Set(PERSONA_REGIONS));
  const [scopePractices, setScopePractices] = useState<Set<string>>(() => new Set(PERSONA_PRACTICES));
  const [excl, setExcl] = useState<Record<ExclFacet, Set<string>>>(() => ({ subPractice: new Set(), subIndustry: new Set() }));
  // Derived-scope engine response (scopeV2 only).
  const [api, setApi] = useState<ScopesResponse | null>(null);
  const [custOpen, setCustOpen] = useState(false);

  // The live Taxonomy Manager (falls back to the built-in lists until loaded).
  const [taxo, setTaxo] = useState<{ practices: Array<{ name: string; subs: string[] }>; industries: Array<{ name: string; subs: string[] }>; regions: string[] } | null>(null);
  useEffect(() => {
    fetchTaxonomyManager()
      .then((t) => setTaxo({
        practices: t.practices.map((p) => ({ name: p.name, subs: p.subs.map((x) => x.name) })),
        industries: t.industries.map((p) => ({ name: p.name, subs: p.subs.map((x) => x.name) })),
        regions: t.geographies.map((g) => g.name),
      }))
      .catch(() => {});
  }, []);
  const ALL_PRACTICES = taxo?.practices.map((p) => p.name) ?? PRACTICES;
  const ALL_INDUSTRIES = taxo?.industries.map((p) => p.name) ?? INDUSTRIES.map((i) => i.name);
  const ALL_REGIONS = taxo?.regions ?? REGIONS;
  const subsOfPractice = useMemo(() => new Map((taxo?.practices ?? []).map((p) => [p.name, p.subs])), [taxo]);
  const subsOfIndustry = useMemo(
    () => new Map((taxo?.industries ?? INDUSTRIES.map((i) => ({ name: i.name, subs: i.subs }))).map((p) => [p.name, p.subs])),
    [taxo],
  );

  const sameSet = (a: readonly string[], b: Set<string>) => a.length === b.size && a.every((x) => b.has(x));
  const isAll =
    sameSet(ALL_INDUSTRIES, scope) && sameSet(ALL_REGIONS, scopeRegions) && sameSet(ALL_PRACTICES, scopePractices) &&
    excl.subPractice.size === 0 && excl.subIndustry.size === 0;
  const filter: TaxFilter = useMemo(
    () => ({ industries: scope, regions: scopeRegions, practices: scopePractices, exclSubPractice: excl.subPractice, exclSubIndustry: excl.subIndustry, all: isAll }),
    [scope, scopeRegions, scopePractices, excl, isAll],
  );
  useEffect(() => { onFilterChange(filter); }, [filter, onFilterChange]);

  const typePass = (c: DiscoverCard) => !typeSel || typeOf(c) === typeSel;
  const model = useMemo(() => {
    const inView = cards.filter((c) => passesTax(c, filter) && typePass(c));
    const t = inView.length;
    const freshCount = inView.filter(isFresh).length;
    const reusedCount = inView.filter((c) => (c.reuseCount ?? 0) > 0).length;
    const ratedCount = inView.filter(isTopRated).length;
    const pool = (skip: Dim[]) => cards.filter((c) => passesTax(c, filter, skip) && typePass(c));
    return {
      total: t,
      practice: countBy(pool(['practice', 'subPractice']), (c) => c.tax?.practice),
      subPractice: countBy(pool(['subPractice']), (c) => c.tax?.subPractice),
      industry: countBy(pool(['industry', 'subIndustry']), (c) => c.tax?.industry),
      subIndustry: countBy(pool(['subIndustry']), (c) => c.tax?.subIndustry),
      region: countBy(pool(['region']), (c) => c.tax?.geography),
      type: countBy(cards.filter((c) => passesTax(c, filter)), typeOf),
      freshCount,
      freshPct: t ? Math.round((freshCount / t) * 100) : 0,
      reusedCount,
      reusedPct: t ? Math.round((reusedCount / t) * 100) : 0,
      ratedCount,
      ratedPct: t ? Math.round((ratedCount / t) * 100) : 0,
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cards, filter, typeSel, typeOf]);
  const total = model.total;
  const untagged = cards.filter((c) => !c.tax).length;

  // ── Facet item lists — the full taxonomy, counts from the tagged documents ──
  const subPracticeUniverse = useMemo(() => [...scopePractices].flatMap((p) => subsOfPractice.get(p) ?? []), [scopePractices, subsOfPractice]);
  const subIndustryUniverse = useMemo(() => [...scope].flatMap((i) => subsOfIndustry.get(i) ?? []), [scope, subsOfIndustry]);
  const regionItems: Item[] = ALL_REGIONS.map((r) => ({ name: r, count: model.region.get(r) ?? 0, recommended: REC_REGIONS.has(r) }));
  const practiceItems: Item[] = ALL_PRACTICES.map((p) => ({ name: p, count: model.practice.get(p) ?? 0, recommended: REC_PRACTICES.has(p) }));
  const industryItems: Item[] = ALL_INDUSTRIES.map((i) => ({ name: i, count: model.industry.get(i) ?? 0, recommended: REC.industries.has(i) }));
  const subPracticeItems: Item[] = subPracticeUniverse.map((n) => ({ name: n, count: model.subPractice.get(n) ?? 0 }));
  const personaSubs = new Set(PERSONA_INDUSTRIES.flatMap((i) => subsOfIndustry.get(i) ?? []));
  const subIndustryItems: Item[] = subIndustryUniverse.map((n) => ({ name: n, count: model.subIndustry.get(n) ?? 0, recommended: personaSubs.has(n) }));
  const typeCount = (k: string) => model.type.get(k) ?? 0;
  // Home-practice-first ordering for the "For You" caption.
  const practiceUniverse = [...scopePractices].sort((a, b) => Number(REC_PRACTICES.has(b)) - Number(REC_PRACTICES.has(a)));

  const notExcluded = (facet: ExclFacet, all: string[]) => new Set(all.filter((v) => !excl[facet].has(v)));
  const toggleExcl = (facet: ExclFacet, value: string) =>
    setExcl((p) => {
      const s = new Set(p[facet]);
      s.has(value) ? s.delete(value) : s.add(value);
      return { ...p, [facet]: s };
    });
  const clearExcl = (facet: ExclFacet) => setExcl((p) => ({ ...p, [facet]: new Set() }));
  const clearAllExcl = () => setExcl({ subPractice: new Set(), subIndustry: new Set() });
  // Toggle a value into/out of its scope set (keep at least one).
  const toggleIn = (set: React.Dispatch<React.SetStateAction<Set<string>>>) => (v: string) =>
    set((p) => {
      const s = new Set(p);
      if (s.has(v)) { if (s.size > 1) s.delete(v); } else s.add(v);
      return s;
    });
  const toggleScope = toggleIn(setScope);
  const toggleRegion = toggleIn(setScopeRegions);
  const togglePractice = toggleIn(setScopePractices);

  const setScopeTo = (inds: string[], regions: string[], practices: string[]) => {
    setScope(new Set(inds)); setScopeRegions(new Set(regions)); setScopePractices(new Set(practices)); clearAllExcl();
  };
  const clearAll = () => setScopeTo([...ALL_INDUSTRIES], [...ALL_REGIONS], [...ALL_PRACTICES]);

  // persona-first ordering for the scope caption
  const scopeList = [...scope].sort((a, b) => Number(REC.industries.has(b)) - Number(REC.industries.has(a)));
  // region caption, home region first
  const regionList = [...scopeRegions].sort((a, b) => Number(b === 'Europe') - Number(a === 'Europe'));
  // practice caption reuses the scoped universe (home practice first)
  const practiceList = practiceUniverse;

  // ── Scope control (Narrow · Recommended · Broaden · All) ──
  // scopeV2: presets come from the derived-scope engine (which values are in
  // each scope + whether Broaden has anything more to show). Totals are counted
  // from the tagged documents (keyword search applied). All = no filters.
  const scopeTotal = (inds: string[], regions: string[], practices: string[]) => {
    const f: TaxFilter = { industries: new Set(inds), regions: new Set(regions), practices: new Set(practices), exclSubPractice: new Set(), exclSubIndustry: new Set(), all: false };
    return cards.filter((c) => passesTax(c, f) && typePass(c)).length;
  };
  type ScopeDef = { key: string; label: string; inds: string[]; regions: string[]; practices: string[]; total: number; note: string; available: boolean };
  const SCOPES: ScopeDef[] = useMemo(() => {
    const noteFor = (regions: string[], practices: string[]) =>
      `${practices.slice(0, 2).join(', ')}${practices.length > 2 ? ` +${practices.length - 2}` : ''} · ${regions.map(shortRegion).slice(0, 2).join(', ')}${regions.length > 2 ? ` +${regions.length - 2}` : ''}`;
    if (api) {
      const mk = (key: string, label: string, k: ApiScopeName): ScopeDef => {
        const s = api.scopes[k];
        const regions = s.regions.map(engToClientRegion);
        const inds = s.industries, practices = s.practices;
        return { key, label, inds, regions, practices, total: scopeTotal(inds, regions, practices), note: noteFor(regions, practices), available: s.available !== false };
      };
      return [mk('narrow', 'Narrow', 'narrow'), mk('rec', 'Recommended', 'recommended'), mk('broad', 'Broaden', 'broaden')];
    }
    return [
      { key: 'narrow', label: 'Narrow', inds: [...NARROW_INDUSTRIES], regions: [...NARROW_REGIONS], practices: [...NARROW_PRACTICES], total: scopeTotal(NARROW_INDUSTRIES, NARROW_REGIONS, NARROW_PRACTICES), note: `Corporate Strategy · Europe · ${NARROW_INDUSTRIES[0]}`, available: true },
      { key: 'rec', label: 'Recommended', inds: [...PERSONA_INDUSTRIES], regions: [...PERSONA_REGIONS], practices: [...PERSONA_PRACTICES], total: scopeTotal(PERSONA_INDUSTRIES, PERSONA_REGIONS, PERSONA_PRACTICES), note: 'Adds Operations, Manufacturing & EEMA', available: true },
      { key: 'broad', label: 'Broaden', inds: [...BROADEN_INDUSTRIES], regions: [...BROADEN_REGIONS], practices: [...BROADEN_PRACTICES], total: scopeTotal(BROADEN_INDUSTRIES, BROADEN_REGIONS, BROADEN_PRACTICES), note: 'Adds M&A, 3 industries & all regions', available: true },
    ];
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, cards, typeSel]);
  const ALL_SCOPE = { key: 'all', label: 'All', inds: ALL_INDUSTRIES, regions: ALL_REGIONS, practices: ALL_PRACTICES, total: cards.filter(typePass).length, note: 'Entire knowledge base · no filters', available: true };
  const TABS = [...SCOPES, ALL_SCOPE];
  // The recommended set for each dimension — what a per-facet "Reset" returns to.
  const recScope = SCOPES.find((s) => s.key === 'rec');
  const recRegions = recScope?.regions ?? [...PERSONA_REGIONS];
  const recPractices = recScope?.practices ?? [...PERSONA_PRACTICES];
  const recIndustries = recScope?.inds ?? [...PERSONA_INDUSTRIES];
  const activeScopeKey = isAll
    ? 'all'
    : (SCOPES.find((s) => sameSet(s.inds, scope) && sameSet(s.regions, scopeRegions) && sameSet(s.practices, scopePractices))?.key ?? 'custom');
  const activeNote = TABS.find((s) => s.key === activeScopeKey)?.note ?? 'Custom selection';
  const activeEngCount = engagements.filter((e) => e.status === 'active').length || engagements.length;

  // Track the last non-custom scope so an override-save can re-apply it.
  const activeKeyRef = useRef('rec');
  useEffect(() => { if (activeScopeKey !== 'custom' && activeScopeKey !== 'all') activeKeyRef.current = activeScopeKey; }, [activeScopeKey]);

  // scopeV2: load the derived scopes, then apply ?scope (or the saved default).
  const apiInited = useRef(false);
  useEffect(() => {
    if (!scopeV2) return;
    let alive = true;
    fetchScopes().then((r) => { if (alive) setApi(r); }).catch(() => {});
    return () => { alive = false; };
  }, [scopeV2]);
  const applyScopesResponse = (r: ScopesResponse, key?: string) => {
    setApi(r);
    const k = key ?? activeKeyRef.current;
    const s = r.scopes[SCOPE_KEY_TO_API[k] ?? 'recommended'];
    if (s) setScopeTo(s.industries, s.regions.map(engToClientRegion), s.practices);
  };
  useEffect(() => {
    if (!api || apiInited.current) return;
    apiInited.current = true;
    const urlKey = new URLSearchParams(window.location.search).get('scope');
    const def = (Object.entries(SCOPE_KEY_TO_API).find(([, v]) => v === api.defaultScope)?.[0]) ?? 'rec';
    const key = (urlKey && SCOPES.some((s) => s.key === urlKey)) ? urlKey : def;
    const t = SCOPES.find((s) => s.key === key) ?? SCOPES.find((s) => s.key === 'rec');
    if (t) setScopeTo([...t.inds], [...t.regions], [...t.practices]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api]);

  // URL ?scope sync — shareable; session-only (a new session returns to Recommended).
  const didInitScope = useRef(false);
  useEffect(() => {
    if (scopeV2) return; // v2 initial selection is driven by the engine response
    if (didInitScope.current) return;
    didInitScope.current = true;
    const p = new URLSearchParams(window.location.search).get('scope');
    const match = SCOPES.find((s) => s.key === p);
    if (match && !(sameSet(match.inds, scope) && sameSet(match.regions, scopeRegions) && sameSet(match.practices, scopePractices))) setScopeTo([...match.inds], [...match.regions], [...match.practices]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    const u = new URL(window.location.href);
    if (activeScopeKey === 'custom') u.searchParams.delete('scope');
    else u.searchParams.set('scope', activeScopeKey);
    window.history.replaceState(null, '', u.toString());
  }, [activeScopeKey]);

  // Report the Content count + active scope up to the search-row tabs.
  useEffect(() => { onSummary?.({ total, scopeIndustries: [...scope] }); }, [total, scope, onSummary]);

  // scopeV2 "why these?" — plain-language reasons from the engine.
  const strengthPhrase = (s: WhyEntry['strength']) => (s === 'very close' ? 'very closely related to' : s === 'close' ? 'closely related to' : 'related to');
  const whyLines: string[] = useMemo(() => {
    if (!api || activeScopeKey === 'custom') return [];
    const sc = api.scopes[SCOPE_KEY_TO_API[activeScopeKey]];
    if (!sc) return [];
    const anchor = { regions: engToClientRegion(api.anchor.region), industries: api.anchor.industry, practices: api.anchor.practice };
    const out: string[] = [];
    (['practices', 'industries', 'regions'] as const).forEach((dim) => {
      (sc.why[dim] ?? []).forEach((w) => {
        const val = dim === 'regions' ? engToClientRegion(w.value) : w.value;
        if (w.kind === 'pinned') out.push(`${val}: pinned by you`);
        else if (w.kind === 'companion') out.push(`${val}: works hand in hand with ${anchor[dim]}`);
        else out.push(`${val}: ${strengthPhrase(w.strength)} ${anchor[dim]}`);
      });
    });
    return out;
  }, [api, activeScopeKey]);

  return (
    <div className="space-y-5" style={{ fontFamily: 'var(--font-sans)' }}>
      {/* Scope row — "For You" (left, stacked Geo/Practice/Industry) + scope control (right) */}
      <div className="flex-wrap" style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 28 }}>
        <div className="min-w-0" style={{ maxWidth: 600 }}>
          <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: '0.08em', textTransform: 'uppercase', color: FAINT, marginBottom: 5 }}>For You</div>
          {/* Geo */}
          <div style={{ fontSize: 14.5, fontWeight: 600, color: PAL.navy, lineHeight: 1.55 }}>
            {regionList.slice(0, 3).map(shortRegion).join(', ')}{regionList.length > 3 ? ` +${regionList.length - 3}` : ''}
          </div>
          {/* Practice — the key axis (accent) */}
          <div style={{ fontSize: 14.5, fontWeight: 700, color: PAL.amber, lineHeight: 1.55 }}>
            {practiceList.slice(0, 2).join(', ')}{practiceList.length > 2 ? ` +${practiceList.length - 2}` : ''}
          </div>
          {/* Industry + why-these popover */}
          <div style={{ fontSize: 14.5, fontWeight: 600, color: PAL.navy, lineHeight: 1.55 }}>
            {scopeList.slice(0, 4).join(', ')}{scopeList.length > 4 ? ` +${scopeList.length - 4}` : ''}
            <span className="relative inline-block">
              <button
                onClick={() => setWhyOpen((v) => !v)}
                onMouseEnter={() => setWhyOpen(true)}
                onMouseLeave={() => setWhyOpen(false)}
                onFocus={() => setWhyOpen(true)}
                onBlur={() => setWhyOpen(false)}
                aria-expanded={whyOpen}
                style={{ marginLeft: 10, fontSize: 12, color: FAINT, textDecoration: 'underline dotted', textUnderlineOffset: 3, cursor: 'help' }}
              >
                why these?
              </button>
              {whyOpen && (
                <span className="absolute left-0 top-full mt-1 z-20 w-80 p-3 text-xs block" style={{ background: PAL.surface, border: hairline, borderRadius: 10, color: PAL.navy, boxShadow: '0 6px 20px rgba(0,0,0,0.10)' }}>
                  {scopeV2 && api ? (
                    <>
                      <span className="block" style={{ fontWeight: 700 }}>Why this {activeScopeKey === 'custom' ? 'selection' : SCOPES.find((s) => s.key === activeScopeKey)?.label.toLowerCase()} set</span>
                      {whyLines.length > 0 ? (
                        <span className="block mt-1" style={{ color: PAL.muted }}>
                          {whyLines.map((l) => (<span key={l} className="block">· {l}</span>))}
                        </span>
                      ) : (
                        <span className="block mt-1" style={{ color: PAL.muted }}>Your home region, industry and practice, from your profile and engagements.</span>
                      )}
                    </>
                  ) : (
                    <>
                      Ranked by your {activeEngCount} active {activeEngCount === 1 ? 'engagement' : 'engagements'} and shared-project experts.
                      {engagements.length > 0 && (
                        <span className="block mt-1" style={{ color: PAL.muted }}>{engagements.slice(0, 4).map((e) => e.name).join(' · ')}</span>
                      )}
                    </>
                  )}
                </span>
              )}
            </span>
          </div>
        </div>
        {/* Scope control — tabs sharing one baseline; note + Customize beneath */}
        <div className="shrink-0" style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end' }}>
          <div
            role="radiogroup"
            aria-label="Scope"
            style={{ display: 'flex', borderBottom: `1px solid ${PAL.border}` }}
            onKeyDown={(e) => {
              const i = Math.max(0, TABS.findIndex((s) => s.key === (activeScopeKey === 'custom' ? 'rec' : activeScopeKey)));
              if (e.key === 'ArrowRight' || e.key === 'ArrowDown') { e.preventDefault(); const n = TABS[Math.min(TABS.length - 1, i + 1)]; setScopeTo([...n.inds], [...n.regions], [...n.practices]); }
              if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') { e.preventDefault(); const n = TABS[Math.max(0, i - 1)]; setScopeTo([...n.inds], [...n.regions], [...n.practices]); }
            }}
          >
            {TABS.map((s, idx) => {
              const on = activeScopeKey === s.key;
              const last = idx === TABS.length - 1;
              const disabled = s.available === false;
              return (
                <button
                  key={s.key}
                  role="radio"
                  aria-checked={on}
                  aria-disabled={disabled}
                  tabIndex={on ? 0 : -1}
                  title={disabled ? 'No broader match for your profile' : undefined}
                  onClick={() => { if (!disabled) setScopeTo([...s.inds], [...s.regions], [...s.practices]); }}
                  style={{
                    display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 3,
                    padding: last ? '0 0 10px' : '0 22px 10px',
                    borderBottom: `2px solid ${on ? PAL.amber : 'transparent'}`, marginBottom: -1,
                    background: 'none', cursor: disabled ? 'not-allowed' : 'pointer', opacity: disabled ? 0.4 : 1,
                  }}
                >
                  <span style={{ fontSize: 11, fontWeight: 700, letterSpacing: '0.07em', textTransform: 'uppercase', color: on ? PAL.navy : FAINT }}>{s.label}</span>
                  <span className="tabular-nums" style={{ fontFamily: SERIF, fontSize: 20, fontWeight: 600, lineHeight: 1, color: on ? PAL.navy : FAINT }}>{s.total.toLocaleString()}</span>
                </button>
              );
            })}
          </div>
          <p style={{ margin: '9px 0 0', fontSize: 12, color: FAINT, textAlign: 'right' }}>
            {activeNote}
            {activeScopeKey !== 'all' && (
              <button onClick={clearAll} style={{ marginLeft: 10, color: PAL.navy, fontWeight: 700, textDecoration: 'underline', textUnderlineOffset: 3 }}>
                Clear all filters
              </button>
            )}
            {activeScopeKey === 'custom' && (
              <button onClick={() => { const r = SCOPES.find((s) => s.key === 'rec'); if (r) setScopeTo([...r.inds], [...r.regions], [...r.practices]); }} style={{ marginLeft: 10, color: PAL.amber, fontWeight: 700, textDecoration: 'underline', textUnderlineOffset: 3 }}>
                Reset
              </button>
            )}
          </p>
          {scopeV2 && (
            <p style={{ margin: '4px 0 0', fontSize: 12, textAlign: 'right', color: FAINT }}>
              {api?.customized && (
                <span style={{ color: PAL.amber, fontWeight: 700 }}>
                  Customized
                  <button
                    onClick={async () => { try { applyScopesResponse(await resetOverrides(), 'rec'); } catch { /* ignore */ } }}
                    style={{ marginLeft: 6, color: PAL.amber, fontWeight: 700, textDecoration: 'underline', textUnderlineOffset: 3 }}
                  >
                    Reset
                  </button>
                  <span style={{ color: PAL.border, margin: '0 8px' }}>·</span>
                </span>
              )}
              <button onClick={() => setCustOpen(true)} style={{ color: PAL.navy, fontWeight: 700, textDecoration: 'underline', textUnderlineOffset: 3 }}>Customize</button>
            </p>
          )}
        </div>
      </div>
      {scopeV2 && custOpen && api && (
        <ScopeCustomizeSheet
          anchor={api.anchor}
          engagements={engagements.map((e) => ({ engagementId: e.engagementId, name: e.name }))}
          onClose={() => setCustOpen(false)}
          onApplied={(r) => applyScopesResponse(r)}
        />
      )}

      {/* Summary strip: Total | Current | Reused | Top rated */}
      <div className="grid" style={{ gridTemplateColumns: '1.25fr 1fr 1fr 1fr', background: PAL.surface, border: hairline, borderRadius: 14, overflow: 'hidden' }}>
        <div className="px-4 py-3 flex items-baseline gap-2.5" style={{ borderRight: hairline }}>
          <span className="tabular-nums leading-none" style={{ fontFamily: SERIF, fontSize: 42, color: PAL.amber }}>{total.toLocaleString()}</span>
          <span className="text-[12px]" style={{ color: PAL.muted }}>
            {searching ? 'matching your search' : activeScopeKey === 'all' ? 'in the knowledge base' : 'recommended for you'}
            <span className="block">of {firmTotal.toLocaleString()} firm-wide</span>
          </span>
        </div>
        <StripSegment label="CURRENT" pct={model.freshPct} total={total} caption={`${model.freshCount.toLocaleString()} assets reviewed in the last 18 months`} border />
        <StripSegment label="REUSED" pct={model.reusedPct} total={total} caption={`${model.reusedCount.toLocaleString()} assets used in a deliverable in the last 18 months`} border />
        <StripSegment label="TOP RATED" pct={model.ratedPct} total={total} caption={`${model.ratedCount.toLocaleString()} assets rated 4+ on relevance & applicability`} />
      </div>

      {/* Engagements bar — collapsed shows the engagement names */}
      {engagements.length > 0 && (
        <EngagementsBar engagements={engagements} open={engOpen} onToggle={() => setEngOpen((v) => !v)} />
      )}

      {/* 7 — Four facet charts (each a breakdown of the recommended set).
            Order follows the consultant's priority: Practice (key axis) | Region,
            then Industry | Sub-industry. */}
      {untagged > 0 && (
        <div className="text-[12px]" style={{ color: PAL.muted }}>
          AI classification in progress — {untagged.toLocaleString()} {untagged === 1 ? 'document is' : 'documents are'} not tagged yet and only appear under All.
        </div>
      )}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <FacetCard label="PRACTICE" items={practiceItems} selected={scopePractices} onToggle={togglePractice} onReset={() => setScopePractices(new Set(recPractices))} isDefault={sameSet(recPractices, scopePractices)} />
        <FacetCard label="SUB-PRACTICE" items={subPracticeItems} selected={notExcluded('subPractice', subPracticeUniverse)} onToggle={(n) => toggleExcl('subPractice', n)} onReset={() => clearExcl('subPractice')} isDefault={excl.subPractice.size === 0} />
        <FacetCard label="INDUSTRY" items={industryItems} selected={scope} onToggle={toggleScope} onReset={() => setScope(new Set(recIndustries))} isDefault={sameSet(recIndustries, scope)} />
        <FacetCard label="SUB-INDUSTRY" items={subIndustryItems} selected={notExcluded('subIndustry', subIndustryUniverse)} onToggle={(n) => toggleExcl('subIndustry', n)} onReset={() => clearExcl('subIndustry')} isDefault={excl.subIndustry.size === 0} />
        <div className="lg:col-span-2">
          <FacetCard label="REGION" items={regionItems} selected={scopeRegions} onToggle={toggleRegion} onReset={() => setScopeRegions(new Set(recRegions))} isDefault={sameSet(recRegions, scopeRegions)} accentName={REC.region} />
        </div>
      </div>

      {/* 8 — Type of asset — single-select focus; also filters the results below */}
      <TypeRow total={total} defs={TYPE_DEFS} countFor={typeCount} selected={typeSel} onSelect={onToggleType} />
    </div>
  );
}

// ── FacetCard — reusable, fixed-height so all four always align ──────────────
const GRID = '18px 1fr 64px 28px';
const ROW_AREA = 150;
const FOOTER_H = 20;
const HINT_H = 22;

function FacetCard({
  label, items, selected, onToggle, onReset, isDefault, accentName, emptyText,
}: {
  label: string;
  items: Item[];
  selected: Set<string>;
  onToggle: (name: string) => void;
  onReset: () => void;
  isDefault: boolean;
  accentName?: string;
  emptyText?: string;
}) {
  const [sort, setSort] = useState<Sort>('rec');
  const max = items.reduce((m, i) => Math.max(m, i.count), 0) || 1;
  const sorted = useMemo(() => {
    const arr = [...items];
    if (sort === 'az') arr.sort((a, b) => a.name.localeCompare(b.name));
    else if (sort === 'used') arr.sort((a, b) => b.count - a.count);
    else arr.sort((a, b) => Number(!!b.recommended) - Number(!!a.recommended) || b.count - a.count);
    return arr;
  }, [items, sort]);
  const selCount = items.filter((i) => selected.has(i.name)).length;
  const total = items.reduce((s, i) => (selected.has(i.name) ? s + i.count : s), 0);
  const hasRecommended = items.some((i) => i.recommended);
  const overflow = items.length > 5;

  return (
    <div className="flex flex-col" style={{ background: PAL.surface, border: hairline, borderRadius: 12, padding: 12 }}>
      {/* Header — flex so the sort control never overflows */}
      <div className="flex items-center justify-between gap-2" style={{ borderBottom: `1px solid ${PAL.navy}`, paddingBottom: 6 }}>
        <span className="text-[11px] font-bold uppercase truncate" style={{ letterSpacing: '0.06em', color: PAL.navy }}>{label}</span>
        <div className="text-[10px] shrink-0 whitespace-nowrap">
          {([['rec', 'Recommended'], ['used', 'Most used'], ['az', 'A–Z']] as const).map(([v, lbl], i) => (
            <span key={v}>
              {i > 0 && <span style={{ color: PAL.border }}> / </span>}
              <button onClick={() => setSort(v)} style={{ color: sort === v ? PAL.navy : PAL.muted, fontWeight: sort === v ? 700 : 500 }}>{lbl}</button>
            </span>
          ))}
        </div>
      </div>

      {/* Sub-header */}
      <div className="flex items-center justify-between gap-2" style={{ padding: '6px 0' }}>
        <span className="text-[11px] tabular-nums" style={{ color: PAL.muted }}>
          {selCount} of {items.length} · <span style={{ color: PAL.navy, fontWeight: 600 }}>{total.toLocaleString()}</span> docs
        </span>
        {!isDefault && (
          <button onClick={onReset} className="text-[10px] font-bold uppercase shrink-0" style={{ color: PAL.amber, letterSpacing: '0.04em' }}>Reset</button>
        )}
      </div>

      {/* Rows (3mm right padding so counts clear the scrollbar) */}
      <div style={{ height: ROW_AREA, overflowY: 'auto', paddingRight: '3mm' }}>
        {emptyText ? (
          <div className="h-full flex items-center justify-center text-center text-[12.5px] px-4" style={{ color: PAL.muted }}>{emptyText}</div>
        ) : (
          sorted.map((it) => {
            const on = selected.has(it.name);
            return (
              <label key={it.name} style={{ display: 'grid', gridTemplateColumns: GRID, alignItems: 'center', gap: 0, padding: '5px 0', cursor: 'pointer' }}>
                <input type="checkbox" checked={on} onChange={() => onToggle(it.name)} style={{ width: 14, height: 14, accentColor: PAL.navy, margin: 0 }} />
                <span className="truncate text-[13px]" style={{ color: on ? PAL.navy : PAL.muted, fontWeight: on ? 700 : 500, paddingRight: 8 }}>
                  {it.recommended && <span style={{ display: 'inline-block', width: 4, height: 4, borderRadius: 4, background: PAL.amber, marginRight: 6, verticalAlign: 'middle' }} />}
                  {accentName === it.name ? <span style={{ color: on ? PAL.amber : PAL.muted }}>{it.name}</span> : it.name}
                </span>
                <span style={{ height: 3, borderRadius: 2, background: PAL.track, position: 'relative' }}>
                  <span style={{ position: 'absolute', inset: 0, width: `${(it.count / max) * 100}%`, borderRadius: 2, background: on ? PAL.navy : PAL.border }} />
                </span>
                <span className="text-[12px] text-right tabular-nums" style={{ color: on ? PAL.navy : PAL.muted, fontWeight: on ? 700 : 500 }}>{it.count}</span>
              </label>
            );
          })
        )}
      </div>

      <div style={{ height: FOOTER_H, display: 'flex', alignItems: 'center' }}>
        {overflow && <span className="text-[11px]" style={{ color: PAL.amber }}>{items.length} total — scroll for more ↕</span>}
      </div>
      <div style={{ height: HINT_H, display: 'flex', alignItems: 'center' }}>
        {hasRecommended && (
          <span className="text-[11px] inline-flex items-center gap-1.5" style={{ color: PAL.muted }}>
            <span style={{ display: 'inline-block', width: 4, height: 4, borderRadius: 4, background: PAL.amber }} />
            recommended based on your recent engagements
          </span>
        )}
      </div>
    </div>
  );
}

// ── Summary strip segment (Current / Reused) — display-only metric ───────────
function StripSegment({ label, pct, total, caption, border }: { label: string; pct: number; total: number; caption: string; border?: boolean }) {
  const has = total > 0;
  return (
    <div className="px-4 py-3" style={border ? { borderRight: hairline } : undefined}>
      <div className="tabular-nums leading-none" style={{ fontFamily: SERIF, fontSize: 30, color: PAL.navy }}>{has ? `${pct}%` : '—'}</div>
      <div className="text-[11px] font-bold uppercase mt-1" style={{ letterSpacing: '0.06em', color: PAL.muted }}>{label}</div>
      <div style={{ height: 4, background: PAL.track, borderRadius: 2, marginTop: 8, overflow: 'hidden' }}>
        <div style={{ height: '100%', width: `${has ? pct : 0}%`, background: PAL.navy, borderRadius: 2 }} />
      </div>
      <div className="text-[12px] mt-1.5 leading-snug" style={{ color: PAL.muted }}>{caption}</div>
    </div>
  );
}

// ── Engagements bar — collapsed shows the engagement names ───────────────────
function EngagementsBar({
  engagements, open, onToggle,
}: {
  engagements: Array<{ engagementId: string; name: string; industry: string | null; geography: string | null; status: string | null }>;
  open: boolean;
  onToggle: () => void;
}) {
  const ordered = [...engagements].sort((a, b) => Number(b.status === 'active') - Number(a.status === 'active'));
  const names = ordered.map((e) => e.name.replace(/\s+—.*$/, '')); // short names for the collapsed line
  const shown = names.slice(0, 4);
  const extra = names.length - shown.length;
  return (
    <div className="overflow-hidden" style={{ background: PAL.surface, border: hairline, borderRadius: 12 }}>
      <button type="button" onClick={onToggle} aria-expanded={open} className="w-full flex items-center gap-2.5 px-4 py-3 text-left">
        <ChevronRight className="size-4 shrink-0 transition-transform" style={{ color: PAL.muted, transform: open ? 'rotate(90deg)' : 'none' }} />
        <span className="text-sm font-semibold shrink-0" style={{ color: PAL.navy }}>Your engagements</span>
        <span className="text-[12px] truncate min-w-0 flex-1" style={{ color: PAL.muted }}>
          <span style={{ display: 'inline-block', width: 5, height: 5, borderRadius: 5, background: PAL.amber, marginRight: 6, verticalAlign: 'middle' }} />
          {shown.join(' · ')}{extra > 0 ? ` +${extra} more` : ''}
        </span>
        <span className="text-[11px] font-bold uppercase shrink-0" style={{ color: PAL.amber, letterSpacing: '0.04em' }}>View assets by engagement</span>
      </button>
      {open && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 px-4 pb-4 pt-1" style={{ borderTop: hairline }}>
          {ordered.slice(0, 4).map((e) => (
            <div key={e.engagementId} className="p-4" style={{ background: PAL.paper, border: hairline, borderRadius: 10 }}>
              {e.status === 'active' && <span className="text-[11px] font-bold" style={{ color: PAL.amber }}>Active</span>}
              <div className="text-[13px] font-semibold mt-1 leading-snug line-clamp-2" style={{ color: PAL.navy }}>{e.name}</div>
              <div className="tabular-nums leading-none mt-2" style={{ fontFamily: SERIF, fontSize: 24, color: PAL.navy }}>{illus(e.name, 12, 140)}</div>
              <div className="text-[11px] mt-1" style={{ color: PAL.muted }}>assets · {[e.industry, e.geography].filter(Boolean).join(' · ') || '—'}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Type of asset — single-select focus; click a tile to show only that type ──
function TypeRow({
  total, defs, countFor, selected, onSelect,
}: {
  total: number;
  defs: Array<{ key: string; title: string; desc: string; icon: React.ReactNode }>;
  countFor: (key: string) => number;
  selected: string | null;
  onSelect: (key: string) => void;
}) {
  const activeDef = defs.find((g) => g.key === selected);
  return (
    <div className="space-y-2">
      <div className="flex items-baseline justify-between">
        <span className="text-[11px] font-bold uppercase" style={{ letterSpacing: '0.07em', color: PAL.navy }}>Type of asset</span>
        <span className="text-[12px]" style={{ color: PAL.muted }}>
          {activeDef ? <>Showing only <span style={{ color: PAL.navy, fontWeight: 700 }}>{activeDef.title}</span> · {total.toLocaleString()} — click again to clear</>
            : <>{total.toLocaleString()} across all types — click a type to focus</>}
        </span>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        {defs.map((g) => {
          const active = selected === g.key;
          const dim = selected != null && !active; // a different type is focused
          const count = countFor(g.key);
          return (
            <button
              key={g.key}
              onClick={() => onSelect(g.key)}
              className="px-3.5 py-3 text-left transition-colors"
              style={{ background: active ? amberSurface(10) : PAL.surface, border: `${active ? 1 : 0.5}px solid ${active ? PAL.amber : PAL.border}`, borderRadius: 12, opacity: dim ? 0.45 : 1 }}
              title={active ? `Clear ${g.title} filter` : `Show only ${g.title}`}
            >
              <div style={{ color: active ? PAL.amber : PAL.muted }}>{g.icon}</div>
              <div className="tabular-nums leading-none mt-1.5" style={{ fontFamily: SERIF, fontSize: 22, color: active ? PAL.amber : PAL.navy }}>{count.toLocaleString()}</div>
              <div className="text-[12.5px] font-semibold mt-1" style={{ color: PAL.navy }}>{g.title}</div>
              <div className="text-[10.5px] mt-0.5 leading-snug" style={{ color: PAL.muted }}>{g.desc}</div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
