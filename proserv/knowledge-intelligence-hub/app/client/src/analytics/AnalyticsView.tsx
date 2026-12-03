/**
 * Discover — the current user's personalized workspace over the firm's cleared,
 * reusable knowledge, classified against the five-facet consulting taxonomy
 * (see taxonomy.ts): practice · industry · region · line_of_service ·
 * engagement_type. Every chart and filter is driven by `classify()`.
 *
 * Layout:
 *   hero → top donuts (Practice · Industry · Region) → Browse by practice →
 *   drill donuts (Sub-practice · Engagement type · Line of service) →
 *   Adjust (multi-select facet filters) → paginated results.
 *   Right rail: expert bar chart, actions, Ask Genie, Organizer.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Bookmark,
  Download,
  Eye,
  Folder as FolderIcon,
  FolderPlus,
  Lock,
  Search,
  Sparkles,
  Users,
  X,
  type LucideIcon,
} from 'lucide-react';
import {
  fetchAccessRequests,
  fetchDefaultRelevance,
  fetchDiscover,
  fetchDiscoverSummary,
  fetchExperts,
  grantAccess,
  requestAccess,
  fetchOrganizer,
  setOrganizerBucket,
  createOrganizerFolder,
  deleteOrganizerFolder,
  type DefaultRelevanceView,
  type ExpertResult,
  type Organizer,
} from '@/lib/returns';
import type { AccessRequestRow, DiscoverCard, DiscoverResult } from '@/shared/types';
import { artefactFor } from '@/shared/artefact';
import { DiscoverTaxonomyPanel } from './DiscoverTaxonomyPanel';
import { useSession } from '@/lib/api';
import { DiscoverPeopleView } from '@/features/discover-people/DiscoverPeopleView';
import { fetchPeopleView, fetchExpertsView } from '@/features/discover-people/api';
import { dataMutated } from '@/lib/events';
import { ChevronHeader } from '@/shell/ChevronHeader';
import { AskChips } from '@/shared/AskChips';
import { DocumentViewer } from '@/shared/DocumentViewer';
import { passesTax, type TaxFilter } from './DiscoverTaxonomyPanel';
import { TierBadge } from '@/shared/badges';
import { PAL, SERIF, hairline, amberWash, rampOpacity } from '@/shared/libraryTheme';
import {
  classify,
  regionLabelForData,
  industryLabelForData,
} from './taxonomy';
import { highlightSegments, matchesAny, queryTerms, scoreCard } from './keywordSearch';

const ASK_QUESTIONS = [
  'What are the most reused assets available to reuse across the firm?',
  'How many cleared, reusable assets are there per practice?',
  'Where is the firm thin on reusable content by practice and industry?',
];

// Donut cross-filters (client-side), keyed by facet label.
type DDims = {
  practice?: string;
  industry?: string;
  subindustry?: string;
  region?: string;
  subpractice?: string;
  engagement?: string;
  los?: string;
  author?: string;
  group?: string;
};

// Resource groups — the top-level content-purpose axis (independent of the
// five-facet taxonomy). Every asset maps to exactly one, derived from its
// content type / category. Kept as the "Browse by resource group" panel.
const RESOURCE_GROUPS = ['Enablement', 'Deliverables', 'Marketing', 'Strategy & Operations', 'Internal'] as const;
function primaryGroup(card: DiscoverCard): string {
  const s = `${card.contentType ?? ''} ${card.assetCategory ?? ''} ${card.format ?? ''}`.toLowerCase();
  if (/publication|point of view|article|marketing|brochure/.test(s)) return 'Marketing';
  if (/reference|proprietary|framework|playbook|template|enablement|training/.test(s)) return 'Enablement';
  if (/deliverable|commercial|proposal|report|deck|presentation/.test(s)) return 'Deliverables';
  if (/strategy|roadmap|model|analysis|operat/.test(s)) return 'Strategy & Operations';
  return 'Internal';
}

// Curated preview docs for the two asset types the live corpus barely has:
// Enablement (learning / educational) and Internal (confidential roadmaps,
// product docs, all-hands decks). Shown when that type filter is active so the
// preview grid always has reflective titles. They bypass the industry scope.
function mkCard(
  id: string, title: string, contentType: string, format: string, tier: number, reuse: number,
): DiscoverCard {
  return {
    id, title, contentType, format,
    practice: null, industry: null, geography: null, confidentialityTier: tier,
    sourceSystem: 'Meridian KNOW', nativeFileType: null, previewUri: null,
    authorName: 'Firm Knowledge Team', engagementName: null, reuseCount: reuse,
    freshnessScore: 0.85, createdDate: '2026-05-01',
    assetCategory: contentType, topicArea: null, topicSub: null, entitled: true, gated: false,
  };
}
const CURATED_BY_GROUP: Record<string, DiscoverCard[]> = {
  Enablement: [
    mkCard('EN-101', 'Consultant Toolkit 101: Structuring the Problem', 'Enablement', 'document', 0, 61),
    mkCard('EN-102', 'New Joiner Onboarding — Week 1 Playbook', 'Enablement', 'document', 1, 54),
    mkCard('EN-103', 'Financial Modeling Fundamentals — Self-Paced Course', 'Enablement', 'document', 0, 48),
    mkCard('EN-104', 'Executive Storylining — Facilitator Workshop', 'Enablement', 'slide', 0, 42),
    mkCard('EN-105', 'Data Literacy for Consultants — Learning Path', 'Enablement', 'document', 0, 37),
    mkCard('EN-106', 'Hypothesis-Driven Problem Solving — Masterclass', 'Enablement', 'slide', 1, 33),
  ],
  Internal: [
    mkCard('IN-201', 'FY26 Product Roadmap — Knowledge Platform (Confidential)', 'Internal', 'slide', 3, 12),
    mkCard('IN-202', 'Q3 Firmwide All-Hands — Town Hall Deck', 'Internal', 'slide', 2, 20),
    mkCard('IN-203', 'Knowledge Platform — Product Requirements Doc', 'Internal', 'document', 2, 9),
    mkCard('IN-204', 'Internal Rate Card & Pricing Guardrails', 'Internal', 'document', 3, 7),
    mkCard('IN-205', 'Practice OKRs & Headcount Plan — FY26', 'Internal', 'document', 2, 14),
    mkCard('IN-206', 'Partner Compensation Framework — Internal Only', 'Internal', 'document', 3, 5),
  ],
};

// Multi-select scope filters (facet labels). Empty list = no constraint.
// practice/industry are hierarchical: a group list + a sub-level list.
type MSel = {
  practice: string[];
  subpractice: string[];
  industry: string[];
  subindustry: string[];
  region: string[];
  los: string[];
  engagement: string[];
};
const EMPTY_SEL: MSel = { practice: [], subpractice: [], industry: [], subindustry: [], region: [], los: [], engagement: [] };
const passesSel = (sel: string[], value: string) => sel.length === 0 || sel.includes(value);

const PAGE_SIZE = 24;

const STALE_MONTHS = 18;
const MONTH_MS = 1000 * 60 * 60 * 24 * 30.44;
function ageMonths(createdDate: string | null): number | null {
  if (!createdDate) return null;
  const t = Date.parse(createdDate);
  if (Number.isNaN(t)) return null;
  return (Date.now() - t) / MONTH_MS;
}

function hashInt(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h;
}

export function AnalyticsView() {
  return <DiscoverShell />;
}
// Kept for the legacy /discover-bars route — same scorecard view now.
export function AnalyticsBarsView() {
  return <DiscoverShell />;
}

function DiscoverShell() {
  return (
    <div className="h-full flex flex-col">
      <ChevronHeader active="discover" />
      <div className="flex-1 min-h-0 overflow-y-auto">
        <div className="w-full max-w-[1360px] mx-auto px-4 sm:px-10 lg:px-20 py-8 space-y-6">
          <DiscoverPanel />
        </div>
      </div>
    </div>
  );
}

function DiscoverPanel() {
  const { config, me } = useSession();
  const [query, setQuery] = useState('');
  // Genie One (formerly Databricks One): https://<workspace>/one?o=<workspace-id>
  const genieOneUrl = me?.workspaceUrl
    ? `${me.workspaceUrl.replace(/\/$/, '')}/one${me.workspaceId ? `?o=${me.workspaceId}` : ''}`
    : null;
  const [input, setInput] = useState('');
  const [result, setResult] = useState<DiscoverResult | null>(null);
  const [summary, setSummary] = useState<string | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [genieCopied, setGenieCopied] = useState(false);
  const [requests, setRequests] = useState<AccessRequestRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [opened, setOpened] = useState<DiscoverCard | null>(null);
  const [defaultView, setDefaultView] = useState<DefaultRelevanceView | null>(null);
  const [searched, setSearched] = useState(false);
  const [showRelated, setShowRelated] = useState(false);
  // The top panel's taxonomy filter (scope + facets over the AI tags).
  const [taxFilter, setTaxFilter] = useState<TaxFilter | null>(null);
  const onFilterChange = useCallback((f: TaxFilter) => setTaxFilter(f), []);
  const [expertData, setExpertData] = useState<{ experts: ExpertResult[]; total: number }>({ experts: [], total: 0 });
  const [dd, setDd] = useState<DDims>({});
  const [freshOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState<MSel>(EMPTY_SEL);
  const [selInited, setSelInited] = useState(false);
  const [searchMode, setSearchMode] = useState<'content' | 'people' | 'experts'>('content');
  const [organizer, setOrganizer] = useState<Organizer | null>(null);
  // Live search-tab counts: Content from the top block's model (via onSummary),
  // People/Experts fetched from their endpoints for the current scope.
  const [tabCounts, setTabCounts] = useState<{ content: number | null; people: number | null; experts: number | null }>({ content: null, people: null, experts: null });
  const [scopeInds, setScopeInds] = useState<string[]>([]);
  const onSummary = useCallback((s: { total: number; scopeIndustries: string[] }) => {
    setTabCounts((p) => ({ ...p, content: s.total }));
    setScopeInds(s.scopeIndustries);
  }, []);
  useEffect(() => {
    if (!config?.discoverPeopleExperts) { setTabCounts((p) => ({ ...p, people: null, experts: null })); return; }
    if (scopeInds.length === 0) return;
    let alive = true;
    const params = { region: [], industry: scopeInds, practice: [], connection: [], q: '', sort: '', limit: 1 };
    void Promise.all([fetchPeopleView(params), fetchExpertsView(params)])
      .then(([p, e]) => { if (alive) setTabCounts((prev) => ({ ...prev, people: p.total, experts: e.total })); })
      .catch(() => {});
    return () => { alive = false; };
  }, [config?.discoverPeopleExperts, scopeInds]);
  const refreshOrganizer = useCallback(() => {
    fetchOrganizer().then(setOrganizer).catch(() => {});
  }, []);

  const run = useCallback(async (q: string) => {
    setError(null);
    try {
      const [r, reqs] = await Promise.all([fetchDiscover({ q }), fetchAccessRequests()]);
      setResult(r);
      setRequests(reqs);
    } catch (e) {
      setError((e as Error).message);
    }
    fetchExperts(q.trim())
      .then(setExpertData)
      .catch(() => setExpertData({ experts: [], total: 0 }));
    setGenieCopied(false);
    if (q.trim()) {
      setSummary(null);
      setSummaryLoading(true);
      fetchDiscoverSummary({ q })
        .then(setSummary)
        .catch(() => setSummary(null))
        .finally(() => setSummaryLoading(false));
    } else {
      setSummary(null);
      setSummaryLoading(false);
    }
  }, []);

  // Ask in Genie One — open the curated Genie space (which also reads the full
  // Meridian document corpus) in a new tab, with the question on the clipboard
  // so the user can paste it straight in.
  const openGenie = useCallback(() => {
    const q = query.trim();
    if (q) void navigator.clipboard?.writeText(q).then(() => setGenieCopied(true)).catch(() => {});
  }, [query]);

  useEffect(() => {
    void fetchDefaultRelevance().then(setDefaultView).catch(() => {});
    refreshOrganizer();
    void run(query);
    return dataMutated.subscribe(() => {
      void run(query);
      void fetchDefaultRelevance().then(setDefaultView).catch(() => {});
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // "Recommended for you" = scoped to the user's own practice + region (their
  // engagements' home) — hundreds of assets — out of the thousands firm-wide.
  // The filters below let them narrow (e.g. to one sub-capability) or broaden.
  const pPractice = defaultView?.profile?.practice ?? null;
  const pGeography = defaultView?.profile?.geography ?? null;
  const canPersonalize = !!(pPractice && pGeography);
  // A personalized view is FOCUSED, not firm-wide: default the industry filter
  // to the sectors the user actually works in (their engagements' + profile's
  // industries) so the charts don't open on all ten industries.
  const myIndustries = useMemo(() => {
    const set = new Set<string>();
    for (const e of defaultView?.engagements ?? []) if (e.industry) set.add(industryLabelForData(e.industry));
    return [...set];
  }, [defaultView]);
  // Personalized default = the user's own sectors + home region, across ALL the
  // practices they're entitled to (their engagements span several). This keeps
  // the recommended set in the hundreds while the industry axis stays focused on
  // the sectors they actually work in — not a flat spread of all ten.
  const myView: MSel = {
    ...EMPTY_SEL,
    industry: myIndustries,
    region: pGeography ? [regionLabelForData(pGeography)] : [],
  };
  useEffect(() => {
    if (!selInited && canPersonalize) {
      setSel(myView);
      setSelInited(true);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canPersonalize]);

  const requestedIds = new Set(requests.map((r) => r.assetId));
  const approvedIds = new Set(requests.filter((r) => r.status === 'approved').map((r) => r.assetId));
  const withheld = result ? result.withheldCount + result.gatedCards.length : 0;

  // Keyword search runs INSIDE the current filters (scope + facets above). To
  // search the whole knowledge base, pick "All" / "Clear all filters".
  function submit() {
    setQuery(input);
    setSearched(input.trim().length > 0);
    setShowRelated(false);
    void run(input);
  }


  const firmCards: DiscoverCard[] = result?.cards ?? [];
  // Documents in the current filter (scope + facets over the AI taxonomy tags).
  const inFilter = useCallback((c: DiscoverCard) => !taxFilter || passesTax(c, taxFilter), [taxFilter]);
  const fullCards: DiscoverCard[] = firmCards.filter(inFilter);

  const relevanceOf = useCallback(
    (c: DiscoverCard) =>
      Math.min(100, Math.min(60, (c.reuseCount ?? 0) * 6) + Math.round((c.freshnessScore ?? 0) * 40)),
    [],
  );

  // Donut cross-filter predicate (facet-based). `except` skips its own dim.
  const matches = useCallback(
    (c: DiscoverCard, except?: keyof DDims) => {
      const f = classify(c);
      const ok = (k: keyof DDims, test: boolean) => except === k || test;
      return (
        ok('practice', !dd.practice || f.practiceLabel === dd.practice) &&
        ok('industry', !dd.industry || f.industryLabel === dd.industry) &&
        ok('subindustry', !dd.subindustry || f.subIndustryLabel === dd.subindustry) &&
        ok('region', !dd.region || f.regionLabel === dd.region) &&
        ok('subpractice', !dd.subpractice || f.subLabel === dd.subpractice) &&
        ok('engagement', !dd.engagement || f.engagementLabel === dd.engagement) &&
        ok('los', !dd.los || f.losLabel === dd.los) &&
        ok('author', !dd.author || c.authorName === dd.author) &&
        ok('group', !dd.group || primaryGroup(c) === dd.group)
      );
    },
    [dd],
  );
  const isFresh = (c: DiscoverCard) => {
    const m = ageMonths(c.createdDate);
    return m == null || m < STALE_MONTHS;
  };
  const freshGate = (c: DiscoverCard) => !freshOnly || isFresh(c);

  // Keyword search. Every query word must match the card (all of them if
  // possible, else any) over its text and AI taxonomy tags; matches rank by
  // coverage → field weight → Vector Search rank. If nothing matches, the grid
  // is empty and offers "Show related results" (semantic hits).
  const searchActive = searched && query.trim().length > 0;
  const terms = useMemo(() => (searchActive ? queryTerms(query) : []), [searchActive, query]);
  // Every query word is a keyword; filters come only from the panel above.
  const residual = terms;
  const semRank = useMemo(
    () => new Map((result?.semanticIds ?? []).map((id, i) => [id, i] as const)),
    [result],
  );
  const searchPass = useCallback(
    (pool: DiscoverCard[]) => {
      if (!residual.length) return pool;
      // Prefer cards matching EVERY residual word, then ANY, then semantic.
      const all = pool.filter((c) => residual.every((t) => matchesAny(c, [t])));
      if (all.length) return all;
      const any = pool.filter((c) => matchesAny(c, residual));
      if (any.length) return any;
      // No keyword match: show nothing unless the user asked for related results.
      return showRelated ? pool.filter((c) => semRank.has(c.id)) : [];
    },
    [residual, semRank, showRelated],
  );

  // Keyword matches across all entitled documents — the panel counts these and
  // the grid shows the ones inside the current filter.
  const keywordPool = useMemo(() => searchPass(firmCards), [firmCards, searchPass]);
  const displayed = useMemo(() => {
    const pool = keywordPool.filter(inFilter).filter((c) => matches(c)).filter(freshGate);
    if (!searchActive) return pool.sort((a, b) => relevanceOf(b) - relevanceOf(a));
    const scored = pool.map((c) => ({ c, m: scoreCard(c, terms), s: semRank.get(c.id) ?? Infinity }));
    scored.sort(
      (a, b) =>
        b.m.coverage - a.m.coverage ||
        b.m.score - a.m.score ||
        a.s - b.s ||
        relevanceOf(b.c) - relevanceOf(a.c),
    );
    return scored.map((x) => x.c);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [keywordPool, inFilter, matches, freshOnly, relevanceOf, searchActive, terms, semRank]);
  const shownGated = searchPass((result?.gatedCards ?? []).filter(inFilter).filter((c) => matches(c)).filter(freshGate));
  // When a Type-of-asset filter is active, lead with curated previews for the
  // under-represented groups (Enablement / Internal) so the grid is never empty.
  const curated = dd.group ? CURATED_BY_GROUP[dd.group] ?? [] : [];
  const shownCards = curated.length ? [...curated, ...displayed] : displayed;
  // Feature flag seam: additive People/Experts views (Content path untouched).
  const peopleMode = !!config?.discoverPeopleExperts && searchMode !== 'content';

  useEffect(() => {
    setPage(1);
  }, [result, dd, freshOnly, sel]);

  // Pool a donut summarizes = the fully filtered set (own dim included), so
  // clicking a slice narrows that chart too.
  const toggle = (dim: keyof DDims, value: string) =>
    setDd((d) => ({ ...d, [dim]: d[dim] === value ? undefined : value }));


  // Expert rail = contributors to the scoped set, ranked by a spread score.
  const contributors = useMemo(() => {
    const pool = fullCards.filter((c) => matches(c, 'author')).filter(freshGate);
    const counts = new Map<string, number>();
    for (const c of pool) if (c.authorName) counts.set(c.authorName, (counts.get(c.authorName) ?? 0) + 1);
    const byName = new Map(expertData.experts.map((e) => [e.name, e]));
    return [...counts.entries()]
      .map(([name, count]) => {
        const e = byName.get(name);
        const score = e?.expertScore ?? Math.min(98, 62 + count * 4 + (hashInt(name) % 26));
        return { name, count, score, practice: e?.practice ?? null };
      })
      .sort((a, b) => b.score - a.score || b.count - a.count);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fullCards, matches, freshOnly, expertData]);

  // Resource-group counts (all groups visible so the panel reads as navigation).
  const groupPool = fullCards.filter((c) => matches(c, 'group')).filter(freshGate);
  const groupCounts: Record<string, number> = {};
  for (const g of RESOURCE_GROUPS) groupCounts[g] = 0;
  for (const c of groupPool) {
    const g = primaryGroup(c);
    groupCounts[g] = (groupCounts[g] ?? 0) + 1;
  }

  // ---- Organizer actions -----------------------------------------------------
  const savedIds = new Set((organizer?.saved ?? []).map((i) => i.id));
  const openCard = (c: DiscoverCard) => {
    setOpened(c);
    setOrganizerBucket(c.id, 'reviewed', true).then(setOrganizer).catch(() => {});
  };
  const toggleSave = (c: DiscoverCard) =>
    setOrganizerBucket(c.id, 'saved', !savedIds.has(c.id)).then(setOrganizer).catch(() => {});
  const markDownloaded = (c: DiscoverCard) =>
    setOrganizerBucket(c.id, 'downloaded', true).then(setOrganizer).catch(() => {});

  const currentCriteria = () => ({ query, sel, dd });
  const countForCriteria = (cr: Record<string, unknown>) => {
    const d = (cr.dd ?? {}) as DDims;
    const s = (cr.sel ?? EMPTY_SEL) as MSel;
    const q = ((cr.query as string) ?? '').trim().toLowerCase();
    return firmCards.filter((c) => {
      const f = classify(c);
      const prPass =
        ((s.practice ?? []).length === 0 || (s.practice ?? []).includes(f.practiceLabel)) &&
        ((s.subpractice ?? []).length === 0 || (s.subpractice ?? []).includes(f.subLabel));
      const indPass =
        ((s.industry ?? []).length === 0 || (s.industry ?? []).includes(f.industryLabel)) &&
        ((s.subindustry ?? []).length === 0 || (s.subindustry ?? []).includes(f.subIndustryLabel));
      return (
        prPass &&
        indPass &&
        passesSel(s.region ?? [], f.regionLabel) &&
        passesSel(s.los ?? [], f.losLabel) &&
        passesSel(s.engagement ?? [], f.engagementLabel) &&
        (!d.practice || f.practiceLabel === d.practice) &&
        (!d.industry || f.industryLabel === d.industry) &&
        (!d.subindustry || f.subIndustryLabel === d.subindustry) &&
        (!d.region || f.regionLabel === d.region) &&
        (!d.subpractice || f.subLabel === d.subpractice) &&
        (!d.engagement || f.engagementLabel === d.engagement) &&
        (!d.los || f.losLabel === d.los) &&
        (!d.author || c.authorName === d.author) &&
        (!q || (c.title ?? '').toLowerCase().includes(q))
      );
    }).length;
  };
  const applyFolder = (cr: Record<string, unknown>) => {
    const q = (cr.query as string) ?? '';
    setDd((cr.dd ?? {}) as DDims);
    setSel({ ...EMPTY_SEL, ...((cr.sel ?? {}) as Partial<MSel>) });
    setInput(q);
    setQuery(q);
    setSearched(q.trim().length > 0);
    void run(q);
  };

  const firmTotal = firmCards.length;
  const pageCount = Math.max(1, Math.ceil(shownCards.length / PAGE_SIZE));
  const pageStart = (page - 1) * PAGE_SIZE;
  const pageCards = shownCards.slice(pageStart, pageStart + PAGE_SIZE);
  const engagements = defaultView?.engagements ?? [];

  return (
    <div
      className="space-y-6 p-5 sm:p-7"
      style={{ background: PAL.paper, color: PAL.navy, borderRadius: 16, border: `0.5px solid ${PAL.border}`, fontFamily: 'var(--font-sans)' }}
    >
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h2 className="text-[34px] font-semibold leading-none" style={{ fontFamily: SERIF, color: PAL.navy }}>
            Discover
          </h2>
          <p className="text-sm" style={{ color: PAL.muted }}>
            Cleared, reusable knowledge, ranked for your engagements.
          </p>
        </div>
        {/* Ask Genie — Genie One (open questions across all your data) and the
            curated Knowledge Hub space (precise questions over the knowledge
            base + document text). Neither accepts a pre-filled question, so the
            current search is copied to the clipboard. */}
        {(genieOneUrl || config?.genieRoomUrl) && (
          <div className="flex flex-col items-end gap-1 text-right">
            <div className="flex items-center gap-2">
              {genieOneUrl && (
                <a
                  href={genieOneUrl}
                  target="_blank"
                  rel="noreferrer"
                  onClick={openGenie}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 text-sm font-semibold"
                  style={{ background: '#4A6FA5', color: '#FFFFFF', borderRadius: 999 }}
                  title={searchActive ? `Opens Genie One — “${query.trim()}” is copied to paste in` : 'Open questions across all the data you can access'}
                >
                  <Sparkles className="size-4" /> Ask Genie One ↗
                </a>
              )}
              {config?.genieRoomUrl && (
                <a
                  href={config.genieRoomUrl}
                  target="_blank"
                  rel="noreferrer"
                  onClick={openGenie}
                  className="inline-flex items-center px-3 py-2 text-sm font-medium"
                  style={{ border: '0.5px solid color-mix(in srgb, #4A6FA5 45%, transparent)', color: '#4A6FA5', borderRadius: 999, background: PAL.surface }}
                  title="Precise questions over the knowledge base and document text"
                >
                  Knowledge Hub Genie space ↗
                </a>
              )}
            </div>
            <span className="text-[11px]" style={{ color: PAL.muted }}>
              {genieCopied ? 'Search copied. Paste it into Genie.' : searchActive ? 'Your search is copied when you open Genie.' : 'Ask in plain language, with cited answers.'}
            </span>
          </div>
        )}
      </header>

      {/* Search */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
        className="flex items-center gap-3 px-4 py-3"
        style={{ background: PAL.surface, border: hairline, borderRadius: 8 }}
      >
        <Search className="size-4 shrink-0" style={{ color: PAL.amber }} />
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          className="flex-1 bg-transparent outline-none text-sm"
          style={{ color: PAL.navy, fontFamily: 'inherit' }}
          placeholder="Search by keyword, e.g. pricing benchmark, operating model, Northstar"
        />
        {input && (
          <button
            type="button"
            onClick={() => {
              setInput('');
              setQuery('');
              setSearched(false);
              setShowRelated(false);
              void run('');
            }}
            className="shrink-0"
            style={{ color: PAL.muted }}
            aria-label="Clear search"
          >
            <X className="size-4" />
          </button>
        )}
        {/* Search scope — plain underline toggle with live counts (no pill) */}
        <div className="shrink-0 flex items-center gap-3 text-[13px]">
          {([['content', 'Content', tabCounts.content], ['people', 'People', tabCounts.people], ['experts', 'Experts', tabCounts.experts]] as const).map(([m, lbl, cnt]) => {
            // Content count always shown; People/Experts only when their feature is on.
            const showCount = m === 'content' || !!config?.discoverPeopleExperts;
            return (
              <button
                key={m}
                type="button"
                onClick={() => setSearchMode(m)}
                style={{
                  color: searchMode === m ? PAL.navy : PAL.muted,
                  fontWeight: searchMode === m ? 700 : 500,
                  textDecoration: searchMode === m ? 'underline' : 'none',
                  textUnderlineOffset: 4,
                }}
              >
                {lbl}
                {showCount && (
                  <span className="ml-1 tabular-nums" style={{ color: PAL.muted, fontWeight: 500 }}>
                    {cnt == null ? '—' : cnt.toLocaleString()}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </form>

      {firmTotal > 0 && !peopleMode && (
        <DiscoverTaxonomyPanel
          cards={keywordPool}
          firmTotal={firmTotal + withheld}
          engagements={engagements}
          typeSel={dd.group ?? null}
          typeOf={primaryGroup}
          onToggleType={(k) => toggle('group', k)}
          onFilterChange={onFilterChange}
          searching={searchActive}
          onSummary={onSummary}
          scopeV2={!!config?.scope_logic_v2}
        />
      )}

      {!peopleMode && (summaryLoading || summary) && (
        <div className="px-4 py-3 text-sm flex items-start gap-2.5" style={{ background: 'color-mix(in srgb, #5B7A6D 8%, #FFFFFF)', border: `0.5px solid color-mix(in srgb, #5B7A6D 35%, transparent)`, borderRadius: 8 }}>
          <Sparkles className="size-4 mt-0.5 shrink-0" style={{ color: PAL.sage }} />
          {summaryLoading ? <span style={{ color: PAL.muted }}>Summarizing results…</span> : <span className="leading-relaxed" style={{ color: PAL.navy }}>{summary}</span>}
        </div>
      )}

      {error && (
        <div className="p-3 text-sm flex items-center gap-2" style={{ background: 'color-mix(in srgb, #E15759 8%, #FFFFFF)', border: '0.5px solid color-mix(in srgb, #E15759 40%, transparent)', borderRadius: 8, color: '#B4373A' }}>
          <AlertTriangle className="size-4" /> {error}
        </div>
      )}

      {!peopleMode && withheld > 0 && (
        <div className="flex items-center gap-2 text-sm" style={{ color: PAL.muted }}>
          <Lock className="size-3.5" />
          {withheld} result{withheld === 1 ? '' : 's'} hidden. You do not have access at this tier.
        </div>
      )}

      {/* Additive seam: People/Experts (flag on) render the new full-width view;
          Content — and flag-off People/Experts — use the existing grid untouched. */}
      {peopleMode ? (
        <DiscoverPeopleView mode={searchMode === 'experts' ? 'experts' : 'people'} query={query} />
      ) : (
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_300px] gap-6 items-start">
        <div className="min-w-0 space-y-4">
          <div className="flex items-center justify-between">
            <span className="text-xs tabular-nums" style={{ color: PAL.muted }}>
              {searchMode === 'content'
                ? `${searched ? (showRelated ? 'Related results' : 'Results') : 'Recommended for you'} · ${shownCards.length} ${shownCards.length === 1 ? 'doc' : 'docs'}`
                : `${searchMode === 'experts' ? 'Experts' : 'People'} · ${contributors.length} in view`}
            </span>
          </div>
          {searchMode !== 'content' ? (
            <PeopleResults
              people={searchMode === 'experts' ? contributors : [...contributors].sort((a, b) => b.count - a.count)}
              mode={searchMode}
              activeExpert={dd.author ?? null}
              onExpert={(name) => toggle('author', name)}
            />
          ) : (
            <>
              <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-4">
                {pageCards.map((c) => (
                  <ResultCard key={c.id} card={c} terms={terms} saved={savedIds.has(c.id)} onOpen={() => openCard(c)} onSave={() => toggleSave(c)} onDownload={() => markDownloaded(c)} />
                ))}
                {page === pageCount &&
                  shownGated.map((c) => (
                    <GatedCard
                      key={c.id}
                      card={c}
                      requested={requestedIds.has(c.id)}
                      approved={approvedIds.has(c.id)}
                      onOpen={() => setOpened(c)}
                      onRequest={async () => {
                        await requestAccess(c.id);
                        void run(query);
                      }}
                    />
                  ))}
                {result && shownCards.length === 0 && shownGated.length === 0 && (
                  <div className="col-span-full p-8 text-sm text-center" style={{ background: PAL.surface, border: `0.5px solid ${PAL.border}`, borderRadius: 8, color: PAL.muted }}>
                    {searchActive && residual.length > 0 ? (
                      <>
                        No documents contain “{residual.join(' ')}”.{' '}
                        {(result.semanticIds?.length ?? 0) > 0 && (
                          <button type="button" onClick={() => setShowRelated(true)} className="underline font-medium" style={{ color: PAL.amber }}>
                            Show related results
                          </button>
                        )}
                      </>
                    ) : (
                      'No documents match these facets. Try broadening a filter above.'
                    )}
                  </div>
                )}
              </div>
              {pageCount > 1 && <Pagination page={page} pageCount={pageCount} onPage={setPage} />}
            </>
          )}
        </div>

        <div className="space-y-4 self-start">
          <ExpertRail contributors={contributors} activeExpert={dd.author ?? null} onExpert={(name) => toggle('author', name)} />
          <OrganizerPanel
            organizer={organizer}
            countForCriteria={countForCriteria}
            onOpenAsset={(id) => {
              const c = firmCards.find((x) => x.id === id);
              if (c) openCard(c);
            }}
            onSaveFolder={async () => {
              const name = window.prompt('Name this folder (saves your current search & filters):');
              if (name && name.trim()) setOrganizer(await createOrganizerFolder(name.trim(), currentCriteria()));
            }}
            onApplyFolder={applyFolder}
            onDeleteFolder={async (id) => setOrganizer(await deleteOrganizerFolder(id))}
          />
        </div>
      </div>
      )}

      <PendingRequests
        requests={requests.filter((r) => r.status === 'pending')}
        onGrant={async (id) => {
          await grantAccess(id);
          dataMutated.emit();
          void run(query);
        }}
      />

      {opened && <DocumentViewer asset={opened} variant="sanitized" showFeedback onClose={() => setOpened(null)} />}
    </div>
  );
}

// ── Numbered pagination ──────────────────────────────────────────────────────
function Pagination({ page, pageCount, onPage }: { page: number; pageCount: number; onPage: (p: number) => void }) {
  const nums: (number | '…')[] = [];
  const win = 1;
  for (let p = 1; p <= pageCount; p++) {
    if (p === 1 || p === pageCount || (p >= page - win && p <= page + win)) nums.push(p);
    else if (nums[nums.length - 1] !== '…') nums.push('…');
  }
  const btn = (active: boolean): React.CSSProperties => ({
    border: `0.5px solid ${active ? PAL.amber : PAL.border}`,
    borderRadius: 8,
    background: active ? amberWash(10) : PAL.surface,
    color: active ? PAL.amber : PAL.navy,
    fontWeight: active ? 600 : 400,
  });
  return (
    <div className="flex items-center justify-center gap-1.5 flex-wrap">
      <button onClick={() => onPage(Math.max(1, page - 1))} disabled={page === 1} className="px-2.5 py-1.5 text-xs transition-colors disabled:opacity-40" style={btn(false)}>
        ← Prev
      </button>
      {nums.map((n, i) =>
        n === '…' ? (
          <span key={`e${i}`} className="px-1 text-xs" style={{ color: PAL.muted }}>
            …
          </span>
        ) : (
          <button key={n} onClick={() => onPage(n)} className="min-w-8 px-2.5 py-1.5 text-xs tabular-nums transition-colors" style={btn(n === page)}>
            {n}
          </button>
        ),
      )}
      <button onClick={() => onPage(Math.min(pageCount, page + 1))} disabled={page === pageCount} className="px-2.5 py-1.5 text-xs transition-colors disabled:opacity-40" style={btn(false)}>
        Next →
      </button>
    </div>
  );
}

// ── Expert rail ──────────────────────────────────────────────────────────────
type Contributor = { name: string; count: number; score: number; practice: string | null };

// ── People / Experts results — the search-scope alternate to document cards ───
function PeopleResults({
  people,
  mode,
  activeExpert,
  onExpert,
}: {
  people: Contributor[];
  mode: 'people' | 'experts';
  activeExpert: string | null;
  onExpert: (name: string) => void;
}) {
  if (people.length === 0) {
    return (
      <div className="p-8 text-sm text-center" style={{ background: PAL.surface, border: `0.5px solid ${PAL.border}`, borderRadius: 8, color: PAL.muted }}>
        No {mode} in view. Broaden a filter above.
      </div>
    );
  }
  const initials = (n: string) => n.split(' ').map((w) => w[0]).slice(0, 2).join('').toUpperCase();
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-3">
      {people.slice(0, 60).map((p) => {
        const active = activeExpert === p.name;
        return (
          <button
            key={p.name}
            onClick={() => onExpert(p.name)}
            className="text-left p-3.5 rounded-xl transition-all flex items-center gap-3"
            style={{ background: active ? amberWash(8) : PAL.surface, border: `0.5px solid ${active ? PAL.amber : PAL.border}` }}
            title={`${p.name}${p.practice ? ` · ${p.practice}` : ''} · ${p.count} asset${p.count === 1 ? '' : 's'}`}
          >
            <span className="inline-flex items-center justify-center shrink-0 rounded-full text-[13px] font-semibold" style={{ width: 40, height: 40, background: amberWash(14), color: PAL.amber }}>
              {initials(p.name)}
            </span>
            <div className="min-w-0 flex-1">
              <div className="text-sm font-semibold truncate" style={{ color: active ? PAL.amber : PAL.navy }}>
                {p.name}
              </div>
              <div className="text-[11.5px] truncate" style={{ color: PAL.muted }}>
                {p.practice ?? 'Contributor'} · {p.count} asset{p.count === 1 ? '' : 's'}
              </div>
            </div>
            {mode === 'experts' && (
              <span className="shrink-0 text-right">
                <span className="block text-lg font-semibold tabular-nums leading-none" style={{ fontFamily: SERIF, color: active ? PAL.amber : PAL.navy }}>
                  {p.score}
                </span>
                <span className="block text-[9.5px]" style={{ color: PAL.muted }}>
                  expertise
                </span>
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

function ExpertRail({
  contributors,
  activeExpert,
  onExpert,
}: {
  contributors: Contributor[];
  activeExpert: string | null;
  onExpert: (name: string) => void;
}) {
  const [added, setAdded] = useState<string[]>([]);
  useEffect(() => setAdded([]), [contributors]);
  const top10 = contributors.slice(0, 10);
  const top10Names = new Set(top10.map((e) => e.name));
  const pinned = contributors.filter((e) => added.includes(e.name) && !top10Names.has(e.name));
  const chart = [...top10, ...pinned];
  const maxScore = Math.max(1, ...chart.map((e) => e.score));
  const addable = contributors.filter((e) => !top10Names.has(e.name) && !added.includes(e.name));
  return (
    <aside className="space-y-4 self-start">
      <div className="overflow-hidden" style={{ background: PAL.surface, border: hairline, borderRadius: 8 }}>
        <div className="px-4 py-3 flex items-center gap-2" style={{ borderBottom: hairline }}>
          <Users className="size-4" style={{ color: PAL.muted }} />
          <div className="text-sm font-medium" style={{ color: PAL.navy }}>
            Top experts
          </div>
          <span className="ml-auto text-[11px] tabular-nums" style={{ color: PAL.muted }}>
            {chart.length} of {contributors.length.toLocaleString()}
          </span>
        </div>
        <div className="p-4 space-y-2">
          <p className="text-[11px]" style={{ color: PAL.muted }}>
            {activeExpert ? <>Filtering by {activeExpert} — click again to clear</> : <>Behind your knowledge · click a bar to filter to their assets</>}
          </p>
          {chart.length === 0 ? (
            <p className="text-xs py-2" style={{ color: PAL.muted }}>
              No contributors in view.
            </p>
          ) : (
            <div className="flex flex-col gap-2">
              {chart.map((e) => {
                const pinnedRow = !top10Names.has(e.name);
                const isActive = activeExpert === e.name;
                const dimmed = !!activeExpert && !isActive;
                return (
                  <div key={e.name} className="flex items-center gap-2 text-xs transition-opacity" style={{ opacity: dimmed ? 0.45 : 1 }} title={`${e.name}${e.practice ? ` · ${e.practice}` : ''} · ${e.count} asset${e.count === 1 ? '' : 's'}`}>
                    <button onClick={() => onExpert(e.name)} className="shrink-0 truncate text-left hover:underline" style={{ width: 92, color: isActive ? PAL.amber : PAL.navy, fontWeight: isActive ? 600 : 400 }}>
                      {e.name}
                    </button>
                    <button onClick={() => onExpert(e.name)} className="flex-1 overflow-hidden" style={{ height: 8, background: PAL.track, borderRadius: 3 }} aria-label={`Filter by ${e.name}`}>
                      <div className="h-full transition-[width] duration-300" style={{ width: `${(e.score / maxScore) * 100}%`, background: isActive ? PAL.amber : pinnedRow ? PAL.taupe : PAL.amber, opacity: isActive ? 1 : rampOpacity(e.score, maxScore), borderRadius: 3 }} />
                    </button>
                    <span className="shrink-0 text-right tabular-nums" style={{ width: 22, color: PAL.navy }}>
                      {e.score}
                    </span>
                    {pinnedRow && (
                      <button onClick={() => setAdded((a) => a.filter((n) => n !== e.name))} className="shrink-0" style={{ color: PAL.muted }} aria-label={`Remove ${e.name}`}>
                        <X className="size-3" />
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          )}
          {addable.length > 0 && (
            <select
              value=""
              onChange={(e) => {
                if (e.target.value) setAdded((a) => [...a, e.target.value]);
              }}
              className="w-full h-9 px-3 text-xs outline-none mt-1"
              style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
            >
              <option value="">+ Add an expert to the chart…</option>
              {addable.slice(0, 100).map((e) => (
                <option key={e.name} value={e.name}>
                  {e.name} · {e.count} asset{e.count === 1 ? '' : 's'}
                  {e.practice ? ` · ${e.practice}` : ''}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      <div className="space-y-2">
        <div className="flex items-center gap-1.5 text-xs font-medium" style={{ color: PAL.muted }}>
          <Sparkles className="size-3.5" style={{ color: PAL.sage }} /> Ask Genie
        </div>
        <AskChips questions={ASK_QUESTIONS} />
      </div>
    </aside>
  );
}

// ── Cards ────────────────────────────────────────────────────────────────────
function isFrameworkCard(card: DiscoverCard): boolean {
  return /framework/i.test(card.assetCategory ?? '') || /framework|one[- ]?pager/i.test(card.format ?? '');
}

function CardThumb({ card }: { card: DiscoverCard }) {
  const a = artefactFor(card);
  return (
    <div className="relative w-full h-full">
      <img src={a.imageUrl} alt={card.title} className="w-full h-full object-cover object-top" />
      {a.boxes
        .filter((b) => (b.page ?? 1) === 1)
        .map((b, i) => (
          <span key={i} className="absolute" style={{ left: `${b.x * 100}%`, top: `${b.y * 100}%`, width: `${b.w * 100}%`, height: `${b.h * 100}%`, background: '#eef1f5', border: '0.5px dashed #a9b2bf', borderRadius: 1 }} />
        ))}
    </div>
  );
}

function ResultCard({ card, terms = [], saved, onOpen, onSave, onDownload }: { card: DiscoverCard; terms?: string[]; saved?: boolean; onOpen: () => void; onSave?: () => void; onDownload?: () => void }) {
  const f = classify(card);
  // AI taxonomy tags (ai_classify) when present; the old heuristic labels otherwise.
  const t = card.tax;
  const chips = t
    ? [t.subPractice ?? t.practice, t.subIndustry ?? t.industry, t.geography].filter((x): x is string => !!x)
    : [f.practiceLabel, f.industryLabel, f.regionLabel];
  const matchedIn = terms.length ? scoreCard(card, terms).fields : [];
  return (
    <div className="group text-left overflow-hidden transition-colors" style={{ background: PAL.surface, border: `0.5px solid ${PAL.border}`, borderRadius: 8 }}>
      <div className="aspect-[4/3] overflow-hidden relative" style={{ background: PAL.track }}>
        <button onClick={onOpen} className="block w-full h-full text-left">
          <div className="group-hover:scale-[1.02] transition-transform w-full h-full">
            <CardThumb card={card} />
          </div>
        </button>
        <span className="absolute top-2 left-2 rounded-full px-2 py-0.5 text-[10px] font-semibold pointer-events-none" style={{ background: isFrameworkCard(card) ? 'color-mix(in srgb, #C9622C 90%, #FFFFFF)' : 'color-mix(in srgb, #5B7A6D 90%, #FFFFFF)', color: '#FFFFFF' }}>
          {isFrameworkCard(card) ? 'Framework' : 'Sanitized'}
        </span>
        <div className="absolute top-1.5 right-1.5 flex gap-1">
          {onSave && (
            <button onClick={onSave} title={saved ? 'Saved for later — click to remove' : 'Save for later'} className="rounded-full p-1.5 transition-colors" style={{ background: 'rgba(255,255,255,0.95)', color: saved ? PAL.amber : PAL.muted }}>
              <Bookmark className="size-3.5" style={{ fill: saved ? PAL.amber : 'transparent' }} />
            </button>
          )}
          {onDownload && (
            <button onClick={onDownload} title="Download (adds to Downloaded)" className="rounded-full p-1.5 opacity-0 group-hover:opacity-100 transition-opacity" style={{ background: 'rgba(255,255,255,0.95)', color: PAL.muted }}>
              <Download className="size-3.5" />
            </button>
          )}
        </div>
        <button onClick={onOpen} className="absolute inset-x-0 bottom-0 h-10 flex items-end justify-center pb-3" aria-label="Open document">
          <span className="opacity-0 group-hover:opacity-100 transition-opacity px-3 py-1 text-[11px] font-medium" style={{ background: 'rgba(255,255,255,0.95)', color: PAL.amber, borderRadius: 20 }}>
            Open document
          </span>
        </button>
      </div>
      <button onClick={onOpen} className="block w-full text-left p-3 space-y-1.5">
        <div className="text-sm font-medium leading-snug line-clamp-2" style={{ color: PAL.navy }}>
          {highlightSegments(card.title, terms).map((s, i) =>
            s.hit ? (
              <mark key={i} style={{ background: amberWash(22), color: 'inherit', borderRadius: 2 }}>{s.text}</mark>
            ) : (
              <span key={i}>{s.text}</span>
            ),
          )}
        </div>
        {matchedIn.length > 0 && (
          <div className="text-[10.5px]" style={{ color: PAL.muted }}>
            Matched in {matchedIn.join(' · ')}
          </div>
        )}
        {/* Facet chips — why this surfaced */}
        <div className="flex flex-wrap gap-1">
          {chips.map((c, i) => (
            <span key={i} className="inline-block rounded px-1.5 py-0.5 text-[9.5px] leading-none max-w-full truncate" style={{ background: PAL.track, color: PAL.muted }} title={t ? `AI-tagged: ${c}` : c}>
              {c}
            </span>
          ))}
        </div>
        <div className="flex items-center gap-2 text-[11px]" style={{ color: PAL.muted }}>
          <span>{f.engagementLabel}</span>
          <TierBadge tier={card.confidentialityTier} />
        </div>
      </button>
    </div>
  );
}

function GatedCard({ card, requested, approved, onOpen, onRequest }: { card: DiscoverCard; requested: boolean; approved: boolean; onOpen: () => void; onRequest: () => void }) {
  if (approved) return <ResultCard card={card} onOpen={onOpen} />;
  return (
    <div className="overflow-hidden" style={{ background: PAL.surface, border: `0.5px solid ${PAL.border}`, borderRadius: 8 }}>
      <div className="aspect-[4/3] relative overflow-hidden" style={{ background: PAL.track }}>
        <div className="blur-md opacity-50 w-full h-full">
          <CardThumb card={card} />
        </div>
        <div className="absolute inset-0 flex items-center justify-center">
          <Lock className="size-6" style={{ color: PAL.muted }} />
        </div>
      </div>
      <div className="p-3 space-y-2">
        <div className="text-sm font-medium leading-snug line-clamp-2" style={{ color: PAL.navy }}>
          {card.title}
        </div>
        <div className="flex items-center gap-2 text-[11px]" style={{ color: PAL.muted }}>
          <TierBadge tier={card.confidentialityTier} />
          {card.format && <span>{card.format}</span>}
        </div>
        <button onClick={onRequest} disabled={requested} className="w-full px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-70" style={{ background: requested ? PAL.track : PAL.amber, color: requested ? PAL.muted : '#FFFFFF', borderRadius: 8 }}>
          {requested ? 'Requested' : 'Request access'}
        </button>
      </div>
    </div>
  );
}

// ── Organizer ────────────────────────────────────────────────────────────────
function OrganizerPanel({
  organizer,
  countForCriteria,
  onOpenAsset,
  onSaveFolder,
  onApplyFolder,
  onDeleteFolder,
}: {
  organizer: Organizer | null;
  countForCriteria: (cr: Record<string, unknown>) => number;
  onOpenAsset: (id: string) => void;
  onSaveFolder: () => void;
  onApplyFolder: (cr: Record<string, unknown>) => void;
  onDeleteFolder: (id: string) => void;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const [subPage, setSubPage] = useState(0);
  const ORG_PAGE = 4;
  const buckets: { key: string; label: string; icon: LucideIcon; color: string; items: { id: string; title: string }[] }[] = [
    { key: 'reviewed', label: 'Reviewed', icon: Eye, color: '#5B7A6D', items: organizer?.reviewed ?? [] },
    { key: 'saved', label: 'Saved for later', icon: Bookmark, color: '#C9622C', items: organizer?.saved ?? [] },
    { key: 'downloaded', label: 'Downloaded', icon: Download, color: '#0891b2', items: organizer?.downloaded ?? [] },
  ];
  const folders = organizer?.folders ?? [];
  const toggleOpen = (key: string) => {
    setSubPage(0);
    setOpen((o) => (o === key ? null : key));
  };
  return (
    <div className="overflow-hidden" style={{ background: PAL.surface, border: hairline, borderRadius: 8 }}>
      <div className="px-4 py-3 flex items-center gap-2" style={{ borderBottom: hairline }}>
        <FolderIcon className="size-4" style={{ color: PAL.muted }} />
        <div className="text-sm font-medium" style={{ color: PAL.navy }}>
          Organizer
        </div>
      </div>
      <div className="p-3 space-y-2">
        {buckets.map((b) => {
          const Icon = b.icon;
          const isOpen = open === b.key;
          const pageCount = Math.max(1, Math.ceil(b.items.length / ORG_PAGE));
          const pageItems = b.items.slice(subPage * ORG_PAGE, subPage * ORG_PAGE + ORG_PAGE);
          return (
            <div key={b.key} className="rounded-xl overflow-hidden" style={{ border: `0.5px solid ${isOpen ? PAL.amber : PAL.border}`, background: isOpen ? amberWash(6) : PAL.paper }}>
              <button onClick={() => toggleOpen(b.key)} className="w-full flex items-center gap-3 px-3 py-2.5 text-left transition-colors">
                <span className="inline-flex items-center justify-center rounded-lg shrink-0" style={{ width: 32, height: 32, background: `color-mix(in srgb, ${b.color} 14%, #FFFFFF)` }}>
                  <Icon className="size-4" style={{ color: b.color }} />
                </span>
                <span className="text-sm font-medium flex-1" style={{ color: PAL.navy }}>
                  {b.label}
                </span>
                <span className="text-xl font-semibold tabular-nums leading-none" style={{ fontFamily: SERIF, color: isOpen ? PAL.amber : PAL.navy }}>
                  {b.items.length}
                </span>
              </button>
              {isOpen && (
                <div style={{ borderTop: `0.5px solid ${PAL.border}` }}>
                  {b.items.length === 0 ? (
                    <div className="px-3 py-2 text-[11px]" style={{ color: PAL.muted }}>
                      Nothing here yet.
                    </div>
                  ) : (
                    <>
                      <ul>
                        {pageItems.map((it) => (
                          <li key={it.id}>
                            <button onClick={() => onOpenAsset(it.id)} className="w-full text-left px-3 py-1.5 text-[11px] truncate transition-colors hover:bg-black/5" style={{ color: PAL.navy }} title={it.title}>
                              {it.title}
                            </button>
                          </li>
                        ))}
                      </ul>
                      {pageCount > 1 && (
                        <div className="flex items-center justify-between px-3 py-1.5" style={{ borderTop: `0.5px solid ${PAL.border}` }}>
                          <button onClick={() => setSubPage((p) => Math.max(0, p - 1))} disabled={subPage === 0} className="text-[11px] disabled:opacity-40" style={{ color: PAL.amber }}>
                            ‹ Prev
                          </button>
                          <span className="text-[10px] tabular-nums" style={{ color: PAL.muted }}>
                            {subPage + 1} / {pageCount}
                          </span>
                          <button onClick={() => setSubPage((p) => Math.min(pageCount - 1, p + 1))} disabled={subPage >= pageCount - 1} className="text-[11px] disabled:opacity-40" style={{ color: PAL.amber }}>
                            Next ›
                          </button>
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          );
        })}

        <div className="space-y-1.5 pt-1">
          <span className="text-[11px] font-medium" style={{ color: PAL.muted }}>
            Folders
          </span>
          {folders.map((f) => (
            <div key={f.id} className="flex items-center gap-2 rounded-lg px-2.5 py-2 transition-colors hover:bg-black/5" style={{ border: hairline }}>
              <span className="inline-flex items-center justify-center rounded-md shrink-0" style={{ width: 24, height: 24, background: amberWash(12) }}>
                <FolderIcon className="size-3.5" style={{ color: PAL.amber }} />
              </span>
              <button onClick={() => onApplyFolder(f.criteria)} className="flex-1 min-w-0 text-left" title="Apply this saved search">
                <div className="text-xs truncate font-medium" style={{ color: PAL.navy }}>
                  {f.name}
                </div>
                <div className="text-[10px]" style={{ color: PAL.muted }}>
                  {countForCriteria(f.criteria)} matching · saved search
                </div>
              </button>
              <button onClick={() => onDeleteFolder(f.id)} className="shrink-0" style={{ color: PAL.muted }} aria-label={`Delete ${f.name}`}>
                <X className="size-3.5" />
              </button>
            </div>
          ))}
          <button onClick={onSaveFolder} className="w-full flex items-center justify-center gap-1.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors" style={{ border: `1px dashed ${PAL.amber}`, color: PAL.amber, background: amberWash(5) }} title="Create a folder from your current search & filters">
            <FolderPlus className="size-3.5" /> New folder from this search
          </button>
        </div>
      </div>
    </div>
  );
}

function PendingRequests({ requests, onGrant }: { requests: AccessRequestRow[]; onGrant: (id: string) => void }) {
  if (requests.length === 0) return null;
  return (
    <div className="p-4 space-y-3" style={{ background: PAL.surface, border: `0.5px solid ${PAL.border}`, borderRadius: 8 }}>
      <div className="text-xs" style={{ color: PAL.muted }}>
        Pending access requests
      </div>
      {requests.map((r) => (
        <div key={r.id} className="flex items-center gap-3 text-sm">
          <span className="flex-1 truncate" style={{ color: PAL.navy }}>
            <span className="font-medium">{r.requesterName ?? r.requesterId}</span>
            <span style={{ color: PAL.muted }}> requested </span>
            <span className="font-medium">{r.assetTitle ?? r.assetId}</span>
          </span>
          <button onClick={() => onGrant(r.id)} className="px-3 py-1.5 text-xs font-medium hover:opacity-90 transition-opacity shrink-0" style={{ background: PAL.amber, color: '#FFFFFF', borderRadius: 8 }}>
            Approve
          </button>
        </div>
      ))}
    </div>
  );
}
