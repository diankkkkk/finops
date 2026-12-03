/**
 * REST helpers for the Firm Knowledge Copilot domain (sanitization queue,
 * asset detail, discover, access requests, enrich, activity).
 *
 * (File kept as lib/returns.ts so imports stay stable; the exports are the
 *  firm-knowledge ones.)
 */
import { okOrThrow } from './api';
import type {
  AccessRequestRow,
  ActivityEvent,
  AssetDetail,
  DedupCluster,
  DiscoverResult,
  EntityDecision,
  PersonRow,
  QueueFacets,
  QueueRow,
  QueueSummary,
  SignoffRow,
  StaleCandidate,
} from '@/shared/types';

export type QueueQuery = {
  status?: 'in_sanitization' | 'pending_signoff' | 'cleared' | 'all';
  contentType?: string;
  format?: string;
  tier?: number;
  route?: 'clear-pass' | 'human-review' | 'dual-review';
};

// --- Live sanitization (Step 2a anonymize + Step 2b framework) --------------
export type SanitizeEntityType =
  | 'client_name'
  | 'person_pii'
  | 'financials'
  | 'number'
  | 'date'
  | 'competitor'
  | 'project_codename';

export type DetectedIdentifier = {
  entityType: SanitizeEntityType;
  text: string;
  confidence: number;
};

export type CrossCheck = {
  method: 'sql_ai' | 'fm_fallback' | 'none';
  agreed: number;
  misses: number;
  extras: number;
  live: boolean;
};

export type AnonymizeResult = {
  assetId: string;
  title: string;
  detected: DetectedIdentifier[];
  anonymizedText: string;
  live: boolean;
  /** Independent second-pass detection cross-check (null if not run). */
  crossCheck?: CrossCheck | null;
};

/** A reviewer redaction on the document text (character-span based). */
export type RedactionSpan = {
  start: number;
  end: number;
  entityType: SanitizeEntityType;
  text: string;
  confidence?: number;
  redact: boolean;
  source: 'detected' | 'manual' | 'secondary';
};

export type RedactionDoc = {
  assetId: string;
  title: string;
  docText: string;
  spans: RedactionSpan[];
  /** true when a persisted set was loaded; false when seeded from live FM detection. */
  saved: boolean;
  live: boolean;
};

export type GeneralizationLevel = 'max' | 'min';

export type FrameworkResult = {
  assetId: string;
  title: string;
  framework: string;
  level: GeneralizationLevel;
  live: boolean;
};

/** UC-Volume preview proxy URL for a preview_uri like "previews/X.png". */
export function previewUrl(uri: string | null | undefined): string | null {
  if (!uri) return null;
  const clean = uri.replace(/^\/+/, '');
  return `/api/preview/${clean}`;
}

export async function fetchQueue(q: QueueQuery = {}): Promise<QueueRow[]> {
  const qs = new URLSearchParams();
  if (q.status) qs.set('status', q.status);
  if (q.contentType) qs.set('contentType', q.contentType);
  if (q.format) qs.set('format', q.format);
  if (q.tier != null) qs.set('tier', String(q.tier));
  if (q.route) qs.set('route', q.route);
  const res = await okOrThrow(await fetch(`/api/queue?${qs}`), '/api/queue');
  return res.json();
}

export async function fetchQueueFacets(): Promise<QueueFacets> {
  const res = await okOrThrow(await fetch('/api/queue/facets'), '/api/queue/facets');
  return res.json();
}

export async function fetchQueueSummary(): Promise<QueueSummary> {
  const res = await okOrThrow(await fetch('/api/queue/summary'), '/api/queue/summary');
  return res.json();
}

export type MeasureKpis = {
  headline: Record<string, number>;
  byPractice: { practice: string; n: number; reuse: number; stale: number }[];
  byTier: { tier: number; n: number }[];
};

/** Measure: native knowledge-health KPIs (renders in-app, no embedded dashboard). */
export async function fetchMeasureKpis(): Promise<MeasureKpis> {
  const res = await okOrThrow(await fetch('/api/measure/kpis'), '/api/measure/kpis');
  return res.json();
}

export type MeasureAdminKpis = {
  headline: {
    active?: number;
    stale18?: number;
    stale24?: number;
    retirement_candidates?: number;
    duplicate_copies?: number;
    avg_months_since_review?: number;
  };
  ageBands: { b0?: number; b1?: number; b2?: number; b3?: number };
};

/** Manage console: date-based curation KPIs (months since last reviewed). */
export async function fetchMeasureAdminKpis(): Promise<MeasureAdminKpis> {
  const res = await okOrThrow(
    await fetch('/api/measure/admin-kpis'),
    '/api/measure/admin-kpis',
  );
  return res.json();
}

/** Intake: submit an uploaded document into the lifecycle (in-sanitization). */
export async function uploadIntake(meta: {
  filename: string;
  tier?: number;
  practice?: string;
  docText?: string;
}): Promise<{ id: string; title: string; lifecycleState: string; tier: number }> {
  const res = await okOrThrow(
    await fetch('/api/intake/upload', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(meta),
    }),
    '/api/intake/upload',
  );
  return res.json();
}

// --- Intake: connected sources (meridian manifest) --------------------------
export type IntakeSource = {
  name: string;
  type: string;
  color: string;
  defaultTier: string;
  schedule: string;
  scope: string;
  sync: string;
  synced: number;
  unsynced: number;
  mix: [number, number, number, number];
};
export type IntakeStats = {
  totalSynced: number;
  sourcesSynced: number;
  syncedLastHour: number;
  newThisWeek: number;
  awaitingSanitization: number;
};
export type IntakeSourcesResult = { stats: IntakeStats; sources: IntakeSource[] };
export type SourceFile = {
  docId: string;
  title: string;
  docType: string;
  industry: string;
  tier: string;
  synced: boolean;
  filePath: string;
};

export async function fetchIntakeSources(): Promise<IntakeSourcesResult> {
  const res = await okOrThrow(await fetch('/api/intake/sources'), '/api/intake/sources');
  return res.json();
}

export async function fetchSourceFiles(source: string): Promise<SourceFile[]> {
  const res = await okOrThrow(
    await fetch(`/api/intake/sources/${encodeURIComponent(source)}/files`),
    '/api/intake/sources/:source/files',
  );
  return (await res.json()).files ?? [];
}

export async function syncSourceFiles(docIds: string[]): Promise<{ synced: number }> {
  const res = await okOrThrow(
    await fetch('/api/intake/sync', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ docIds }),
    }),
    '/api/intake/sync',
  );
  return res.json();
}

// --- Taxonomy Manager (Intake admin) ----------------------------------------
export type TaxSub = { id: string; name: string; sortOrder: number };
export type TaxPractice = { id: string; name: string; sortOrder: number; subs: TaxSub[] };
export type TaxFlat = { id: string; name: string; sortOrder: number };
export type CoverageOff = { geographyId: string; practiceId: string; industryId: string };
export type FullTaxonomy = {
  practices: TaxPractice[];
  /** Industries are hierarchical too (practice-style sub-industries). */
  industries: TaxPractice[];
  geographies: TaxFlat[];
  coverageOff: CoverageOff[];
};
export type FlatAxis = 'industries' | 'geographies';

async function taxJson(res: Response, ctx: string): Promise<FullTaxonomy> {
  return (await okOrThrow(res, ctx)).json();
}
const POST = (body: unknown) => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});
const PATCH = (body: unknown) => ({
  method: 'PATCH',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

export type ClassifyState = {
  state: 'idle' | 'running' | 'done' | 'failed';
  total: number;
  done: number;
  error: string | null;
  coverage?: { assets: number; tagged: number; stale: number };
};
/** AI tagging (ai_classify) status for the Taxonomy Manager. */
export async function fetchClassifyStatus(): Promise<ClassifyState> {
  const r = await fetch('/api/taxonomy-manager/classify');
  if (!r.ok) throw new Error(`classify status ${r.status}`);
  return r.json();
}
export async function startClassify(force = false): Promise<ClassifyState> {
  const r = await fetch('/api/taxonomy-manager/classify', POST({ force }));
  if (!r.ok) throw new Error(`classify ${r.status}`);
  return r.json();
}
export async function fetchTaxonomyManager(): Promise<FullTaxonomy> {
  return taxJson(await fetch('/api/taxonomy-manager'), '/api/taxonomy-manager');
}
export async function addPractice(name: string) {
  return taxJson(await fetch('/api/taxonomy-manager/practices', POST({ name })), 'add practice');
}
export async function renamePractice(id: string, name: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/practices/${id}`, PATCH({ name })), 'rename practice');
}
export async function deletePractice(id: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/practices/${id}`, { method: 'DELETE' }), 'delete practice');
}
export async function addSub(practiceId: string, name: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/practices/${practiceId}/subs`, POST({ name })), 'add sub');
}
export async function renameSub(id: string, name: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/subs/${id}`, PATCH({ name })), 'rename sub');
}
export async function deleteSub(id: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/subs/${id}`, { method: 'DELETE' }), 'delete sub');
}
export async function addSubIndustry(industryId: string, name: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/industries/${industryId}/subs`, POST({ name })), 'add sub-industry');
}
export async function renameSubIndustry(id: string, name: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/subindustries/${id}`, PATCH({ name })), 'rename sub-industry');
}
export async function deleteSubIndustry(id: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/subindustries/${id}`, { method: 'DELETE' }), 'delete sub-industry');
}
export async function addFlat(axis: FlatAxis, name: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/flat/${axis}`, POST({ name })), 'add');
}
export async function renameFlat(axis: FlatAxis, id: string, name: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/flat/${axis}/${id}`, PATCH({ name })), 'rename');
}
export async function deleteFlat(axis: FlatAxis, id: string) {
  return taxJson(await fetch(`/api/taxonomy-manager/flat/${axis}/${id}`, { method: 'DELETE' }), 'delete');
}
export async function reorderFlat(axis: FlatAxis, ids: string[]) {
  return taxJson(await fetch(`/api/taxonomy-manager/flat/${axis}/reorder`, POST({ ids })), 'reorder');
}
export async function toggleCoverage(geographyId: string, practiceId: string, industryId: string) {
  return taxJson(
    await fetch('/api/taxonomy-manager/coverage/toggle', POST({ geographyId, practiceId, industryId })),
    'toggle coverage',
  );
}

export async function fetchAsset(id: string): Promise<AssetDetail> {
  const res = await okOrThrow(await fetch(`/api/assets/${id}`), `/api/assets/${id}`);
  return res.json();
}

export async function setEntityDecision(
  id: string,
  args: { index?: number; decision: EntityDecision; bulk?: boolean },
): Promise<AssetDetail> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/entity-decision`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args),
    }),
    `/api/assets/${id}/entity-decision`,
  );
  return res.json();
}

export async function finishReview(
  id: string,
  route: 'publish' | 'signoff',
  notes?: string,
): Promise<void> {
  await okOrThrow(
    await fetch(`/api/assets/${id}/finish-review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ route, notes }),
    }),
    `/api/assets/${id}/finish-review`,
  );
}

/** Step 2a — run live AI de-identification over the asset's document text. */
export async function anonymizeAsset(id: string): Promise<AnonymizeResult> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/anonymize`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    }),
    `/api/assets/${id}/anonymize`,
  );
  return res.json();
}

/** Step 2b — distill a reusable framework from anonymized text at a chosen
 *  generalization level, optionally revised against reviewer feedback. */
export type SiblingDoc = {
  id: string;
  title: string;
  confidentialityTier: number | null;
  lifecycleState: string | null;
  engagementName: string | null;
};

/** Other documents from the same engagement — for multi-doc framework synthesis. */
export async function fetchSiblings(id: string): Promise<SiblingDoc[]> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/siblings`),
    `/api/assets/${id}/siblings`,
  );
  return res.json();
}

export async function extractFramework(
  id: string,
  args: {
    anonymizedText: string;
    level: GeneralizationLevel;
    feedback?: string;
    template?: string;
    /** Sibling asset ids to fold into one combined framework. */
    bundleAssetIds?: string[];
  },
): Promise<FrameworkResult & { combinedCount?: number }> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/extract-framework`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args),
    }),
    `/api/assets/${id}/extract-framework`,
  );
  return res.json();
}

/** Open the interactive redaction viewer: document text + spans to render. */
export async function fetchRedactionDoc(id: string): Promise<RedactionDoc> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/redaction-doc`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    }),
    `/api/assets/${id}/redaction-doc`,
  );
  return res.json();
}

/** Persist the reviewer's redaction set (kept/redacted + manual spans). */
export async function saveRedactions(
  id: string,
  spans: RedactionSpan[],
): Promise<{ ok: boolean; count: number }> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/redactions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ spans }),
    }),
    `/api/assets/${id}/redactions`,
  );
  return res.json();
}

/** Manually (re)assign an asset's review category (triage route). Moves it
 *  between the Uploaded Today / Awaiting-Review route sections. */
export async function setAssetCategory(id: string, route: string): Promise<void> {
  await okOrThrow(
    await fetch(`/api/assets/${id}/category`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ route }),
    }),
    `/api/assets/${id}/category`,
  );
}

// --- Discover feedback: rate a recommendation + flag stale/inaccurate -------
export type AssetFeedback = {
  relevance: number | null;
  applicability: number | null;
  flagged: boolean;
  flagReason: string | null;
  flagNote: string | null;
};

export async function fetchAssetFeedback(id: string): Promise<AssetFeedback> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/feedback`),
    `/api/assets/${id}/feedback`,
  );
  return res.json();
}

/** Rate how useful the recommendation was (feedback on the tool, 1–5). */
export async function rateAsset(
  id: string,
  args: { relevance?: number | null; applicability?: number | null },
): Promise<AssetFeedback> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/rating`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args),
    }),
    `/api/assets/${id}/rating`,
  );
  return res.json();
}

/** Flag (or clear a flag on) an asset as out-of-date or inaccurate. */
export async function flagAsset(
  id: string,
  args: { flagged: boolean; reason?: string | null; note?: string | null },
): Promise<AssetFeedback> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/flag`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args),
    }),
    `/api/assets/${id}/flag`,
  );
  return res.json();
}

// --- Discover Organizer: personal collections + smart folders ---------------
export type OrganizerItem = { id: string; title: string; addedAt: string | null };
export type OrganizerFolder = { id: string; name: string; criteria: Record<string, unknown>; createdAt: string | null };
export type Organizer = {
  reviewed: OrganizerItem[];
  saved: OrganizerItem[];
  downloaded: OrganizerItem[];
  folders: OrganizerFolder[];
};

export async function fetchOrganizer(): Promise<Organizer> {
  const res = await okOrThrow(await fetch('/api/me/organizer'), '/api/me/organizer');
  return res.json();
}

export async function setOrganizerBucket(
  assetId: string,
  bucket: 'reviewed' | 'saved' | 'downloaded',
  on: boolean,
): Promise<Organizer> {
  const res = await okOrThrow(
    await fetch('/api/me/organizer/bucket', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ assetId, bucket, on }),
    }),
    '/api/me/organizer/bucket',
  );
  return res.json();
}

export async function createOrganizerFolder(
  name: string,
  criteria: Record<string, unknown>,
): Promise<Organizer> {
  const res = await okOrThrow(
    await fetch('/api/me/organizer/folders', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, criteria }),
    }),
    '/api/me/organizer/folders',
  );
  return res.json();
}

export async function deleteOrganizerFolder(id: string): Promise<Organizer> {
  const res = await okOrThrow(
    await fetch(`/api/me/organizer/folders/${encodeURIComponent(id)}`, { method: 'DELETE' }),
    '/api/me/organizer/folders',
  );
  return res.json();
}

export type NudgeDraft = {
  asset_id: string;
  asset_title: string;
  to_name: string;
  to_email: string;
  subject: string;
  body: string;
};

export async function fetchNudgeDraft(id: string): Promise<NudgeDraft> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/nudge-draft`),
    `/api/assets/${id}/nudge-draft`,
  );
  return res.json();
}

export async function rewriteEmail(body: string, tone?: string): Promise<string> {
  const res = await okOrThrow(
    await fetch('/api/email/rewrite', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ body, tone }),
    }),
    '/api/email/rewrite',
  );
  return (await res.json()).body as string;
}

export async function sendNudge(
  id: string,
  args: { to: string; subject: string; body: string },
): Promise<void> {
  await okOrThrow(
    await fetch(`/api/assets/${id}/nudge`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args),
    }),
    `/api/assets/${id}/nudge`,
  );
}

export async function fetchSignoffQueue(): Promise<SignoffRow[]> {
  const res = await okOrThrow(await fetch('/api/signoff'), '/api/signoff');
  return res.json();
}

export async function signoffDecide(id: string, approve: boolean, notes?: string): Promise<void> {
  await okOrThrow(
    await fetch(`/api/signoff/${id}/decide`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ approve, notes }),
    }),
    `/api/signoff/${id}/decide`,
  );
}

export type DiscoverQuery = {
  q?: string;
  persona?: string;
  contentType?: string;
  format?: string;
  practice?: string;
  industry?: string;
  geography?: string;
  tier?: number;
  template?: string;
  assetCategory?: string;
  topicArea?: string;
  topicSub?: string;
};

export async function fetchDiscover(opts: DiscoverQuery = {}): Promise<DiscoverResult> {
  const qs = new URLSearchParams();
  if (opts.q) qs.set('q', opts.q);
  if (opts.persona) qs.set('persona', opts.persona);
  if (opts.contentType) qs.set('contentType', opts.contentType);
  if (opts.format) qs.set('format', opts.format);
  if (opts.practice) qs.set('practice', opts.practice);
  if (opts.industry) qs.set('industry', opts.industry);
  if (opts.geography) qs.set('geography', opts.geography);
  if (opts.tier != null) qs.set('tier', String(opts.tier));
  if (opts.template) qs.set('template', opts.template);
  if (opts.assetCategory) qs.set('assetCategory', opts.assetCategory);
  if (opts.topicArea) qs.set('topicArea', opts.topicArea);
  if (opts.topicSub) qs.set('topicSub', opts.topicSub);
  const res = await okOrThrow(await fetch(`/api/discover?${qs}`), '/api/discover');
  return res.json();
}

/** Governed facets for the Discover tag search. */
export type DiscoverFacets = {
  contentTypes: string[];
  formats: string[];
  practices: string[];
  industries: string[];
  geographies: string[];
  tiers: number[];
  templates: string[];
  assetCategories: string[];
  topicAreas: string[];
  topicSubs: string[];
};

export async function fetchDiscoverFacets(): Promise<DiscoverFacets> {
  const res = await okOrThrow(await fetch('/api/discover/facets'), '/api/discover/facets');
  return res.json();
}

// --- Default relevance view (Salesforce-driven, before search) --------------
export type SfEngagement = {
  engagementId: string;
  name: string;
  account: string | null;
  industry: string | null;
  practice: string | null;
  geography: string | null;
  stage: string | null;
  status: string | null;
  role: string | null;
};

export type DefaultRelevanceCard = {
  id: string;
  title: string;
  contentType: string | null;
  practice: string | null;
  industry: string | null;
  geography: string | null;
  confidentialityTier: number | null;
  previewUri: string | null;
  reuseCount: number | null;
  relevanceScore: number;
  reason: string;
};

export type DefaultRelevanceView = {
  profile: {
    userEmail: string;
    fullName: string | null;
    function: string | null;
    practice: string | null;
    geography: string | null;
    maxTier: number;
  } | null;
  engagements: SfEngagement[];
  cards: DefaultRelevanceCard[];
};

export async function fetchDefaultRelevance(): Promise<DefaultRelevanceView> {
  const res = await okOrThrow(await fetch('/api/discover/default'), '/api/discover/default');
  return res.json();
}

// --- Expertise graph --------------------------------------------------------
export type ExpertResult = {
  personId: string;
  name: string;
  role: string | null;
  practice: string | null;
  geography: string | null;
  topic: string;
  engagementCount: number;
  monthsSinceLast: number;
  seniority: string | null;
  availability: string | null;
  atRisk: boolean;
  expertScore: number;
  reason: string;
};

export type ExpertsResponse = {
  /** Top-ranked experts for the topic (server caps at 100). */
  experts: ExpertResult[];
  /** Total number of matched experts across the firm (the shortlist is `experts`). */
  total: number;
};

export async function fetchExperts(q: string): Promise<ExpertsResponse> {
  const res = await okOrThrow(
    await fetch(`/api/experts?q=${encodeURIComponent(q)}`),
    '/api/experts',
  );
  return res.json();
}

// --- Tag taxonomy -----------------------------------------------------------
export type TaxonomyDimension = { dimension: string; label: string; values: string[] };

export async function fetchTaxonomy(): Promise<TaxonomyDimension[]> {
  const res = await okOrThrow(await fetch('/api/taxonomy'), '/api/taxonomy');
  return res.json();
}

export async function addTaxonomyValue(
  dimension: string,
  value: string,
  label?: string,
): Promise<TaxonomyDimension[]> {
  const res = await okOrThrow(
    await fetch('/api/taxonomy', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ dimension, value, label }),
    }),
    '/api/taxonomy',
  );
  return res.json();
}

export async function removeTaxonomyValue(
  dimension: string,
  value: string,
): Promise<TaxonomyDimension[]> {
  const res = await okOrThrow(
    await fetch('/api/taxonomy', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ dimension, value }),
    }),
    '/api/taxonomy',
  );
  return res.json();
}

/** Classify-stage suggestion: a proposed Discover classification + keyword tags. */
export type ClassificationSuggestion = {
  assetCategory: string | null;
  topicArea: string | null;
  topicSub: string | null;
  keywords: string[];
  live: boolean;
};

/** Ask the FM to suggest an asset_category + topic area/sub + keyword tags for
 *  the de-identified / framework text (Classify stage auto-suggest). */
export async function suggestClassification(
  id: string,
  text: string,
): Promise<ClassificationSuggestion> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/suggest-classification`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    }),
    `/api/assets/${id}/suggest-classification`,
  );
  return res.json();
}

export async function publishFramework(
  id: string,
  args: {
    title?: string;
    bodyMd: string;
    level: GeneralizationLevel;
    tags?: Record<string, string>;
    template?: string;
    tier?: number;
    format?: 'deck' | 'onepager';
    assetCategory?: string;
    topicArea?: string;
    topicSub?: string;
    keywords?: string[];
  },
): Promise<{ id: string; title: string }> {
  const res = await okOrThrow(
    await fetch(`/api/assets/${id}/publish-framework`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(args),
    }),
    `/api/assets/${id}/publish-framework`,
  );
  return res.json();
}

export async function fetchDiscoverSummary(
  opts: { q?: string; persona?: string } = {},
): Promise<string> {
  const qs = new URLSearchParams();
  if (opts.q) qs.set('q', opts.q);
  if (opts.persona) qs.set('persona', opts.persona);
  const res = await okOrThrow(
    await fetch(`/api/discover/summary?${qs}`),
    '/api/discover/summary',
  );
  const data = (await res.json()) as { summary: string };
  return data.summary;
}


export async function fetchPersonas(): Promise<PersonRow[]> {
  const res = await okOrThrow(await fetch('/api/personas'), '/api/personas');
  return res.json();
}

export async function fetchAccessRequests(
  status?: 'pending' | 'approved' | 'denied',
): Promise<AccessRequestRow[]> {
  const qs = status ? `?status=${status}` : '';
  const res = await okOrThrow(
    await fetch(`/api/access-requests${qs}`),
    '/api/access-requests',
  );
  return res.json();
}

export async function requestAccess(assetId: string): Promise<AccessRequestRow> {
  const res = await okOrThrow(
    await fetch('/api/access-requests', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ assetId }),
    }),
    '/api/access-requests',
  );
  return res.json();
}

export async function grantAccess(requestId: string): Promise<void> {
  await okOrThrow(
    await fetch(`/api/access-requests/${requestId}/grant`, { method: 'POST' }),
    `/api/access-requests/${requestId}/grant`,
  );
}

export async function fetchStale(): Promise<StaleCandidate[]> {
  const res = await okOrThrow(await fetch('/api/enrich/stale'), '/api/enrich/stale');
  return res.json();
}

export async function fetchDuplicates(): Promise<DedupCluster[]> {
  const res = await okOrThrow(
    await fetch('/api/enrich/duplicates'),
    '/api/enrich/duplicates',
  );
  return res.json();
}

export async function retireAsset(id: string): Promise<void> {
  await okOrThrow(
    await fetch(`/api/enrich/retire/${id}`, { method: 'POST' }),
    `/api/enrich/retire/${id}`,
  );
}

export async function collapseCluster(cluster: string): Promise<void> {
  await okOrThrow(
    await fetch(`/api/enrich/collapse/${encodeURIComponent(cluster)}`, {
      method: 'POST',
    }),
    `/api/enrich/collapse/${cluster}`,
  );
}

export async function fetchActivity(limit = 20): Promise<ActivityEvent[]> {
  const res = await okOrThrow(
    await fetch(`/api/activity/recent?limit=${limit}`),
    '/api/activity/recent',
  );
  return res.json();
}
