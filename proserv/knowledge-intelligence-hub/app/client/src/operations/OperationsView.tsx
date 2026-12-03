/**
 * Sanitize — the content manager's working surface, redesigned as a clean
 * two-stage flow:
 *
 *   Stage 1  Anonymize → a SANITIZED DOCUMENT ASSET
 *     The selected document is shown on the right with its sensitive spans
 *     highlighted IN CONTEXT (not a chip list, not a modal). A Minimum /
 *     Maximum toggle controls the anonymization:
 *       - Minimum: auto-detected standard PII, highlighted read-only.
 *       - Maximum: Minimum + the reviewer can click a highlight to keep/remove
 *         and select any text to add a custom redaction.
 *     A "Sanitized" view applies the redactions (solid blocks) — the sanitized
 *     document asset — with a Download action. Persisted via assets.redactions.
 *
 *   Stage 2  Framework (optional) → a few polished SLIDES
 *     Its own Minimum / Maximum GENERALIZATION toggle drives extractFramework;
 *     the result renders as a small in-app slide deck (title + one slide per
 *     stage) the user can page through and Download as PDF (print). The
 *     governed tag → "Approve & publish to knowledge base" makes the deck a
 *     reusable KB asset.
 *
 * A Sign-off tab is the partner's inbox: approve to publish, or return.
 */
import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import ReactMarkdown from 'react-markdown';
import type { Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  BarChart3,
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  ListChecks,
  ListFilter,
  Loader2,
  Lock,
  Plus,
  Save,
  Send,
  ShieldCheck,
  Sparkles,
  Tags,
  Undo2,
  UploadCloud,
  Wand2,
  X,
} from 'lucide-react';
import {
  extractFramework,
  fetchAsset,
  fetchQueue,
  fetchQueueFacets,
  fetchQueueSummary,
  fetchRedactionDoc,
  fetchSiblings,
  fetchSignoffQueue,
  fetchTaxonomyManager,
  finishReview,
  previewUrl,
  publishFramework,
  saveRedactions,
  setAssetCategory,
  signoffDecide,
  suggestClassification,
  type ClassificationSuggestion,
  type FrameworkResult,
  type GeneralizationLevel,
  type RedactionSpan,
  type SanitizeEntityType,
  type SiblingDoc,
  type FullTaxonomy,
} from '@/lib/returns';
import type {
  AssetDetail,
  QueueFacets,
  QueueRow,
  QueueSummary,
  RedactionBox,
  SignoffRow,
} from '@/shared/types';
import { dataMutated } from '@/lib/events';
import { ChevronHeader } from '@/shell/ChevronHeader';
import { AskChips } from '@/shared/AskChips';
import { DocumentViewer } from '@/shared/DocumentViewer';
import { artefactFor } from '@/shared/artefact';
import { Donut, type Slice } from '@/shared/Donut';
import { EmailComposer } from './EmailComposer';
import { TierBadge, StatusBadge, prettySource, entityColor, entityLabel } from '@/shared/badges';
import { PAL, SERIF, hairline, amberWash } from '@/shared/libraryTheme';

const ASK_QUESTIONS = [
  'How many assets are waiting for sanitization, by practice?',
  'How did the triage model route assets across clear-pass, human-review and dual-review?',
  'Which content types carry the most sensitive fields to redact?',
];

const ROUTE_META: Record<string, { label: string; color: string }> = {
  'dual-review': { label: 'Dual review', color: '#e11d48' },
  'human-review': { label: 'Review', color: '#d97706' },
  'clear-pass': { label: 'Auto-clear', color: '#16a34a' },
};

// Entity types redacted at MINIMUM anonymization — core identity / PII only.
// MAXIMUM additionally redacts financials, numbers, dates and competitors, so
// the two levels differ in how much of the document is struck out.
const MIN_REDACT_TYPES = new Set(['client_name', 'person_pii', 'project_codename']);

// Bracket tag applied per entity type when the redactions are "applied" to
// produce the sanitized document (used for the download + the framework input).
const ENTITY_TAG: Record<string, string> = {
  client_name: '[CLIENT]',
  person_pii: '[PERSON]',
  financials: '[FINANCIAL]',
  number: '[NUMBER]',
  date: '[DATE]',
  competitor: '[COMPANY]',
  project_codename: '[PROJECT]',
};

const ENTITY_TYPES: SanitizeEntityType[] = [
  'client_name',
  'person_pii',
  'financials',
  'number',
  'date',
  'competitor',
  'project_codename',
];

// Framework-generation templates (keys match the server's FRAMEWORK_TEMPLATES).
// Each shapes Stage-2 output into a recognizable section structure.
const FRAMEWORK_TEMPLATE_OPTIONS: [string, string][] = [
  ['', 'Auto (from content)'],
  // Strategy consulting
  ['growth_strategy', 'Growth Strategy'],
  ['market_entry', 'Market Entry'],
  ['cost_profit', 'Cost & Profit Optimization'],
  ['operating_model', 'Operating Model / Org'],
  ['ma_dd', 'M&A / Due Diligence'],
  ['digital_tech', 'Digital & Tech Transformation'],
  // Tech consulting engagements
  ['migration', 'Migration'],
  ['system_implementation', 'System Implementation'],
  ['app_modernization', 'Application Modernization'],
  ['project_plan', 'Project Plan'],
];

const TIER_OPTIONS: [string, string][] = [
  ['0', 'Tier 0 · Public'],
  ['1', 'Tier 1 · Internal'],
  ['2', 'Tier 2 · Confidential'],
  ['3', 'Tier 3 · Restricted'],
];

const FORMAT_OPTIONS: [string, string][] = [
  ['deck', 'Slide deck'],
  ['onepager', '1-page summary'],
];

// Classify stage reads the firm taxonomy live from the Taxonomy Manager store
// (/api/taxonomy-manager): Practice → Sub-practice, Industry → Sub-industry,
// and Geography. See classify helpers inside SanitizeWorkflow.

type Tab = 'review' | 'signoff';

export function OperationsView() {
  const [tab, setTab] = useState<Tab>('review');
  const [summary, setSummary] = useState<QueueSummary | null>(null);

  const loadSummary = useCallback(() => {
    void fetchQueueSummary().then(setSummary).catch(() => {});
  }, []);
  useEffect(() => {
    loadSummary();
    return dataMutated.subscribe(loadSummary);
  }, [loadSummary]);

  return (
    <div className="h-full flex flex-col">
      <ChevronHeader active="sanitize" />
      <div className="flex-1 min-h-0 overflow-y-auto">
        <div className="w-full max-w-[1600px] mx-auto px-4 sm:px-8 lg:px-12 py-8">
          <div
            className="p-5 sm:p-7 space-y-6"
            style={{
              background: PAL.paper,
              color: PAL.navy,
              borderRadius: 16,
              border: hairline,
              fontFamily: 'var(--font-sans)',
            }}
          >
            <header className="space-y-3">
              <div>
                <h1 className="text-2xl font-semibold" style={{ fontFamily: SERIF, color: PAL.navy }}>
                  Sanitize
                </h1>
                <p className="text-sm mt-1" style={{ color: PAL.muted }}>
                  Anonymize a document, then optionally distil a reusable framework — publish either for reuse.
                </p>
              </div>
              <AskChips questions={ASK_QUESTIONS} />
            </header>

            {/* Tabs */}
            <div className="flex items-center gap-1" style={{ borderBottom: hairline }}>
              <TabBtn active={tab === 'review'} onClick={() => setTab('review')}>
                Review queue
                {summary ? <Count n={summary.in_sanitization} /> : null}
              </TabBtn>
              <TabBtn active={tab === 'signoff'} onClick={() => setTab('signoff')}>
                Partner sign-off
                {summary && summary.pending_signoff > 0 ? (
                  <Count n={summary.pending_signoff} accent />
                ) : null}
              </TabBtn>
            </div>

            {tab === 'review' ? (
              <ReviewQueue onChange={loadSummary} />
            ) : (
              <SignoffInbox onChange={loadSummary} />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function TabBtn({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      className="relative flex items-center gap-2 px-1 pb-3 mr-6 text-sm font-medium transition-colors"
      style={{ color: active ? PAL.amber : PAL.muted }}
    >
      {children}
      {active && (
        <span
          className="absolute left-0 right-0 -bottom-px h-0.5 rounded-full"
          style={{ background: PAL.amber }}
        />
      )}
    </button>
  );
}

function Count({ n, accent }: { n: number; accent?: boolean }) {
  return (
    <span
      className="rounded-full px-1.5 py-0.5 text-[11px] font-semibold tabular-nums"
      style={{
        background: accent ? PAL.amber : PAL.track,
        color: accent ? '#FFFFFF' : PAL.muted,
      }}
    >
      {n}
    </span>
  );
}

// ============================================================================
// Review queue + filters + detail
// ============================================================================

// Client-side filters shared by the dropdown bar AND the pie charts (each chart
// slice toggles the matching filter). All filtering happens client-side over the
// full fetched queue so the charts, dropdowns and queue stay in lock-step.
type UploadedBucket = 'today' | 'd7' | 'd30' | 'd30plus';
type QFilters = {
  route?: string;
  tier?: number;
  contentType?: string;
  uploaded?: UploadedBucket;
  assignedToMe?: boolean;
};

// Reviewer assignment — a firm runs multiple sanitization admins in parallel,
// so each in-queue asset is assigned to one reviewer. "Assigned to me" lets the
// current admin work only their own set (for initial review or audit). Stable
// per asset id so assignments don't shuffle between loads.
const REVIEW_ADMINS = ['Emily Carter', 'Marcus Feldman', 'Priya Nair', 'Tomas Lindqvist'];
const ME = 'Emily Carter';
function qHash(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h;
}
function assigneeOf(r: QueueRow): string {
  return REVIEW_ADMINS[qHash(r.id) % REVIEW_ADMINS.length];
}

const UPLOADED_ORDER: UploadedBucket[] = ['today', 'd7', 'd30', 'd30plus'];
const UPLOADED_META: Record<UploadedBucket, { label: string; color: string }> = {
  today: { label: 'Today', color: '#2563eb' },
  d7: { label: 'Within 7 days', color: '#0891b2' },
  d30: { label: 'Within 30 days', color: '#5B7A6D' },
  d30plus: { label: 'Over 30 days', color: '#8b6f47' },
};
const TIER_META: Record<number, { label: string; color: string }> = {
  0: { label: 'Public', color: '#16a34a' },
  1: { label: 'Internal', color: '#0891b2' },
  2: { label: 'Confidential', color: '#d97706' },
  3: { label: 'Restricted', color: '#e11d48' },
};
const TYPE_COLORS = ['#1A2B4C', '#0891b2', '#8b6f47', '#5B7A6D', '#d97706', '#7c3aed', '#94a3b8'];
// Route order for the "Awaiting Review" breakdown + chart: Auto-clear first,
// Dual review (most complex) last.
const ROUTE_ORDER = ['clear-pass', 'human-review', 'dual-review'] as const;

function daysSince(iso: string | null): number | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  return (Date.now() - t) / 86_400_000;
}
function uploadedBucket(r: QueueRow): UploadedBucket | null {
  const d = daysSince(r.createdAt);
  if (d == null) return null;
  if (d < 1) return 'today';
  if (d <= 7) return 'd7';
  if (d <= 30) return 'd30';
  return 'd30plus';
}

/** The four distribution donuts under the Sanitize header. Each doubles as a
 *  filter; `pool` is the set they summarize (cross-filtered per dimension). */
function QueueCharts({
  routeSlices,
  typeSlices,
  tierSlices,
  uploadedSlices,
  filters,
  onToggle,
}: {
  routeSlices: Slice[];
  typeSlices: Slice[];
  tierSlices: Slice[];
  uploadedSlices: Slice[];
  filters: QFilters;
  onToggle: (dim: keyof QFilters, value: string) => void;
}) {
  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <Donut
        title="Suggested review type"
        slices={routeSlices}
        activeValue={filters.route}
        onSlice={(v) => onToggle('route', v)}
      />
      <Donut
        title="Type of document"
        slices={typeSlices}
        activeValue={filters.contentType}
        onSlice={(v) => onToggle('contentType', v)}
      />
      <Donut
        title="Sensitivity level"
        slices={tierSlices}
        activeValue={filters.tier != null ? String(filters.tier) : undefined}
        onSlice={(v) => onToggle('tier', v)}
      />
      <Donut
        title="Uploaded date"
        slices={uploadedSlices}
        activeValue={filters.uploaded}
        onSlice={(v) => onToggle('uploaded', v)}
      />
    </div>
  );
}

function ReviewQueue({ onChange }: { onChange: () => void }) {
  const [filters, setFilters] = useState<QFilters>({});
  const [facets, setFacets] = useState<QueueFacets | null>(null);
  const [queue, setQueue] = useState<QueueRow[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<AssetDetail | null>(null);

  const loadQueue = useCallback(async () => {
    // Fetch the full queue once; the charts, dropdowns and sections all filter
    // it client-side so they stay perfectly in sync.
    const rows = await fetchQueue({ status: 'all' });
    setQueue(rows);
    setSelectedId((cur) => {
      if (cur && rows.some((r) => r.id === cur)) return cur;
      return rows.find((r) => r.id === 'AST-NS-DECK')?.id ?? rows[0]?.id ?? null;
    });
  }, []);

  useEffect(() => {
    void fetchQueueFacets().then(setFacets).catch(() => {});
  }, []);
  useEffect(() => {
    void loadQueue();
    return dataMutated.subscribe(() => void loadQueue());
  }, [loadQueue]);

  const loadDetail = useCallback(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    // Opening an asset is read-only now — it no longer stamps review_started_at,
    // so selecting a doc does NOT move it out of "Uploaded Today".
    void fetchAsset(selectedId).then(setDetail).catch(() => {});
  }, [selectedId]);
  useEffect(loadDetail, [loadDetail]);

  // ---- Shared client-side filter predicate (skip one dimension for charts) ---
  const matches = useCallback(
    (r: QueueRow, except?: keyof QFilters) => {
      if (except !== 'route' && filters.route && (r.predictedRoute ?? 'human-review') !== filters.route)
        return false;
      if (except !== 'tier' && filters.tier != null && r.confidentialityTier !== filters.tier)
        return false;
      if (except !== 'contentType' && filters.contentType && (r.contentType ?? '') !== filters.contentType)
        return false;
      if (except !== 'uploaded' && filters.uploaded && uploadedBucket(r) !== filters.uploaded)
        return false;
      if (filters.assignedToMe && assigneeOf(r) !== ME) return false;
      return true;
    },
    [filters],
  );

  const toggle = useCallback((dim: keyof QFilters, value: string) => {
    setFilters((f) => {
      if (dim === 'tier') {
        const n = Number(value);
        return { ...f, tier: f.tier === n ? undefined : n };
      }
      const cur = f[dim] as string | undefined;
      return { ...f, [dim]: cur === value ? undefined : value };
    });
  }, []);

  // ---- Charts: distribution over the PENDING pool (not yet cleared), each
  // dimension cross-filtered by the OTHER active filters. -----------------
  const pending = useMemo(() => queue.filter((r) => r.lifecycleState !== 'cleared'), [queue]);
  const poolFor = useCallback(
    (dim: keyof QFilters) => pending.filter((r) => matches(r, dim)),
    [pending, matches],
  );

  const routeSlices: Slice[] = ROUTE_ORDER.map((rt) => ({
    value: rt,
    label: ROUTE_META[rt].label,
    color: ROUTE_META[rt].color,
    count: poolFor('route').filter((r) => (r.predictedRoute ?? 'human-review') === rt).length,
  }));
  const tierSlices: Slice[] = [0, 1, 2, 3].map((t) => ({
    value: String(t),
    label: `Tier ${t} · ${TIER_META[t].label}`,
    color: TIER_META[t].color,
    count: poolFor('tier').filter((r) => r.confidentialityTier === t).length,
  }));
  const uploadedSlices: Slice[] = UPLOADED_ORDER.map((b) => ({
    value: b,
    label: UPLOADED_META[b].label,
    color: UPLOADED_META[b].color,
    count: poolFor('uploaded').filter((r) => uploadedBucket(r) === b).length,
  }));
  const typeSlices: Slice[] = useMemo(() => {
    const counts = new Map<string, number>();
    for (const r of poolFor('contentType')) {
      const k = r.contentType ?? 'Unspecified';
      counts.set(k, (counts.get(k) ?? 0) + 1);
    }
    const entries = [...counts.entries()].sort((a, b) => b[1] - a[1]);
    const top = entries.slice(0, 6).map(([k, c], i) => ({
      value: k,
      label: k,
      color: TYPE_COLORS[i % TYPE_COLORS.length],
      count: c,
    }));
    if (entries.length > 6) {
      top.push({
        value: '__other__',
        label: 'Other',
        color: '#cbd5e1',
        count: entries.slice(6).reduce((s, [, c]) => s + c, 0),
      });
    }
    return top;
  }, [poolFor]);

  // ---- Sections: filtered queue grouped. "Uploaded Today" holds today's
  // uploads; every other pending (not-yet-cleared) asset is distributed into the
  // "Awaiting Review" breakdown by suggested route (Auto-clear → Review → Dual
  // review). Together they account for all pending assets. ------------------
  const filtered = queue.filter((r) => matches(r));
  const byCreatedDesc = (a: QueueRow, b: QueueRow) =>
    (b.createdAt ?? '').localeCompare(a.createdAt ?? '');
  const pendingRows = filtered.filter((r) => r.lifecycleState === 'in_sanitization');
  // A doc leaves "Uploaded Today" once it's been triaged (a category assigned
  // via the per-row toggle, or a redaction saved — both stamp reviewStartedAt).
  const isTriaged = (r: QueueRow) => !!r.reviewStartedAt;
  const uploadedToday = pendingRows
    .filter((r) => uploadedBucket(r) === 'today' && !isTriaged(r))
    .sort(byCreatedDesc);
  const awaiting = pendingRows.filter((r) => uploadedBucket(r) !== 'today' || isTriaged(r));
  const awaitingBy = (route: string) =>
    awaiting.filter((r) => (r.predictedRoute ?? 'human-review') === route).sort(byCreatedDesc);

  const handleCategory = useCallback(
    async (id: string, route: string) => {
      try {
        await setAssetCategory(id, route);
      } finally {
        await loadQueue();
      }
    },
    [loadQueue],
  );

  const sections: QueueGroup[] = [
    {
      key: 'today',
      title: 'Uploaded Today',
      color: '#2563eb',
      defaultOpen: true,
      emptyHint: 'No documents uploaded today.',
      rows: uploadedToday,
    },
    {
      key: 'aw-auto',
      title: 'Auto-clear',
      bandLabel: 'Awaiting Review',
      color: ROUTE_META['clear-pass'].color,
      emptyHint: 'Nothing to auto-clear.',
      rows: awaitingBy('clear-pass'),
    },
    {
      key: 'aw-human',
      title: 'Review',
      color: ROUTE_META['human-review'].color,
      emptyHint: 'Nothing needs single review.',
      rows: awaitingBy('human-review'),
    },
    {
      key: 'aw-dual',
      title: 'Dual review',
      color: ROUTE_META['dual-review'].color,
      emptyHint: 'Nothing needs dual review.',
      rows: awaitingBy('dual-review'),
    },
    {
      key: 'signoff',
      title: 'Awaiting sign-off',
      color: '#7c3aed',
      rows: filtered.filter((r) => r.lifecycleState === 'pending_signoff'),
    },
    {
      key: 'complete',
      title: 'Complete',
      color: '#16a34a',
      rows: filtered.filter((r) => r.lifecycleState === 'cleared'),
    },
  ];

  return (
    <div className="space-y-4">
      <QueueCharts
        routeSlices={routeSlices}
        typeSlices={typeSlices}
        tierSlices={tierSlices}
        uploadedSlices={uploadedSlices}
        filters={filters}
        onToggle={toggle}
      />

      <QueueFilterBar filters={filters} facets={facets} onChange={setFilters} />

      <div className="grid grid-cols-1 lg:grid-cols-[300px_1fr] gap-6">
        <QueueSections
          groups={sections}
          selectedId={selectedId}
          onSelect={setSelectedId}
          onCategory={handleCategory}
        />

        {detail ? (
          <ReviewPanel detail={detail} onLocalChange={setDetail} onCommitted={onChange} />
        ) : (
          <div
            className="p-12 text-sm text-center"
            style={{ background: PAL.surface, border: hairline, borderRadius: 12, color: PAL.muted }}
          >
            Select a document to review.
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * A lean bar for MANAGING the review queue — triage route, tier, and content
 * type (the fixed sections replace the old Status dropdown). Narrows within all
 * four sections. Distinct from the framework-generation Template/Tier/Format
 * parameters in the Framework step.
 */
function QueueFilterBar({
  filters,
  facets,
  onChange,
}: {
  filters: QFilters;
  facets: QueueFacets | null;
  onChange: (f: QFilters) => void;
}) {
  const set = (patch: Partial<QFilters>) => onChange({ ...filters, ...patch });
  const hasExtra =
    filters.route || filters.tier != null || filters.contentType || filters.uploaded || filters.assignedToMe;
  const mine = !!filters.assignedToMe;
  return (
    <div
      className="p-4 space-y-3"
      style={{ background: PAL.surface, border: hairline, borderRadius: 12 }}
    >
      {/* Primary control — work only the assets assigned to you */}
      <div className="flex flex-wrap items-center gap-3">
        <button
          onClick={() => set({ assignedToMe: mine ? undefined : true })}
          className="inline-flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl transition-colors"
          style={{
            background: mine ? amberWash(10) : PAL.paper,
            border: `1px solid ${mine ? PAL.amber : PAL.border}`,
          }}
          title="Show only the assets assigned to you for review or audit"
        >
          <span
            className="inline-flex items-center justify-center rounded-lg text-[11px] font-semibold"
            style={{ width: 30, height: 30, background: mine ? PAL.amber : PAL.track, color: mine ? '#fff' : PAL.muted }}
          >
            {ME.split(' ').map((w) => w[0]).join('')}
          </span>
          <span className="text-left leading-tight">
            <span className="block text-sm font-semibold" style={{ color: mine ? PAL.amber : PAL.navy }}>
              Assigned to me
            </span>
            <span className="block text-[11px]" style={{ color: PAL.muted }}>
              {mine ? 'Showing your review set' : `Filter to ${ME}'s queue`}
            </span>
          </span>
          {mine ? <Check className="size-4" style={{ color: PAL.amber }} /> : null}
        </button>
        <span className="text-[11px]" style={{ color: PAL.muted }}>
          Multiple reviewers work the queue in parallel — filter to your own for initial review or audit.
        </span>
      </div>

      {/* Secondary filters */}
      <div className="flex flex-wrap items-center gap-2 pt-1" style={{ borderTop: hairline }}>
      <span
        className="inline-flex items-center gap-1.5 text-[11px] font-medium mt-2"
        style={{ color: PAL.muted }}
      >
        <ListFilter className="size-3.5" /> Filter queue
      </span>
      <Select
        value={filters.route ?? ''}
        placeholder="Any review type"
        onChange={(v) => set({ route: v || undefined })}
        options={[
          ['clear-pass', 'Auto-clear'],
          ['human-review', 'Review'],
          ['dual-review', 'Dual review'],
        ]}
      />
      <Select
        value={filters.tier != null ? String(filters.tier) : ''}
        placeholder="Any tier"
        onChange={(v) => set({ tier: v ? Number(v) : undefined })}
        options={[
          ['0', 'Tier 0 Public'],
          ['1', 'Tier 1 Internal'],
          ['2', 'Tier 2 Confidential'],
          ['3', 'Tier 3 Restricted'],
        ]}
      />
      <Select
        value={filters.contentType ?? ''}
        placeholder="Any type"
        onChange={(v) => set({ contentType: v || undefined })}
        options={(facets?.contentTypes ?? []).map((c) => [c, c] as [string, string])}
      />
      <Select
        value={filters.uploaded ?? ''}
        placeholder="Any upload date"
        onChange={(v) => set({ uploaded: (v || undefined) as UploadedBucket | undefined })}
        options={[
          ['today', 'Uploaded today'],
          ['d7', 'Uploaded within 7 days'],
          ['d30', 'Uploaded within 30 days'],
          ['d30plus', 'Uploaded over 30 days'],
        ]}
      />
      {hasExtra && (
        <button
          onClick={() => onChange({})}
          className="text-xs inline-flex items-center gap-1"
          style={{ color: PAL.muted }}
        >
          <X className="size-3" /> Clear
        </button>
      )}
      </div>
    </div>
  );
}

function Select({
  value,
  onChange,
  options,
  placeholder,
}: {
  value: string;
  onChange: (v: string) => void;
  options: [string, string][];
  placeholder?: string;
}) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="px-2.5 py-1.5 text-xs outline-none transition-colors"
      style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
    >
      {placeholder != null && <option value="">{placeholder}</option>}
      {options.map(([v, l]) => (
        <option key={v} value={v}>
          {l}
        </option>
      ))}
    </select>
  );
}

type QueueGroup = {
  key: string;
  title: string;
  color: string;
  rows: QueueRow[];
  defaultOpen?: boolean;
  emptyHint?: string;
  /** Optional caption rendered above this section — used to head the group of
   *  route sub-sections with a single "Awaiting Review" band. */
  bandLabel?: string;
};

/**
 * The review queue as fixed collapsible sections, top-to-bottom:
 * Uploaded Today → New → In review → Awaiting sign-off → Complete. Every
 * section is expandable via its header chevron; "Uploaded Today" and "New" are
 * pinned at the top and open by default, the rest are collapsed by default.
 */
function QueueSections({
  groups,
  selectedId,
  onSelect,
  onCategory,
}: {
  groups: QueueGroup[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onCategory: (id: string, route: string) => void;
}) {
  // Tracks explicit user toggles; sections fall back to their defaultOpen until touched.
  const [open, setOpen] = useState<Record<string, boolean>>({});
  return (
    <div className="space-y-2">
      {groups.map((g) => {
        const expanded = g.key in open ? open[g.key] : !!g.defaultOpen;
        return (
          <Fragment key={g.key}>
            {g.bandLabel && (
              <div
                className="px-1 pt-1.5 pb-0.5 text-[10px] font-semibold uppercase tracking-wide"
                style={{ color: PAL.muted }}
              >
                {g.bandLabel}
              </div>
            )}
          <div
            className="overflow-hidden"
            style={{ background: PAL.surface, border: hairline, borderRadius: 8 }}
          >
            <button
              type="button"
              onClick={() => setOpen((o) => ({ ...o, [g.key]: !expanded }))}
              className="w-full flex items-center gap-2 px-3 py-2 text-left transition-colors cursor-pointer"
            >
              <ChevronRight
                className="size-3.5 shrink-0 transition-transform"
                style={{ color: PAL.muted, transform: expanded ? 'rotate(90deg)' : 'none' }}
              />
              <span className="size-2 rounded-full shrink-0" style={{ background: g.color }} />
              <span
                className="text-xs font-semibold"
                style={{ color: g.defaultOpen ? PAL.navy : PAL.muted }}
              >
                {g.title}
              </span>
              <span
                className="ml-auto rounded-full px-1.5 py-0.5 text-[10px] font-semibold tabular-nums"
                style={{ background: PAL.track, color: PAL.muted }}
              >
                {g.rows.length}
              </span>
            </button>
            {expanded && (
              <div className="p-1.5 space-y-1" style={{ borderTop: hairline }}>
                {g.rows.length > 0 ? (
                  g.rows.map((r) => (
                    <QueueRowCard
                      key={r.id}
                      row={r}
                      selected={r.id === selectedId}
                      onClick={() => onSelect(r.id)}
                      onCategory={(route) => onCategory(r.id, route)}
                    />
                  ))
                ) : (
                  <div className="text-xs px-2 py-2" style={{ color: PAL.muted }}>
                    {g.emptyHint ?? 'Nothing here.'}
                  </div>
                )}
              </div>
            )}
          </div>
          </Fragment>
        );
      })}
    </div>
  );
}

function QueueRowCard({
  row,
  selected,
  onClick,
  onCategory,
}: {
  row: QueueRow;
  selected: boolean;
  onClick: () => void;
  onCategory: (route: string) => void;
}) {
  const route = ROUTE_META[row.predictedRoute ?? 'human-review'];
  const entities =
    (row.countPersonPii ?? 0) +
    (row.countClientName ?? 0) +
    (row.countFinancials ?? 0) +
    (row.countProjectCodename ?? 0);
  // The per-row category toggle only applies to pending (in-sanitization) docs —
  // cleared / sign-off docs are terminal. A doc still in the Uploaded Today inbox
  // (uploaded today, not yet triaged) shows a "Move to…" placeholder; assigning a
  // category moves it into the matching Awaiting Review section.
  const pending = row.lifecycleState === 'in_sanitization';
  const inInbox = pending && uploadedBucket(row) === 'today' && !row.reviewStartedAt;
  return (
    <div
      className="rounded-lg transition-colors"
      style={{
        background: selected ? amberWash(8) : 'transparent',
        boxShadow: selected ? `inset 2px 0 0 ${PAL.amber}` : 'none',
      }}
    >
      <button onClick={onClick} className="w-full text-left px-3 pt-2.5 pb-1.5">
        <div className="flex items-start gap-2">
          <FileText className="size-3.5 mt-0.5 shrink-0" style={{ color: PAL.muted }} />
          <div className="min-w-0 flex-1">
            <div
              className="text-sm font-medium leading-tight line-clamp-2"
              style={{ color: PAL.navy }}
            >
              {row.title}
            </div>
            <div className="flex items-center gap-2 mt-1 text-[11px]" style={{ color: PAL.muted }}>
              {row.lifecycleState === 'cleared' ? (
                <span className="inline-flex items-center gap-1" style={{ color: '#16a34a' }}>
                  <Check className="size-3" /> Published
                </span>
              ) : row.lifecycleState === 'pending_signoff' ? (
                <span style={{ color: '#7c3aed' }}>Awaiting sign-off</span>
              ) : (
                <span style={{ color: route.color }}>{route.label}</span>
              )}
              {pending && <TriageSignal row={row} />}
              <TierBadge tier={row.confidentialityTier} />
              {entities > 0 && pending && <span>{entities} fields</span>}
            </div>
          </div>
        </div>
      </button>
      {pending && (
        <div className="flex items-center gap-1.5 px-3 pb-2 pl-8">
          <span className="text-[10px] shrink-0" style={{ color: PAL.muted }}>
            {inInbox ? 'Move to' : 'Category'}
          </span>
          <select
            value={inInbox ? '' : (row.predictedRoute ?? 'human-review')}
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => {
              e.stopPropagation();
              if (e.target.value) onCategory(e.target.value);
            }}
            className="text-[11px] px-1.5 py-0.5 outline-none"
            style={{ background: PAL.surface, border: hairline, borderRadius: 6, color: PAL.navy }}
          >
            {inInbox && <option value="">Awaiting Review…</option>}
            <option value="clear-pass">Auto-clear</option>
            <option value="human-review">Review</option>
            <option value="dual-review">Dual review</option>
          </select>
        </div>
      )}
    </div>
  );
}

// Triage signal — where the route came from: the ML model (with its
// confidence), an auto-clear recommendation, or a provisional rule while the
// real-time model scores the document.
const AI_TIER_LABEL = ['Public', 'Internal', 'Confidential', 'Restricted'];
function TriageSignal({ row }: { row: QueueRow }) {
  const tierHint = row.aiTier != null ? ` · AI tier: ${AI_TIER_LABEL[row.aiTier] ?? row.aiTier}` : '';
  if (row.scoredBy === 'rule' && row.routeConfidence == null)
    return <span title="Rule-based route — the ML model is scoring this document">provisional</span>;
  if (row.routeConfidence == null) return null;
  const pct = Math.round(row.routeConfidence * 100);
  if (row.autoClear && row.predictedRoute === 'clear-pass')
    return (
      <span
        className="px-1.5 rounded-full font-semibold"
        style={{ background: 'color-mix(in srgb, #16a34a 14%, white)', color: '#15803d' }}
        title={`ML model: clear-pass at ${pct}% confidence — approve to publish${tierHint}`}
      >
        Auto-clear · {pct}%
      </span>
    );
  return <span title={`ML model confidence for this route${tierHint}`}>ML {pct}%</span>;
}

// ============================================================================
// Review panel — title + two-stage workflow + finish actions + history
// ============================================================================

function ReviewPanel({
  detail,
  onLocalChange,
  onCommitted,
}: {
  detail: AssetDetail;
  onLocalChange: (d: AssetDetail) => void;
  onCommitted: () => void;
}) {
  const [composerOpen, setComposerOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  const cleared = detail.lifecycleState === 'cleared';
  const pending = detail.lifecycleState === 'pending_signoff';

  // Auto-recommendation — so a reviewer knows where to start: a restriction tier,
  // the sanitization depth (Minimum vs Maximum), and whether dual review applies.
  const recTier = detail.confidentialityTier ?? 1;
  const nEntities = detail.detectedEntities?.length ?? 0;
  const recLevel: 'Minimum' | 'Maximum' = recTier >= 2 || nEntities >= 12 ? 'Maximum' : 'Minimum';
  const recDual = detail.predictedRoute === 'dual-review' || recTier === 3;
  const TIER_NAMES = ['Public', 'Internal', 'Confidential', 'Restricted'];
  const recTierName = TIER_NAMES[recTier] ?? '';
  const recReason = recDual
    ? `Tier ${recTier} sensitivity with ${nEntities} identifiers — two approvers required`
    : recLevel === 'Maximum'
      ? `Confidential content (${nEntities} identifiers incl. financials) — generalize aggressively`
      : `Standard internal content (${nEntities} identifiers) — light-touch redaction`;

  async function finish(route: 'publish' | 'signoff') {
    setBusy(route);
    try {
      await finishReview(detail.id, route);
      dataMutated.emit();
      onLocalChange(await fetchAsset(detail.id));
      onCommitted();
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-5">
      {/* Title + actions */}
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="text-base font-semibold leading-tight" style={{ color: PAL.navy }}>
            {detail.title}
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs" style={{ color: PAL.muted }}>
            <StatusBadge status={detail.lifecycleState} />
            <TierBadge tier={detail.confidentialityTier} />
            {detail.sourceSystem && <span>{prettySource(detail.sourceSystem)}</span>}
            {detail.engagementName && <span>{detail.engagementName}</span>}
          </div>
        </div>
        <button
          onClick={() => setComposerOpen(true)}
          className="shrink-0 inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium transition-colors"
          style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
          title="Email the owning partner to review this asset"
        >
          <Send className="size-3.5" /> Nudge owner
        </button>
      </div>

      {/* Auto-recommendation — where to start for this asset */}
      {!cleared && !pending && (
        <div
          className="rounded-xl p-3.5 flex flex-wrap items-center gap-x-3 gap-y-2"
          style={{ background: amberWash(7), border: `1px solid color-mix(in srgb, ${PAL.amber} 35%, transparent)` }}
        >
          <span
            className="text-[10px] font-semibold uppercase tracking-wide px-2 py-1 rounded-md shrink-0"
            style={{ background: PAL.amber, color: '#fff', letterSpacing: '0.05em' }}
          >
            Recommended
          </span>
          <span className="text-sm" style={{ color: PAL.navy }}>
            Restrict at <strong>Tier {recTier} · {recTierName}</strong> · apply{' '}
            <strong>{recLevel}</strong> sanitization
            {recDual && (
              <>
                {' '}
                · <strong style={{ color: '#e11d48' }}>Dual review required</strong>
              </>
            )}
          </span>
          <span className="text-[11px] w-full sm:w-auto" style={{ color: PAL.muted }}>
            {recReason}
          </span>
        </div>
      )}

      {/* The two-stage sanitize workflow (Stage 1 anonymize → Stage 2 framework) */}
      {!cleared && !pending && (
        <SanitizeWorkflow
          assetId={detail.id}
          title={detail.title}
          assetFormat={detail.format}
          assetContentType={detail.contentType}
          assetPractice={detail.practice}
          assetIndustry={detail.industry}
          assetGeography={detail.geography}
          redactionBoxCoords={detail.redactionBoxCoords}
          beforePreviewUri={detail.beforePreviewUri}
          previewUri={detail.previewUri}
        />
      )}

      {/* Finish the review: publish the sanitized document, or route for sign-off */}
      {!cleared && !pending && (
        <div className="flex flex-wrap items-center gap-3 pt-4" style={{ borderTop: hairline }}>
          <button
            onClick={() => finish('publish')}
            disabled={busy != null}
            className="inline-flex items-center gap-2 px-5 py-2.5 text-sm font-medium hover:opacity-90 disabled:opacity-60 transition-opacity"
            style={{ background: PAL.amber, color: '#FFFFFF', borderRadius: 8 }}
          >
            {busy === 'publish' ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
            Publish sanitized document
          </button>
          <button
            onClick={() => finish('signoff')}
            disabled={busy != null}
            className="inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium disabled:opacity-60 transition-colors"
            style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
          >
            {busy === 'signoff' ? <Loader2 className="size-4 animate-spin" /> : <ShieldCheck className="size-4" />}
            Send for partner sign-off
          </button>
        </div>
      )}

      {pending && (
        <div
          className="rounded-lg border px-4 py-3 text-sm flex items-center gap-2"
          style={{
            borderColor: 'color-mix(in oklch, #7c3aed 30%, transparent)',
            background: 'color-mix(in oklch, #7c3aed 8%, transparent)',
            color: '#7c3aed',
          }}
        >
          <ShieldCheck className="size-4" />
          Waiting on partner sign-off. It becomes discoverable once approved in the Partner sign-off tab.
        </div>
      )}

      {cleared && (
        <div className="inline-flex items-center gap-2 text-sm" style={{ color: '#16a34a' }}>
          <Check className="size-4" /> Published. The sanitized version is discoverable.
        </div>
      )}

      {/* Audit trail */}
      {detail.aiAuditTrail.length > 0 && (
        <details style={{ background: PAL.surface, border: hairline, borderRadius: 12 }}>
          <summary className="cursor-pointer select-none px-4 py-3 text-xs" style={{ color: PAL.muted }}>
            History <span className="font-normal">({detail.aiAuditTrail.length})</span>
          </summary>
          <ul className="space-y-2 text-sm px-4 pb-4">
            {detail.aiAuditTrail.map((a, i) => (
              <li key={i} className="flex items-start gap-2">
                <ChevronRight className="size-3.5 mt-0.5 shrink-0" style={{ color: PAL.muted }} />
                <span className="flex-1">
                  <span style={{ color: PAL.navy }}>{a.notes ?? a.action.replace(/_/g, ' ')}</span>
                  <span style={{ color: PAL.muted }}> · {a.by}</span>
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}

      {composerOpen && (
        <EmailComposer
          assetId={detail.id}
          onClose={() => setComposerOpen(false)}
          onSent={() => {
            dataMutated.emit();
            void fetchAsset(detail.id).then(onLocalChange);
          }}
        />
      )}
    </div>
  );
}

// ============================================================================
// Two-stage sanitize workflow
// ============================================================================

type Segment = { start: number; end: number; text: string; spanIdx: number | null };

/** Split the doc text into plain + highlighted segments from sorted spans. */
function buildSegments(docText: string, spans: RedactionSpan[]): Segment[] {
  const out: Segment[] = [];
  let cursor = 0;
  spans.forEach((s, spanIdx) => {
    if (s.start < cursor || s.start >= s.end) return; // skip overlaps / empties
    if (s.start > cursor) {
      out.push({ start: cursor, end: s.start, text: docText.slice(cursor, s.start), spanIdx: null });
    }
    out.push({ start: s.start, end: s.end, text: docText.slice(s.start, s.end), spanIdx });
    cursor = s.end;
  });
  if (cursor < docText.length) {
    out.push({ start: cursor, end: docText.length, text: docText.slice(cursor), spanIdx: null });
  }
  return out;
}

/** Map a DOM selection endpoint back to a character offset into docText. */
function absOffset(node: Node | null, offset: number): number | null {
  let el: HTMLElement | null =
    node && node.nodeType === Node.TEXT_NODE ? node.parentElement : (node as HTMLElement | null);
  while (el && el.dataset?.start === undefined) el = el.parentElement;
  if (!el || el.dataset?.start === undefined) return null;
  return parseInt(el.dataset.start, 10) + offset;
}

/** Apply the reviewer's redactions to produce the sanitized text (typed tags). */
function toSanitizedText(docText: string, spans: RedactionSpan[]): string {
  const sorted = [...spans]
    .filter((s) => s.redact && s.end > s.start)
    .sort((a, b) => a.start - b.start);
  let out = '';
  let cursor = 0;
  for (const s of sorted) {
    if (s.start < cursor) continue; // skip overlaps
    out += docText.slice(cursor, s.start) + (ENTITY_TAG[s.entityType] ?? '[REDACTED]');
    cursor = s.end;
  }
  out += docText.slice(cursor);
  return out;
}

function downloadTextFile(filename: string, text: string) {
  const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * Visual (image-based) redaction preview for Stage 1. Renders the page image
 * with detected regions — charts, figures, tables — as boxes. In "Highlights"
 * the regions are colored outlines (hover for the type); in "Sanitized" the
 * redacted regions are blacked out. Demonstrates that sanitization reaches
 * visual content in a PDF, not just the text.
 */
function VisualRedactionDoc({
  pages,
  page,
  onPageChange,
  boxes,
  redacted,
  sanitized,
  interactive,
  onToggle,
}: {
  /** One image URL per page (page 1 first). */
  pages: string[];
  /** 1-based current page. */
  page: number;
  onPageChange: (p: number) => void;
  boxes: RedactionBox[];
  redacted: boolean[];
  sanitized: boolean;
  interactive: boolean;
  onToggle: (i: number) => void;
}) {
  const pageCount = Math.max(1, pages.length);
  const cur = Math.min(Math.max(1, page), pageCount);
  const imageUrl = pages[cur - 1] ?? pages[0];
  return (
    <div
      className="flex flex-col items-stretch gap-3 p-4"
      style={{ background: PAL.surface, border: hairline, borderRadius: 8 }}
    >
      {pageCount > 1 && (
        <div className="flex items-center justify-center gap-3 text-sm">
          <button
            type="button"
            onClick={() => onPageChange(cur - 1)}
            disabled={cur <= 1}
            className="rounded-md border px-2.5 py-1 text-xs font-medium disabled:opacity-40 disabled:cursor-not-allowed hover:bg-black/5 transition-colors"
            style={{ borderColor: PAL.border, color: PAL.navy }}
          >
            ← Prev
          </button>
          <span className="tabular-nums" style={{ color: PAL.muted }}>
            Page {cur} of {pageCount}
          </span>
          <button
            type="button"
            onClick={() => onPageChange(cur + 1)}
            disabled={cur >= pageCount}
            className="rounded-md border px-2.5 py-1 text-xs font-medium disabled:opacity-40 disabled:cursor-not-allowed hover:bg-black/5 transition-colors"
            style={{ borderColor: PAL.border, color: PAL.navy }}
          >
            Next →
          </button>
        </div>
      )}
      <div className="flex items-start justify-center">
      <div className="relative w-full max-w-2xl shadow-sm rounded-lg overflow-hidden bg-white">
        <img src={imageUrl} alt={`Document page ${cur} of ${pageCount}`} className="w-full block" />
        {boxes.map((b, i) => {
          // Only draw boxes that belong to the page currently shown; keep the
          // original index `i` so redacted[]/onToggle stay aligned across pages.
          if ((b.page ?? 1) !== cur) return null;
          const isRedacted = redacted[i] ?? true;
          const color = entityColor(b.entity_type);
          const common: React.CSSProperties = {
            left: `${b.x * 100}%`,
            top: `${b.y * 100}%`,
            width: `${b.w * 100}%`,
            height: `${b.h * 100}%`,
            borderRadius: 2,
            cursor: interactive ? 'pointer' : 'default',
          };
          // Published view: redacted regions are blacked out; kept regions show through.
          if (sanitized) {
            if (!isRedacted) {
              return interactive ? (
                <span
                  key={i}
                  onClick={() => onToggle(i)}
                  className="absolute"
                  style={{ ...common, border: `1px dashed ${color}` }}
                  title={`${entityLabel(b.entity_type)} · kept`}
                />
              ) : null;
            }
            return (
              <span
                key={i}
                onClick={interactive ? () => onToggle(i) : undefined}
                className="absolute"
                style={{ ...common, background: '#11161f' }}
                title={entityLabel(b.entity_type)}
              />
            );
          }
          // Highlights view: colored outline + hover label; dimmed if kept.
          return (
            <span
              key={i}
              onClick={interactive ? () => onToggle(i) : undefined}
              className="absolute group"
              style={{
                ...common,
                border: `2px solid ${color}`,
                background: `${color}26`,
                opacity: isRedacted ? 1 : 0.4,
              }}
              title={`${entityLabel(b.entity_type)}${
                interactive ? ` · click to ${isRedacted ? 'keep' : 'redact'}` : ''
              }`}
            >
              <span
                className="absolute -top-5 left-0 whitespace-nowrap rounded px-1 text-[10px] font-medium opacity-0 group-hover:opacity-100 transition-opacity z-10"
                style={{ background: color, color: '#fff' }}
              >
                {entityLabel(b.entity_type)}
              </span>
            </span>
          );
        })}
      </div>
      </div>
    </div>
  );
}

type AnonMode = 'min' | 'max';
type DocView = 'review' | 'sanitized';
type Medium = 'text' | 'visual';

function SanitizeWorkflow({
  assetId,
  title,
  assetFormat,
  assetContentType,
  assetPractice,
  assetIndustry,
  assetGeography,
  redactionBoxCoords,
  beforePreviewUri,
  previewUri,
}: {
  assetId: string;
  title: string;
  assetFormat: string | null;
  assetContentType: string | null;
  assetPractice: string | null;
  assetIndustry: string | null;
  assetGeography: string | null;
  redactionBoxCoords: RedactionBox[];
  beforePreviewUri: string | null;
  previewUri: string | null;
}) {
  // Stage 1 — anonymize
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [docText, setDocText] = useState('');
  const [spans, setSpans] = useState<RedactionSpan[]>([]);
  const [mode, setMode] = useState<AnonMode>('min');
  const [docView, setDocView] = useState<DocView>('review');
  // Docs with their own page render (the curated demo docs) default to the
  // Document view; others default to Text. Both toggles are always available.
  const hasOwnRender =
    !!beforePreviewUri && beforePreviewUri.includes('_before') && redactionBoxCoords.length > 0;
  const [medium, setMedium] = useState<Medium>(hasOwnRender ? 'visual' : 'text');
  const [dirty, setDirty] = useState(false);
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);
  const [picker, setPicker] = useState<{ start: number; end: number; x: number; y: number } | null>(
    null,
  );
  const bodyRef = useRef<HTMLDivElement>(null);

  // Visual regions on the page render (charts, figures, tables); boxRedact[i]
  // is whether region i is blacked out. Toggled in Maximum mode.
  const artefact = useMemo(
    () =>
      artefactFor({
        format: assetFormat,
        contentType: assetContentType,
        title,
        redactionBoxCoords,
        beforePreviewUri,
        previewUri,
      }),
    [assetFormat, assetContentType, title, redactionBoxCoords, beforePreviewUri, previewUri],
  );
  const [boxRedact, setBoxRedact] = useState<boolean[]>([]);
  // 1-based current page of the Document view (multi-page renders).
  const [visualPage, setVisualPage] = useState(1);
  useEffect(() => {
    setBoxRedact(artefact.boxes.map(() => true));
    setVisualPage(1);
  }, [artefact]);
  const toggleBox = useCallback(
    (i: number) => {
      if (mode !== 'max') return;
      setBoxRedact((prev) => prev.map((v, idx) => (idx === i ? !v : v)));
    },
    [mode],
  );
  const chartBoxCount = artefact.boxes.filter((b) => b.entity_type === 'chart').length;
  // Minimum: only core identity boxes (client/people/codename). Maximum: every
  // detected region (financials, chart value labels, numbers, dates) plus the
  // reviewer's per-box toggles. Mirrors the text view so the levels differ.
  const effectiveBoxRedact = useMemo(
    () =>
      artefact.boxes.map((b, i) =>
        mode === 'max' ? boxRedact[i] ?? true : MIN_REDACT_TYPES.has(b.entity_type),
      ),
    [artefact.boxes, boxRedact, mode],
  );
  const visualRedactCount = effectiveBoxRedact.filter(Boolean).length;

  // Load the document + auto-detected spans when the asset changes.
  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);
    setMode('min');
    setDocView('review');
    setMedium(hasOwnRender ? 'visual' : 'text');
    setPicker(null);
    fetchRedactionDoc(assetId)
      .then((d) => {
        if (!alive) return;
        setDocText(d.docText);
        setSpans([...d.spans].sort((a, b) => a.start - b.start));
        setSaved(d.saved);
        setDirty(!d.saved); // a fresh auto-detected set can be persisted
      })
      .catch((e: Error) => {
        if (!alive) return;
        setError(
          e.message.includes('422')
            ? 'No extractable text for this document — upload a text-based PDF to anonymize it.'
            : `Could not open the document: ${e.message}`,
        );
      })
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [assetId]);

  // Minimum vs Maximum anonymization: Minimum redacts only core identity/PII
  // (names, client, codename); Maximum redacts everything detected (financials,
  // numbers, dates, competitors) plus honors the reviewer's per-span toggles.
  // Manual redactions always apply. This makes the two levels visibly different.
  const effectiveSpans = useMemo(
    () =>
      spans.map((s) => ({
        ...s,
        redact:
          mode === 'max'
            ? s.redact
            : s.source === 'manual' || MIN_REDACT_TYPES.has(s.entityType),
      })),
    [spans, mode],
  );
  const segments = useMemo(() => buildSegments(docText, effectiveSpans), [docText, effectiveSpans]);
  const redactCount = effectiveSpans.filter((s) => s.redact).length;

  const toggle = useCallback(
    (idx: number) => {
      if (mode !== 'max') return;
      setSpans((prev) => prev.map((s, i) => (i === idx ? { ...s, redact: !s.redact } : s)));
      setDirty(true);
      setSaved(false);
    },
    [mode],
  );

  const onMouseUp = useCallback(() => {
    if (mode !== 'max' || docView !== 'review') return;
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || sel.rangeCount === 0) {
      setPicker(null);
      return;
    }
    const range = sel.getRangeAt(0);
    if (!bodyRef.current?.contains(range.commonAncestorContainer)) return;
    const a = absOffset(sel.anchorNode, sel.anchorOffset);
    const b = absOffset(sel.focusNode, sel.focusOffset);
    if (a == null || b == null) return;
    let start = Math.min(a, b);
    let end = Math.max(a, b);
    while (start < end && /\s/.test(docText[start])) start++;
    while (end > start && /\s/.test(docText[end - 1])) end--;
    if (end <= start) {
      setPicker(null);
      return;
    }
    const rect = range.getBoundingClientRect();
    setPicker({ start, end, x: rect.left + rect.width / 2, y: rect.top });
  }, [mode, docView, docText]);

  const addManual = useCallback(
    (entityType: SanitizeEntityType) => {
      if (!picker) return;
      const { start, end } = picker;
      setSpans((prev) => {
        const kept = prev.filter((s) => !(start < s.end && end > s.start));
        const next: RedactionSpan[] = [
          ...kept,
          { start, end, entityType, text: docText.slice(start, end), redact: true, source: 'manual' },
        ];
        next.sort((x, y) => x.start - y.start);
        return next;
      });
      setDirty(true);
      setSaved(false);
      setPicker(null);
      window.getSelection()?.removeAllRanges();
    },
    [picker, docText],
  );

  async function save() {
    setSaving(true);
    try {
      // Persist what the reviewer actually sees at this level, so committing at
      // Minimum applies the conservative subset and Maximum the full set.
      await saveRedactions(assetId, effectiveSpans);
      setDirty(false);
      setSaved(true);
    } catch (e) {
      setError(`Save failed: ${(e as Error).message}`);
    } finally {
      setSaving(false);
    }
  }

  const anonymizedText = useMemo(() => toSanitizedText(docText, effectiveSpans), [docText, effectiveSpans]);
  const cleanName = title.replace(/[^\w.-]+/g, '_').replace(/_+/g, '_');

  // ---- Stepper open/expand state (numbered, independently expandable) ------
  const [open, setOpen] = useState<Record<number, boolean>>({ 1: true });
  const toggleStep = (n: number) => setOpen((o) => ({ ...o, [n]: !(o[n] ?? false) }));

  // ===== Stage 2 — Generalize (reusable framework) ==========================
  const [level, setLevel] = useState<GeneralizationLevel | null>(null);
  const [framework, setFramework] = useState<FrameworkResult | null>(null);
  const [gBusy, setGBusy] = useState(false);
  const [gError, setGError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState('');
  const [template, setTemplate] = useState('');
  const [tier, setTier] = useState(1);
  const [format, setFormat] = useState<'deck' | 'onepager'>('deck');
  // Multi-doc synthesis: sibling docs from the same engagement the reviewer can
  // fold into ONE framework. bundleIds = the selected siblings.
  const [siblings, setSiblings] = useState<SiblingDoc[]>([]);
  const [bundleIds, setBundleIds] = useState<string[]>([]);
  const [combinedCount, setCombinedCount] = useState(1);
  const toggleBundle = (id: string) =>
    setBundleIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

  // Load sibling docs (same engagement) whenever the asset changes.
  useEffect(() => {
    setSiblings([]);
    setBundleIds([]);
    fetchSiblings(assetId).then(setSiblings).catch(() => setSiblings([]));
  }, [assetId]);

  // ===== Stage 3 — Classify (firm taxonomy: Practice→Sub-practice,
  //                            Industry→Sub-industry, Geography + keywords) =====
  const [practice, setPractice] = useState('');
  const [subPractice, setSubPractice] = useState('');
  const [industry, setIndustry] = useState('');
  const [subIndustry, setSubIndustry] = useState('');
  const [geography, setGeography] = useState('');
  const [keywords, setKeywords] = useState<string[]>([]);
  const [newKeyword, setNewKeyword] = useState('');
  const [suggestion, setSuggestion] = useState<ClassificationSuggestion | null>(null);
  const [classifying, setClassifying] = useState(false);
  const [tax, setTax] = useState<FullTaxonomy | null>(null);
  const [autoApplied, setAutoApplied] = useState(false);

  // ===== Stage 5 — Publish ==================================================
  const [publishing, setPublishing] = useState(false);
  const [publishedId, setPublishedId] = useState<string | null>(null);

  // Live firm taxonomy from the Taxonomy Manager store.
  useEffect(() => {
    void fetchTaxonomyManager().then(setTax).catch(() => {});
  }, []);

  // Reset the Generalize / Classify / Publish stages when the asset changes.
  const suggestedRef = useRef(false);
  useEffect(() => {
    setLevel(null);
    setFramework(null);
    setGError(null);
    setFeedback('');
    setTemplate('');
    setTier(1);
    setFormat('deck');
    setPractice('');
    setSubPractice('');
    setIndustry('');
    setSubIndustry('');
    setGeography('');
    setKeywords([]);
    setNewKeyword('');
    setSuggestion(null);
    setAutoApplied(false);
    setPublishing(false);
    setPublishedId(null);
    setOpen({ 1: true });
    suggestedRef.current = false;
  }, [assetId]);

  async function generate(lvl: GeneralizationLevel, fb?: string) {
    setLevel(lvl);
    setGBusy(true);
    setGError(null);
    setPublishedId(null);
    try {
      const res = await extractFramework(assetId, {
        anonymizedText,
        level: lvl,
        feedback: fb,
        template: template || undefined,
        bundleAssetIds: bundleIds.length ? bundleIds : undefined,
      });
      setFramework(res);
      setCombinedCount(res.combinedCount ?? 1);
      setFeedback('');
    } catch (e) {
      setGError(`Framework generation failed: ${(e as Error).message}`);
    } finally {
      setGBusy(false);
    }
  }

  // The text the Classify auto-suggest reasons over: prefer the generalized
  // framework, else the sanitized (anonymized) document text.
  const classifyText = framework?.framework || anonymizedText;

  // Taxonomy lookups (live from the Taxonomy Manager store).
  const practiceNames = tax?.practices.map((p) => p.name) ?? [];
  const industryNames = tax?.industries.map((i) => i.name) ?? [];
  const geographyNames = tax?.geographies.map((g) => g.name) ?? [];
  const subPracticesOf = (name: string) => tax?.practices.find((p) => p.name === name)?.subs.map((s) => s.name) ?? [];
  const subIndustriesOf = (name: string) => tax?.industries.find((i) => i.name === name)?.subs.map((s) => s.name) ?? [];

  // Best-match a candidate against taxonomy values: exact (case-insensitive)
  // first, then substring either way, else none.
  function bestMatch(cands: Array<string | null | undefined>, opts: string[]): string {
    const cs = cands.map((c) => (c ?? '').trim().toLowerCase()).filter(Boolean);
    for (const c of cs) { const hit = opts.find((o) => o.toLowerCase() === c); if (hit) return hit; }
    for (const c of cs) { const hit = opts.find((o) => o.toLowerCase().includes(c) || c.includes(o.toLowerCase())); if (hit) return hit; }
    return '';
  }
  function regionAlias(g: string | null): string {
    const s = (g ?? '').toLowerCase();
    if (!s) return '';
    if (s.includes('emea') || s.includes('europe')) return 'Europe';
    if (s.includes('apac') || s.includes('asia')) return 'APAC';
    if (s.includes('latam') || s.includes('latin')) return 'Latin America';
    if (s.includes('china')) return 'Greater China';
    if (s.includes('america') || s === 'na' || s.includes('north')) return 'North America';
    return g ?? '';
  }
  const firstSubInText = (subs: string[], text: string) => {
    const t = text.toLowerCase();
    return subs.find((s) => t.includes(s.toLowerCase())) ?? '';
  };
  // Score each taxonomy option by hint match + its own name/sub-names appearing
  // in the document text. Returns the best, or '' when there's no signal.
  function scanBest(
    options: Array<{ name: string; subs?: Array<{ name: string }> }>,
    text: string,
    hints: Array<string | null | undefined>,
  ): string {
    const t = text.toLowerCase();
    const hs = hints.map((h) => (h ?? '').trim().toLowerCase()).filter(Boolean);
    let best = '';
    let score = 0;
    for (const o of options) {
      const n = o.name.toLowerCase();
      let sc = 0;
      if (hs.some((c) => c === n)) sc += 100;
      if (hs.some((c) => n.includes(c) || c.includes(n))) sc += 50;
      if (t.includes(n)) sc += 10;
      for (const sub of o.subs ?? []) if (t.includes(sub.name.toLowerCase())) sc += 4;
      if (sc > score) { score = sc; best = o.name; }
    }
    return best;
  }
  // Region terms rarely appear as the full taxonomy label ("…(EEMA)"), so map
  // common region words in the text to a geography.
  function geoFromText(text: string, geos: string[]): string {
    const t = text.toLowerCase();
    const rules: Array<[RegExp, string]> = [
      [/\bchina\b|shanghai|beijing|hong kong/, 'Greater China'],
      [/\bapac\b|\basia\b|singapore|\bjapan\b|australia/, 'APAC'],
      [/latin america|\blatam\b|brazil|mexico/, 'Latin America'],
      [/middle east|\bafrica\b|\beema\b|\bgulf\b|\buae\b/, 'Eastern Europe, Middle East & Africa (EEMA)'],
      [/north america|united states|\bu\.?s\.?\b|americas|\bcanada\b/, 'North America'],
      [/\beurope\b|\bemea\b|\beu\b|london|\buk\b|dach|nordic/, 'Europe'],
    ];
    for (const [re, name] of rules) if (re.test(t) && geos.includes(name)) return name;
    return '';
  }

  // Auto-classify EVERY axis (Practice, Industry, Sub-industry, Geography):
  // reconcile the asset's own metadata + the FM suggestion + the document text
  // to the firm taxonomy, with a best-guess fallback so nothing is left blank.
  // The admin can then change or add any field from the dropdowns.
  const runAutoClassify = useCallback(async () => {
    if (!classifyText.trim() || !tax) return;
    setClassifying(true);
    let s: ClassificationSuggestion | null = null;
    try { s = await suggestClassification(assetId, classifyText); setSuggestion(s); } catch { /* heuristic still applies */ }
    const text = classifyText;
    const gNames = tax.geographies.map((g) => g.name);

    let prac = scanBest(tax.practices, text, [assetPractice, s?.assetCategory]) || tax.practices[0]?.name || '';
    let ind = scanBest(tax.industries, text, [assetIndustry, s?.topicArea]) || tax.industries[0]?.name || '';
    let geo = bestMatch([regionAlias(assetGeography)], gNames) || geoFromText(text, gNames)
      || (gNames.includes('Europe') ? 'Europe' : gNames[0] || '');

    const pSubs = tax.practices.find((p) => p.name === prac)?.subs.map((x) => x.name) ?? [];
    const iSubs = tax.industries.find((i) => i.name === ind)?.subs.map((x) => x.name) ?? [];
    const subP = firstSubInText(pSubs, text);
    const subI = firstSubInText(iSubs, text) || bestMatch([s?.topicSub], iSubs) || iSubs[0] || '';

    setPractice(prac);
    setSubPractice(subP);
    setIndustry(ind);
    setSubIndustry(subI);
    setGeography(geo);
    if (s?.keywords?.length) setKeywords((prev) => Array.from(new Set([...prev, ...s!.keywords])));
    setAutoApplied(true);
    setClassifying(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [assetId, classifyText, tax, assetPractice, assetIndustry, assetGeography]);

  // Auto-classify once per doc as soon as the text + taxonomy are ready — the
  // Classify stage arrives pre-filled and editable.
  useEffect(() => {
    if (!suggestedRef.current && tax && classifyText.trim() && !classifying) {
      suggestedRef.current = true;
      void runAutoClassify();
    }
  }, [tax, classifyText, classifying, runAutoClassify]);

  function addKeyword(k: string) {
    const v = k.trim();
    if (!v) return;
    setKeywords((prev) => (prev.includes(v) ? prev : [...prev, v]));
    setNewKeyword('');
  }

  const classifyDone = Boolean(practice && industry);

  async function publish() {
    if (!framework || !level) return;
    setPublishing(true);
    setGError(null);
    try {
      const tags: Record<string, string> = {};
      if (practice) tags['Practice'] = practice;
      if (subPractice) tags['Sub-practice'] = subPractice;
      if (industry) tags['Industry'] = industry;
      if (subIndustry) tags['Sub-industry'] = subIndustry;
      if (geography) tags['Geography'] = geography;
      const created = await publishFramework(assetId, {
        title: framework.title,
        bodyMd: framework.framework,
        level,
        tags,
        template: template || undefined,
        tier,
        format,
        assetCategory: practice || undefined,
        topicArea: industry || undefined,
        topicSub: subIndustry || undefined,
        keywords: keywords.length ? keywords : undefined,
      });
      setPublishedId(created.id);
      dataMutated.emit();
    } catch (e) {
      setGError(`Publish failed: ${(e as Error).message}`);
    } finally {
      setPublishing(false);
    }
  }

  const slides: FwSlide[] = useMemo(() => {
    if (!framework) return [];
    const sections = parseFrameworkSections(framework.framework);
    return [
      {
        isTitle: true,
        heading: framework.title,
        bodyMd: '',
        subtitle: `Reusable framework · ${level === 'max' ? 'Maximum' : 'Minimum'} generalization`,
      },
      ...sections.map((s) => ({ heading: s.heading || 'Overview', bodyMd: s.body })),
    ];
  }, [framework, level]);

  return (
    <div className="space-y-3">
      {/* ===== Stage 1 — Anonymize ======================================= */}
      <Step
        n={1}
        icon={Wand2}
        title="Anonymize"
        subtitle="Redact sensitive spans in context → a sanitized document"
        status={saved && !dirty ? 'done' : undefined}
        open={!!open[1]}
        onToggle={() => toggleStep(1)}
      >
        <div className="p-4 space-y-3">
          {/* Controls */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-medium" style={{ color: PAL.muted }}>
                Anonymization
              </span>
              <Seg
                value={mode}
                onChange={(v) => setMode(v as AnonMode)}
                options={[
                  ['min', 'Minimum'],
                  ['max', 'Maximum'],
                ]}
              />
            </div>
            <div className="flex items-center gap-2">
              <Seg
                value={medium}
                onChange={(v) => setMedium(v as Medium)}
                options={[
                  ['text', 'Text'],
                  ['visual', 'Document'],
                ]}
              />
              <Seg
                value={docView}
                onChange={(v) => setDocView(v as DocView)}
                options={[
                  ['review', 'Highlights'],
                  ['sanitized', 'Sanitized'],
                ]}
              />
            </div>
          </div>

          <p className="text-xs flex items-center gap-1.5" style={{ color: PAL.muted }}>
            {medium === 'visual' ? (
              <>
                <BarChart3 className="size-3" /> Charts, figures and tables in the page image are
                detected as regions — {chartBoxCount > 0 ? `${chartBoxCount} chart/figure` : 'no chart'}
                {chartBoxCount === 1 ? ' region' : ' regions'} here.
                {mode === 'max'
                  ? ' Maximum redacts financials and chart values too — click a region to keep/remove it.'
                  : ' Minimum redacts only names and the client; switch to Maximum to add financials and chart values.'}
              </>
            ) : mode === 'min' ? (
              <>
                <Lock className="size-3" /> Minimum — only core identifiers (names, client, codename)
                are redacted, read-only. Switch to Maximum for fuller redaction you can edit.
              </>
            ) : (
              <>
                <Plus className="size-3" /> Maximum — financials, numbers, dates and competitors are
                redacted too. Click a highlight to keep/remove it, or select text to add one.
              </>
            )}
          </p>

          {medium === 'text' && chartBoxCount > 0 && (
            <p
              className="text-xs flex items-center gap-1.5 px-3 py-2"
              style={{ color: PAL.amber, background: 'color-mix(in srgb, #2563eb 8%, transparent)', borderRadius: 8 }}
            >
              <BarChart3 className="size-3.5" style={{ color: '#2563eb' }} />
              This document contains {chartBoxCount} chart/figure region
              {chartBoxCount === 1 ? '' : 's'} — switch to <b>Document</b> to review and redact{' '}
              {chartBoxCount === 1 ? 'it' : 'them'}.
            </p>
          )}

          {/* Document */}
          {loading ? (
            <div className="flex items-center gap-2 text-sm text-muted-foreground py-14 justify-center">
              <Loader2 className="size-4 animate-spin" /> Detecting sensitive identifiers…
            </div>
          ) : error ? (
            <div
              className="rounded-lg border px-3 py-2.5 text-sm"
              style={{
                borderColor: 'color-mix(in oklch, #e11d48 30%, transparent)',
                background: 'color-mix(in oklch, #e11d48 8%, transparent)',
                color: '#e11d48',
              }}
            >
              {error}
            </div>
          ) : medium === 'visual' ? (
            <VisualRedactionDoc
              pages={artefact.pages}
              page={visualPage}
              onPageChange={setVisualPage}
              boxes={artefact.boxes}
              redacted={effectiveBoxRedact}
              sanitized={docView === 'sanitized'}
              interactive={mode === 'max'}
              onToggle={toggleBox}
            />
          ) : (
            <div
              ref={bodyRef}
              onMouseUp={onMouseUp}
              className="p-5 text-sm leading-relaxed whitespace-pre-wrap font-sans select-text"
              style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
            >
              {segments.map((seg, i) => {
                if (seg.spanIdx == null) {
                  return (
                    <span key={i} data-start={seg.start}>
                      {seg.text}
                    </span>
                  );
                }
                const span = effectiveSpans[seg.spanIdx];
                const color = entityColor(span.entityType);
                const idx = seg.spanIdx;

                // Sanitized view: redacted spans become solid blocks; kept spans read normally.
                if (docView === 'sanitized') {
                  if (!span.redact) {
                    return (
                      <span key={i} data-start={seg.start}>
                        {seg.text}
                      </span>
                    );
                  }
                  return (
                    <span
                      key={i}
                      data-start={seg.start}
                      title={entityLabel(span.entityType)}
                      style={{
                        background: 'var(--foreground)',
                        color: 'transparent',
                        borderRadius: 2,
                        padding: '0 2px',
                        userSelect: 'none',
                      }}
                    >
                      {seg.text}
                    </span>
                  );
                }

                // Review view: colour-coded highlights (interactive in Maximum).
                return (
                  <mark
                    key={i}
                    data-start={seg.start}
                    onClick={() => toggle(idx)}
                    title={`${entityLabel(span.entityType)}${
                      span.source === 'manual' ? ' (added)' : span.source === 'secondary' ? ' (2nd pass)' : ''
                    }${mode === 'max' ? ` · click to ${span.redact ? 'keep' : 'redact'}` : ''}`}
                    style={{
                      cursor: mode === 'max' ? 'pointer' : 'default',
                      color: span.redact ? color : 'inherit',
                      background: span.redact ? `${color}2e` : 'transparent',
                      borderBottom: span.redact ? `2px solid ${color}` : `1px dashed ${color}`,
                      opacity: span.redact ? 1 : 0.55,
                      textDecoration: span.redact ? 'line-through' : 'none',
                      textDecorationColor: color,
                      borderRadius: 2,
                      padding: '0 1px',
                    }}
                  >
                    {seg.text}
                  </mark>
                );
              })}
            </div>
          )}

          {/* Footer: counts + save + download */}
          {!loading && !error && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs" style={{ color: PAL.muted }}>
              <span className="font-medium" style={{ color: PAL.navy }}>
                {medium === 'visual'
                  ? `${visualRedactCount} region${visualRedactCount === 1 ? '' : 's'} redacted${
                      chartBoxCount > 0 ? ` · ${chartBoxCount} chart/figure` : ''
                    }`
                  : `${redactCount} span${redactCount === 1 ? '' : 's'} redacted`}
              </span>
              <div className="ml-auto flex items-center gap-2">
                {saved && !dirty && (
                  <span className="inline-flex items-center gap-1" style={{ color: '#16a34a' }}>
                    <Check className="size-3.5" /> Saved
                  </span>
                )}
                <button
                  onClick={save}
                  disabled={saving || !dirty}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium disabled:opacity-50 transition-colors"
                  style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
                >
                  {saving ? <Loader2 className="size-3.5 animate-spin" /> : <Save className="size-3.5" />}
                  Save redactions
                </button>
                <button
                  onClick={() => downloadTextFile(`${cleanName}.sanitized.txt`, anonymizedText)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium hover:opacity-90 transition-opacity"
                  style={{ background: PAL.amber, color: '#FFFFFF', borderRadius: 8 }}
                >
                  <Download className="size-3.5" /> Download sanitized document
                </button>
              </div>
            </div>
          )}
        </div>
      </Step>

      {/* ===== Stage 2 — Generalize ====================================== */}
      <Step
        n={2}
        icon={Sparkles}
        title="Generalize"
        subtitle="Distil the sanitized document into a reusable framework (optional)"
        status={framework ? 'done' : undefined}
        open={!!open[2]}
        onToggle={() => toggleStep(2)}
      >
        <div className="p-4 space-y-3">
          {/* Framework generation parameters */}
          <div className="flex flex-wrap items-end gap-3">
            <Param label="Template">
              <Select value={template} onChange={setTemplate} options={FRAMEWORK_TEMPLATE_OPTIONS} />
            </Param>
            <Param label="Tier (on publish)">
              <Select value={String(tier)} onChange={(v) => setTier(Number(v))} options={TIER_OPTIONS} />
            </Param>
            <Param label="Format">
              <Select
                value={format}
                onChange={(v) => setFormat(v as 'deck' | 'onepager')}
                options={FORMAT_OPTIONS}
              />
            </Param>
          </div>
          {template && (
            <p className="text-[11px]" style={{ color: PAL.muted }}>
              Output will follow the{' '}
              <span className="font-medium" style={{ color: PAL.navy }}>
                {FRAMEWORK_TEMPLATE_OPTIONS.find(([k]) => k === template)?.[1]}
              </span>{' '}
              structure.
            </p>
          )}

          {/* Multi-doc synthesis: fold sibling docs from the same engagement
              into ONE framework. Anonymized server-side and combined. */}
          {siblings.length > 0 && (
            <div
              className="p-3 space-y-2"
              style={{ background: PAL.surface, border: hairline, borderRadius: 8 }}
            >
              <div className="text-[11px] font-medium" style={{ color: PAL.navy }}>
                Combine documents from this engagement
                <span className="font-normal" style={{ color: PAL.muted }}>
                  {' '}
                  — synthesize one framework from {bundleIds.length + 1} of {siblings.length + 1} docs
                </span>
              </div>
              <div className="flex flex-col gap-1.5">
                <label
                  className="flex items-center gap-2 text-xs"
                  style={{ color: PAL.muted }}
                  title="This document is always included"
                >
                  <input type="checkbox" checked disabled />
                  <span style={{ color: PAL.navy }}>{title}</span>
                  <span>(this document)</span>
                </label>
                {siblings.map((s) => (
                  <label key={s.id} className="flex items-center gap-2 text-xs cursor-pointer">
                    <input
                      type="checkbox"
                      checked={bundleIds.includes(s.id)}
                      onChange={() => toggleBundle(s.id)}
                    />
                    <span style={{ color: PAL.navy }}>{s.title}</span>
                    <TierBadge tier={s.confidentialityTier} />
                  </label>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2 pt-3" style={{ borderTop: hairline }}>
            <span className="text-[11px] font-medium" style={{ color: PAL.muted }}>
              Generalization
            </span>
            <Seg
              value={level ?? ''}
              onChange={(v) => generate(v as GeneralizationLevel)}
              options={[
                ['max', 'Maximum'],
                ['min', 'Minimum'],
              ]}
              disabled={gBusy}
            />
            <span className="text-[11px]" style={{ color: PAL.muted }}>
              {level == null
                ? 'Pick a level to generate — Maximum = high-level skeleton, Minimum = detailed'
                : level === 'max'
                  ? 'High-level skeleton — for restrictive documents'
                  : 'Detailed framework — when the content allows'}
            </span>
            {gBusy && (
              <span className="inline-flex items-center gap-1.5 text-xs ml-auto" style={{ color: PAL.muted }}>
                <Loader2 className="size-3.5 animate-spin" /> Generating…
              </span>
            )}
          </div>

          {gError && (
            <div
              className="rounded-lg border px-3 py-2 text-xs"
              style={{
                borderColor: 'color-mix(in oklch, #e11d48 30%, transparent)',
                background: 'color-mix(in oklch, #e11d48 8%, transparent)',
                color: '#e11d48',
              }}
            >
              {gError}
            </div>
          )}

          {framework && !gBusy && slides.length > 0 && (
            <div className="space-y-3">
              {combinedCount > 1 && (
                <div
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 text-[11px] font-medium"
                  style={{
                    background: 'color-mix(in srgb, #2563eb 10%, transparent)',
                    color: '#2563eb',
                    borderRadius: 20,
                  }}
                >
                  <Sparkles className="size-3" /> Synthesized from {combinedCount} engagement documents
                </div>
              )}
              {format === 'deck' ? (
                <SlideDeck slides={slides} title={framework.title} />
              ) : (
                <OnePager framework={framework} level={level} />
              )}

              {/* Refine with feedback */}
              <div className="flex items-start gap-2">
                <input
                  value={feedback}
                  onChange={(e) => setFeedback(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && feedback.trim() && level && !gBusy) {
                      void generate(level, feedback.trim());
                    }
                  }}
                  placeholder="Refine — e.g. 'add a risk-assessment stage'"
                  className="flex-1 px-3 py-2 text-xs outline-none"
                  style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
                />
                <button
                  onClick={() => level && feedback.trim() && generate(level, feedback.trim())}
                  disabled={gBusy || !feedback.trim()}
                  className="px-3 py-2 text-xs font-medium disabled:opacity-50 transition-colors"
                  style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
                >
                  Revise
                </button>
              </div>
            </div>
          )}
        </div>
      </Step>

      {/* ===== Stage 3 — Classify ======================================== */}
      <Step
        n={3}
        icon={Tags}
        title="Classify"
        subtitle="Auto-classified against the firm taxonomy — adjust, enhance & add keywords"
        status={classifyDone ? 'done' : undefined}
        open={!!open[3]}
        onToggle={() => toggleStep(3)}
      >
        <div className="p-4 space-y-4">
          {!classifyText.trim() ? (
            <p className="text-xs" style={{ color: PAL.muted }}>
              Anonymize (and optionally Generalize) first — the asset is then auto-classified
              against the firm taxonomy.
            </p>
          ) : (
            <>
              {/* Auto-classified banner + re-run */}
              <div
                className="flex flex-wrap items-center justify-between gap-2 p-3"
                style={{ background: amberWash(7), border: `1px solid color-mix(in srgb, ${PAL.amber} 30%, transparent)`, borderRadius: 8 }}
              >
                <span className="text-xs inline-flex items-center gap-1.5" style={{ color: PAL.navy }}>
                  <Sparkles className="size-3.5" style={{ color: PAL.amber }} />
                  {classifying
                    ? 'Classifying against the firm taxonomy…'
                    : autoApplied
                      ? 'Auto-classified against the firm taxonomy — adjust or enhance below.'
                      : 'Not yet classified.'}
                  {suggestion && !suggestion.live && <span style={{ color: PAL.muted }}> · heuristic fallback</span>}
                </span>
                <button
                  onClick={() => void runAutoClassify()}
                  disabled={classifying}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium disabled:opacity-50 transition-colors"
                  style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
                >
                  {classifying ? <Loader2 className="size-3.5 animate-spin" /> : <Sparkles className="size-3.5" style={{ color: PAL.amber }} />}
                  Re-classify
                </button>
              </div>

              {/* Practice → Sub-practice */}
              <div className="flex flex-wrap items-end gap-3">
                <Param label="Practice">
                  <Select
                    value={practice}
                    placeholder="—"
                    onChange={(v) => { setPractice(v); setSubPractice(''); }}
                    options={practiceNames.map((c) => [c, c] as [string, string])}
                  />
                </Param>
                <Param label="Sub-practice">
                  <Select
                    value={subPractice}
                    placeholder="—"
                    onChange={setSubPractice}
                    options={subPracticesOf(practice).map((s) => [s, s] as [string, string])}
                  />
                </Param>
              </div>

              {/* Industry → Sub-industry · Geography */}
              <div className="flex flex-wrap items-end gap-3">
                <Param label="Industry">
                  <Select
                    value={industry}
                    placeholder="—"
                    onChange={(v) => { setIndustry(v); setSubIndustry(''); }}
                    options={industryNames.map((c) => [c, c] as [string, string])}
                  />
                </Param>
                <Param label="Sub-industry">
                  <Select
                    value={subIndustry}
                    placeholder="—"
                    onChange={setSubIndustry}
                    options={subIndustriesOf(industry).map((s) => [s, s] as [string, string])}
                  />
                </Param>
                <Param label="Geography">
                  <Select
                    value={geography}
                    placeholder="—"
                    onChange={setGeography}
                    options={geographyNames.map((g) => [g, g] as [string, string])}
                  />
                </Param>
              </div>

              {/* Keyword tags — boost search & discoverability */}
              <div className="space-y-1.5">
                <span className="text-[11px] font-medium" style={{ color: PAL.muted }}>
                  Keyword tags{' '}
                  <span className="font-normal">· boost search &amp; discoverability</span>
                </span>
                <div className="flex flex-wrap items-center gap-1.5">
                  {keywords.map((k) => (
                    <span
                      key={k}
                      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium"
                      style={{ background: PAL.track, color: PAL.navy }}
                    >
                      #{k}
                      <button
                        onClick={() => setKeywords((p) => p.filter((x) => x !== k))}
                        style={{ color: PAL.muted }}
                        title="Remove"
                      >
                        <X className="size-3" />
                      </button>
                    </span>
                  ))}
                  <input
                    value={newKeyword}
                    onChange={(e) => setNewKeyword(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        addKeyword(newKeyword);
                      }
                    }}
                    placeholder="Add a tag…"
                    className="px-2.5 py-1 text-[11px] outline-none w-32"
                    style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
                  />
                  <button
                    onClick={() => addKeyword(newKeyword)}
                    disabled={!newKeyword.trim()}
                    className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-medium disabled:opacity-50 transition-colors"
                    style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
                  >
                    <Plus className="size-3" /> Add
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </Step>

      {/* ===== Stage 4 — Review ========================================== */}
      <Step
        n={4}
        icon={ListChecks}
        title="Review"
        subtitle="Sanitized document, framework and tags together, for a final look"
        open={!!open[4]}
        onToggle={() => toggleStep(4)}
      >
        <div className="p-4 space-y-4">
          {loading || error ? (
            <p className="text-xs" style={{ color: PAL.muted }}>{error ?? 'Preparing…'}</p>
          ) : (
            <>
              <div className="space-y-1.5">
                <span className="text-[11px] font-medium" style={{ color: PAL.muted }}>
                  Sanitized document
                </span>
                <div
                  className="max-h-40 overflow-auto p-3 text-xs whitespace-pre-wrap font-sans"
                  style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
                >
                  {anonymizedText || '—'}
                </div>
                <div className="text-[11px]" style={{ color: PAL.muted }}>
                  {redactCount} span{redactCount === 1 ? '' : 's'} redacted
                </div>
              </div>

              <div className="space-y-1.5">
                <span className="text-[11px] font-medium" style={{ color: PAL.muted }}>
                  Reusable framework
                </span>
                {framework ? (
                  <div
                    className="max-h-48 overflow-auto p-3"
                    style={{ background: PAL.surface, border: hairline, borderRadius: 8 }}
                  >
                    <div className="text-sm font-semibold mb-1" style={{ color: PAL.navy }}>
                      {framework.title}
                    </div>
                    <div className="text-sm" style={{ color: PAL.navy }}>
                      <ReactMarkdown remarkPlugins={[remarkGfm]} components={MD_COMPONENTS}>
                        {framework.framework}
                      </ReactMarkdown>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs" style={{ color: PAL.muted }}>
                    No framework generated — the sanitized document alone can still be published
                    with the actions below.
                  </p>
                )}
              </div>

              <div className="space-y-1.5">
                <span className="text-[11px] font-medium" style={{ color: PAL.muted }}>
                  Classification &amp; tags
                </span>
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span className="rounded-md px-2 py-0.5" style={{ background: PAL.track }}>
                    <span style={{ color: PAL.muted }}>Practice:</span>{' '}
                    <span className="font-medium" style={{ color: PAL.navy }}>
                      {practice ? `${practice}${subPractice ? ` / ${subPractice}` : ''}` : '—'}
                    </span>
                  </span>
                  <span className="rounded-md px-2 py-0.5" style={{ background: PAL.track }}>
                    <span style={{ color: PAL.muted }}>Industry:</span>{' '}
                    <span className="font-medium" style={{ color: PAL.navy }}>
                      {industry ? `${industry}${subIndustry ? ` / ${subIndustry}` : ''}` : '—'}
                    </span>
                  </span>
                  <span className="rounded-md px-2 py-0.5" style={{ background: PAL.track }}>
                    <span style={{ color: PAL.muted }}>Geography:</span>{' '}
                    <span className="font-medium" style={{ color: PAL.navy }}>{geography || '—'}</span>
                  </span>
                </div>
                {keywords.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {keywords.map((k) => (
                      <span
                        key={k}
                        className="rounded-full px-2 py-0.5 text-[11px] font-medium"
                        style={{ background: PAL.track, color: PAL.navy }}
                      >
                        #{k}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </Step>

      {/* ===== Stage 5 — Publish ========================================= */}
      <Step
        n={5}
        icon={UploadCloud}
        title="Publish"
        subtitle="Publish to the shared knowledge base, tagged with your classification"
        status={publishedId ? 'done' : undefined}
        open={!!open[5]}
        onToggle={() => toggleStep(5)}
      >
        <div className="p-4 space-y-3">
          {publishedId ? (
            <div
              className="rounded-lg border px-3 py-2.5 text-sm flex items-center gap-2"
              style={{
                borderColor: 'color-mix(in oklch, #16a34a 30%, transparent)',
                background: 'color-mix(in oklch, #16a34a 8%, transparent)',
                color: '#16a34a',
              }}
            >
              <Check className="size-4" /> Published to the shared knowledge base as{' '}
              <span className="font-mono text-xs">{publishedId}</span> — discoverable now.
            </div>
          ) : !framework ? (
            <p className="text-xs" style={{ color: PAL.muted }}>
              Generate a framework in <span className="font-medium" style={{ color: PAL.navy }}>Generalize</span>{' '}
              to publish it as a reusable KB asset. The sanitized document itself can still be
              published with the actions below.
            </p>
          ) : (
            <>
              <p className="text-xs" style={{ color: PAL.muted }}>
                Publishes <span className="font-medium" style={{ color: PAL.navy }}>{framework.title}</span> to
                the shared knowledge base at tier {tier}
                {practice || industry || keywords.length ? (
                  <>
                    , tagged{' '}
                    <span className="font-medium" style={{ color: PAL.navy }}>
                      {[practice, industry && `${industry}${subIndustry ? ` / ${subIndustry}` : ''}`, geography]
                        .filter(Boolean)
                        .join(' · ') || 'with your classification'}
                    </span>{' '}
                    so it's immediately findable in Discover.
                  </>
                ) : (
                  ' — add a classification in Classify to make it findable via the Discover facets.'
                )}
              </p>
              {gError && (
                <div
                  className="rounded-lg border px-3 py-2 text-xs"
                  style={{
                    borderColor: 'color-mix(in oklch, #e11d48 30%, transparent)',
                    background: 'color-mix(in oklch, #e11d48 8%, transparent)',
                    color: '#e11d48',
                  }}
                >
                  {gError}
                </div>
              )}
              <button
                onClick={publish}
                disabled={publishing}
                className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium hover:opacity-90 disabled:opacity-60 transition-opacity"
                style={{ background: PAL.amber, color: '#FFFFFF', borderRadius: 8 }}
              >
                {publishing ? <Loader2 className="size-4 animate-spin" /> : <Check className="size-4" />}
                Approve &amp; publish to knowledge base
              </button>
            </>
          )}
        </div>
      </Step>

      {/* Manual-add entity-type picker (Maximum mode) */}
      {picker && (
        <div
          className="fixed z-[60] -translate-x-1/2 -translate-y-full p-1.5"
          style={{ left: picker.x, top: picker.y - 8, background: PAL.surface, border: hairline, borderRadius: 8 }}
        >
          <div className="px-1.5 pb-1 pt-0.5 text-[10px] font-medium inline-flex items-center gap-1" style={{ color: PAL.muted }}>
            <Plus className="size-3" /> Redact as…
          </div>
          <div className="flex flex-wrap gap-1 max-w-[280px]">
            {ENTITY_TYPES.map((t) => (
              <button
                key={t}
                onClick={() => addManual(t)}
                className="rounded-md px-2 py-1 text-[11px] font-medium transition-colors"
                style={{ background: `${entityColor(t)}1f`, color: entityColor(t) }}
              >
                {entityLabel(t)}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Hidden print surface for the active framework format (deck / 1-pager). */}
      {framework && slides.length > 0 && format === 'deck' && (
        <PrintSurface printId="kb-fw-print" title={title}>
          {slides.map((s, i) => (
            <SlideBody key={i} slide={s} index={i} total={slides.length} print />
          ))}
        </PrintSurface>
      )}
      {framework && format === 'onepager' && (
        <PrintSurface printId="kb-fw-print" title={title}>
          <OnePagerPage framework={framework} level={level} />
        </PrintSurface>
      )}
    </div>
  );
}

/**
 * One numbered, expandable stage in the sanitize stepper. The header shows the
 * step number (a green check when done), an icon, title + subtitle, and a
 * chevron; the body is revealed when open.
 */
function Step({
  n,
  icon: Icon,
  title,
  subtitle,
  status,
  open,
  onToggle,
  children,
}: {
  n: number;
  icon: typeof Wand2;
  title: string;
  subtitle: string;
  status?: 'done';
  open: boolean;
  onToggle: () => void;
  children: React.ReactNode;
}) {
  const done = status === 'done';
  // Badge: done → sage, currently-open → amber, otherwise pending → navy.
  const badgeBg = done ? PAL.sage : open ? PAL.amber : PAL.navy;
  return (
    <section
      className="overflow-hidden"
      style={{ background: PAL.surface, border: hairline, borderRadius: 12 }}
    >
      <button
        type="button"
        onClick={onToggle}
        className="w-full flex items-center gap-3 px-4 py-3 text-left transition-colors"
        style={{ background: open ? amberWash(6) : 'transparent' }}
      >
        <span
          className="inline-flex size-6 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold"
          style={{ background: badgeBg, color: '#FFFFFF' }}
        >
          {done ? <Check className="size-3.5" /> : n}
        </span>
        <Icon className="size-4 shrink-0" style={{ color: open ? PAL.amber : PAL.muted }} />
        <div className="min-w-0 flex-1">
          <div className="text-sm font-semibold leading-tight flex items-center gap-2" style={{ color: PAL.navy }}>
            {title}
            {done && (
              <span
                className="rounded-full px-1.5 py-0.5 text-[10px] font-medium"
                style={{
                  background: 'color-mix(in srgb, #5B7A6D 16%, transparent)',
                  color: PAL.sage,
                }}
              >
                done
              </span>
            )}
          </div>
          <div className="text-[11px]" style={{ color: PAL.muted }}>{subtitle}</div>
        </div>
        <ChevronRight
          className="size-4 shrink-0 transition-transform"
          style={{ color: PAL.muted, transform: open ? 'rotate(90deg)' : 'none' }}
        />
      </button>
      {open && <div style={{ borderTop: hairline }}>{children}</div>}
    </section>
  );
}

function Seg({
  value,
  onChange,
  options,
  disabled,
}: {
  value: string;
  onChange: (v: string) => void;
  options: [string, string][];
  disabled?: boolean;
}) {
  return (
    <div className="inline-flex rounded-lg p-0.5" style={{ background: PAL.surface, border: hairline }}>
      {options.map(([v, label]) => {
        const active = value === v;
        return (
          <button
            key={v}
            onClick={() => onChange(v)}
            disabled={disabled}
            className="rounded-md px-3 py-1 text-xs font-medium transition-colors disabled:opacity-50"
            style={{
              background: active ? PAL.amber : 'transparent',
              color: active ? '#FFFFFF' : PAL.muted,
            }}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}

// ============================================================================
// Stage 2 — Framework → slide deck
// ============================================================================

type FwSlide = { heading: string; bodyMd: string; isTitle?: boolean; subtitle?: string };

/** Parse a framework's markdown into ≈one slide per stage/section. */
function parseFrameworkSections(md: string): { heading: string; body: string }[] {
  const lines = md.trim().split('\n');
  let start = 0;
  while (start < lines.length && lines[start].trim() === '') start++;
  // Drop a leading title/H1 line — the deck uses framework.title for slide 1.
  if (start < lines.length && /^#{1,6}\s+/.test(lines[start])) start++;
  const rest = lines.slice(start).join('\n').trim();

  const headingRe = /^#{1,6}\s+/;
  const numRe = /^\s*\d+[.)]\s+/;
  const boldRe = /^\s*\*\*[^*]+\*\*/;

  function sectionize(test: (l: string) => boolean, strip: (l: string) => string) {
    const secs: { heading: string; body: string }[] = [];
    let cur: { heading: string; body: string } | null = null;
    for (const line of rest.split('\n')) {
      if (test(line)) {
        if (cur) secs.push(cur);
        cur = { heading: strip(line).trim(), body: '' };
      } else if (cur) {
        cur.body += (cur.body ? '\n' : '') + line;
      } else if (line.trim()) {
        cur = { heading: '', body: line };
      }
    }
    if (cur) secs.push(cur);
    return secs.filter((s) => s.heading || s.body.trim());
  }

  let secs = sectionize((l) => headingRe.test(l), (l) => l.replace(headingRe, ''));
  if (secs.filter((s) => s.heading).length < 2) {
    const n = sectionize((l) => numRe.test(l), (l) => l.replace(numRe, ''));
    if (n.filter((s) => s.heading).length >= 2) secs = n;
  }
  if (secs.filter((s) => s.heading).length < 2) {
    const b = sectionize((l) => boldRe.test(l), (l) => l.replace(/\*\*/g, '').replace(/:$/, ''));
    if (b.filter((s) => s.heading).length >= 2) secs = b;
  }
  if (secs.filter((s) => s.heading).length < 2) {
    const paras = rest.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
    if (paras.length >= 2) secs = paras.map((p, i) => ({ heading: `Part ${i + 1}`, body: p }));
  }
  return secs.length ? secs : [{ heading: '', body: rest }];
}

/** Labeled wrapper for a small parameter dropdown. */
function Param({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[11px] font-medium" style={{ color: PAL.muted }}>
        {label}
      </span>
      {children}
    </label>
  );
}

/**
 * The 1-page-summary format: the framework rendered as a single concise,
 * professionally formatted document, with its own Download (print → PDF).
 */
function OnePager({
  framework,
  level,
}: {
  framework: FrameworkResult;
  level: GeneralizationLevel | null;
}) {
  return (
    <div className="space-y-2">
      <div className="overflow-hidden" style={{ border: hairline, borderRadius: 12 }}>
        <OnePagerPage framework={framework} level={level} />
      </div>
      <div className="flex justify-end">
        <button
          onClick={() => window.print()}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium hover:opacity-90 transition-opacity"
          style={{ background: PAL.amber, color: '#FFFFFF', borderRadius: 8 }}
          title={`Print / save the "${framework.title}" summary as PDF`}
        >
          <Download className="size-3.5" /> Download PDF
        </button>
      </div>
    </div>
  );
}

/** The formatted one-page body — shared by the on-screen card and the print sheet. */
function OnePagerPage({
  framework,
  level,
}: {
  framework: FrameworkResult;
  level: GeneralizationLevel | null;
}) {
  return (
    <div className="p-7" style={{ background: PAL.surface, color: PAL.navy }}>
      <div className="text-[10px] font-semibold uppercase tracking-widest" style={{ color: PAL.amber }}>
        Meridian Advisory · Reusable Framework
      </div>
      <h3 className="text-xl font-bold mt-1.5 leading-tight" style={{ fontFamily: SERIF }}>{framework.title}</h3>
      <div className="text-xs mt-1" style={{ color: PAL.muted }}>
        1-page summary · {level === 'max' ? 'Maximum' : 'Minimum'} generalization
      </div>
      <div className="mt-4 text-sm">
        <ReactMarkdown remarkPlugins={[remarkGfm]} components={MD_COMPONENTS}>
          {framework.framework}
        </ReactMarkdown>
      </div>
      <div className="mt-5 pt-3 text-[10px]" style={{ borderTop: hairline, color: PAL.muted }}>
        Sanitized · firm-owned · reusable
      </div>
    </div>
  );
}

function SlideDeck({ slides, title }: { slides: FwSlide[]; title: string }) {
  const [i, setI] = useState(0);
  const total = slides.length;
  const idx = Math.min(i, total - 1);
  const slide = slides[idx];

  return (
    <div className="space-y-2">
      <div className="relative overflow-hidden" style={{ border: hairline, borderRadius: 12 }}>
        <SlideBody slide={slide} index={idx} total={total} />
      </div>

      {/* Pager */}
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-1.5">
          {slides.map((_, n) => (
            <button
              key={n}
              onClick={() => setI(n)}
              aria-label={`Slide ${n + 1}`}
              className="size-2 rounded-full transition-colors"
              style={{ background: n === idx ? PAL.amber : PAL.border }}
            />
          ))}
          <span className="ml-2 text-[11px] tabular-nums" style={{ color: PAL.muted }}>
            {idx + 1} / {total}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setI((v) => Math.max(0, v - 1))}
            disabled={idx === 0}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium disabled:opacity-40 transition-colors"
            style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
          >
            <ChevronLeft className="size-3.5" /> Prev
          </button>
          <button
            onClick={() => setI((v) => Math.min(total - 1, v + 1))}
            disabled={idx === total - 1}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium disabled:opacity-40 transition-colors"
            style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
          >
            Next <ChevronRight className="size-3.5" />
          </button>
          <button
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium hover:opacity-90 transition-opacity"
            style={{ background: PAL.amber, color: '#FFFFFF', borderRadius: 8 }}
            title={`Print / save the "${title}" deck as PDF`}
          >
            <Download className="size-3.5" /> Download PDF
          </button>
        </div>
      </div>
    </div>
  );
}

/** One slide's visual content — shared by the on-screen deck and the print sheet. */
function SlideBody({
  slide,
  index,
  total,
  print,
}: {
  slide: FwSlide;
  index: number;
  total: number;
  print?: boolean;
}) {
  return (
    <div
      className={print ? 'kb-print-slide' : ''}
      style={{
        minHeight: print ? '760px' : '340px',
        display: 'flex',
        flexDirection: 'column',
        padding: print ? '56px' : '28px 32px',
        background: slide.isTitle
          ? `linear-gradient(135deg, ${PAL.navy}, color-mix(in srgb, ${PAL.navy} 72%, ${PAL.amber}))`
          : PAL.surface,
        color: slide.isTitle ? '#FFFFFF' : PAL.navy,
      }}
    >
      <div
        className="text-[10px] font-semibold uppercase tracking-widest"
        style={{ opacity: 0.7 }}
      >
        Meridian Advisory · Reusable Framework
      </div>

      {slide.isTitle ? (
        <div className="flex-1 flex flex-col justify-center">
          <div
            className={print ? 'text-4xl font-bold leading-tight' : 'text-2xl font-bold leading-tight'}
            style={{ fontFamily: SERIF }}
          >
            {slide.heading}
          </div>
          {slide.subtitle && (
            <div className="mt-3 text-sm" style={{ opacity: 0.85 }}>
              {slide.subtitle}
            </div>
          )}
        </div>
      ) : (
        <>
          <div
            className={print ? 'text-2xl font-bold mt-4 mb-3' : 'text-lg font-bold mt-3 mb-2'}
            style={{ fontFamily: SERIF }}
          >
            <span className="mr-2" style={{ color: PAL.amber }}>{String(index).padStart(2, '0')}</span>
            {slide.heading}
          </div>
          <div className="flex-1 overflow-auto text-sm">
            {slide.bodyMd.trim() ? (
              <ReactMarkdown remarkPlugins={[remarkGfm]} components={MD_COMPONENTS}>
                {slide.bodyMd}
              </ReactMarkdown>
            ) : (
              <span className="text-muted-foreground">—</span>
            )}
          </div>
        </>
      )}

      <div className="mt-4 flex items-center justify-between text-[10px]" style={{ opacity: 0.6 }}>
        <span>Sanitized · firm-owned · reusable</span>
        <span className="tabular-nums">
          {index + 1} / {total}
        </span>
      </div>
    </div>
  );
}

/**
 * Off-screen print surface. A print stylesheet hides the rest of the app and
 * reveals only this container, so "Download PDF" (window.print → Save as PDF)
 * yields a clean document with no extra dependency. Rendered into document.body
 * so the app root can be hidden without hiding it. Only ONE surface is mounted
 * at a time (the active format), so its print rule is unambiguous.
 */
function PrintSurface({
  printId,
  title,
  children,
}: {
  printId: string;
  title: string;
  children: React.ReactNode;
}) {
  return createPortal(
    <>
      <style>{`
        #${printId} { display: none; }
        @media print {
          body > *:not(#${printId}) { display: none !important; }
          #${printId} { display: block !important; }
          .kb-print-slide { page-break-after: always; break-after: page; }
        }
      `}</style>
      <div id={printId} aria-hidden title={title}>
        {children}
      </div>
    </>,
    document.body,
  );
}

// Styled markdown renderers so framework content reads as a polished deck.
const MD_COMPONENTS: Components = {
  h1: ({ node, ...p }) => <h1 className="text-base font-bold mt-3 mb-1.5 first:mt-0" {...p} />,
  h2: ({ node, ...p }) => <h2 className="text-sm font-bold mt-3 mb-1.5 first:mt-0" {...p} />,
  h3: ({ node, ...p }) => <h3 className="text-sm font-semibold mt-2.5 mb-1" {...p} />,
  p: ({ node, ...p }) => <p className="mb-2 leading-relaxed" {...p} />,
  ul: ({ node, ...p }) => <ul className="list-disc pl-5 mb-2 space-y-1" {...p} />,
  ol: ({ node, ...p }) => <ol className="list-decimal pl-5 mb-2 space-y-1" {...p} />,
  li: ({ node, ...p }) => <li className="leading-relaxed" {...p} />,
  strong: ({ node, ...p }) => <strong className="font-semibold" {...p} />,
  code: ({ node, ...p }) => <code className="rounded bg-muted px-1 py-0.5 text-[12px] font-mono" {...p} />,
  hr: () => <hr className="my-3 border-border" />,
};

// ============================================================================
// Sign-off inbox (partner)
// ============================================================================

function SignoffInbox({ onChange }: { onChange: () => void }) {
  const [rows, setRows] = useState<SignoffRow[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [viewer, setViewer] = useState<SignoffRow | null>(null);

  const load = useCallback(() => {
    void fetchSignoffQueue().then(setRows).catch(() => {});
  }, []);
  useEffect(() => {
    load();
    return dataMutated.subscribe(load);
  }, [load]);

  async function decide(id: string, approve: boolean) {
    setBusy(id);
    try {
      await signoffDecide(id, approve);
      dataMutated.emit();
      load();
      onChange();
    } finally {
      setBusy(null);
    }
  }

  if (rows.length === 0) {
    return (
      <div
        className="p-12 text-sm text-center"
        style={{ background: PAL.surface, border: hairline, borderRadius: 12, color: PAL.muted }}
      >
        No documents waiting for sign-off. Items a content manager routes for partner approval land here.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <p className="text-sm" style={{ color: PAL.muted }}>
        Documents a content manager reviewed and routed to you. Approve to publish, or return for more redaction.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {rows.map((r) => {
          const thumb = previewUrl(r.afterPreviewUri ?? r.previewUri);
          return (
            <div
              key={r.id}
              className="overflow-hidden"
              style={{ background: PAL.surface, border: hairline, borderRadius: 12 }}
            >
              <button
                onClick={() => setViewer(r)}
                className="block w-full aspect-[16/9] overflow-hidden"
                style={{ background: PAL.track }}
              >
                {thumb ? (
                  <img src={thumb} alt={r.title} className="w-full h-full object-cover object-top" />
                ) : (
                  <div className="flex items-center justify-center h-full text-xs" style={{ color: PAL.muted }}>
                    No preview
                  </div>
                )}
              </button>
              <div className="p-4 space-y-3">
                <div>
                  <div className="text-sm font-medium leading-tight line-clamp-2" style={{ color: PAL.navy }}>
                    {r.title}
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[11px]" style={{ color: PAL.muted }}>
                    <TierBadge tier={r.confidentialityTier} />
                    {r.sourceSystem && <span>{prettySource(r.sourceSystem)}</span>}
                    <span>{r.entitiesRemoved} removed</span>
                  </div>
                  {r.signoffRequestedBy && (
                    <div className="text-[11px] mt-1" style={{ color: PAL.muted }}>
                      Sent by {r.signoffRequestedBy}
                    </div>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => decide(r.id, true)}
                    disabled={busy != null}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium hover:opacity-90 disabled:opacity-60 transition-opacity"
                    style={{ background: PAL.amber, color: '#FFFFFF', borderRadius: 8 }}
                  >
                    {busy === r.id ? <Loader2 className="size-3.5 animate-spin" /> : <Check className="size-3.5" />}
                    Approve and publish
                  </button>
                  <button
                    onClick={() => decide(r.id, false)}
                    disabled={busy != null}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs disabled:opacity-60 transition-colors"
                    style={{ background: PAL.surface, border: hairline, borderRadius: 8, color: PAL.navy }}
                  >
                    <Undo2 className="size-3.5" /> Return
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {viewer && (
        <DocumentViewer
          asset={{
            id: viewer.id,
            title: viewer.title,
            confidentialityTier: viewer.confidentialityTier,
            sourceSystem: viewer.sourceSystem,
            nativeFileType: null,
            engagementName: viewer.engagementName,
            authorName: null,
            practice: viewer.practice,
            previewUri: viewer.afterPreviewUri ?? viewer.previewUri,
          }}
          variant="sanitized"
          onClose={() => setViewer(null)}
        />
      )}
    </div>
  );
}
