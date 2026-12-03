/**
 * Types that cross the client/server boundary — Firm Knowledge Copilot.
 * Keep in sync with server/db/queries/returns.ts.
 */

export type LifecycleState =
  | 'in_sanitization'
  | 'pending_signoff'
  | 'cleared'
  | 'stale'
  | 'retired';
export type TriageRoute = 'clear-pass' | 'human-review' | 'dual-review';
export type EntityDecision = 'keep' | 'remove';

export type DetectedEntity = {
  entity_type: 'client_name' | 'person_pii' | 'financials' | 'project_codename';
  text: string;
  page: number;
  confidence: number;
};

export type RedactionBox = {
  page: number;
  x: number;
  y: number;
  w: number;
  h: number;
  entity_type: string;
};

export type EmailEntry = {
  at: string;
  direction: 'outgoing' | 'incoming';
  from?: string;
  to?: string;
  subject: string;
  body: string;
};

export type AuditEntry = {
  at: string;
  by: string;
  action: string;
  notes?: string;
  tool?: string;
};

// --- Sanitization console ---------------------------------------------------

export type QueueRow = {
  id: string;
  title: string;
  contentType: string | null;
  format: string | null;
  confidentialityTier: number | null;
  sourceSystem: string | null;
  nativeFileType: string | null;
  practice: string | null;
  engagementName: string | null;
  ownerPartnerId: string | null;
  authorName: string | null;
  lifecycleState: LifecycleState;
  sanitized: boolean;
  previewUri: string | null;
  beforePreviewUri: string | null;
  afterPreviewUri: string | null;
  predictedRoute: TriageRoute | null;
  routeConfidence: number | null;
  /** Model says clear-pass with confidence ≥ threshold (a reviewer still approves). */
  autoClear?: boolean;
  /** 'model' (real-time endpoint), 'rule' (provisional), or null (batch-scored). */
  scoredBy?: string | null;
  /** ai_classify suggested tier (0 Public … 3 Restricted). */
  aiTier?: number | null;
  countClientName: number | null;
  countPersonPii: number | null;
  countFinancials: number | null;
  countProjectCodename: number | null;
  entityCount: number;
  // NULL = newly uploaded (not yet opened for review); set = in review.
  reviewStartedAt: string | null;
  createdAt: string | null;
};

export type QueueSummary = {
  in_sanitization: number;
  cleared_today: number;
  awaiting_dual_review: number;
  pending_signoff: number;
};

export type QueueFacets = {
  contentTypes: string[];
  formats: string[];
};

export type SignoffRow = {
  id: string;
  title: string;
  confidentialityTier: number | null;
  practice: string | null;
  sourceSystem: string | null;
  engagementName: string | null;
  signoffRequestedBy: string | null;
  signoffPartnerName: string | null;
  entitiesRemoved: number;
  entitiesKept: number;
  previewUri: string | null;
  afterPreviewUri: string | null;
};

export type AssetDetail = {
  id: string;
  title: string;
  contentType: string | null;
  format: string | null;
  confidentialityTier: number | null;
  sourceSystem: string | null;
  nativeFileType: string | null;
  practice: string | null;
  industry: string | null;
  geography: string | null;
  engagementName: string | null;
  ownerPartnerId: string | null;
  ownerPartnerName: string | null;
  authorName: string | null;
  lifecycleState: LifecycleState;
  sanitized: boolean;
  clearedBy: string | null;
  clearedAt: string | null;
  previewUri: string | null;
  beforePreviewUri: string | null;
  afterPreviewUri: string | null;
  reuseCount: number | null;
  freshnessScore: number | null;
  createdDate: string | null;
  predictedRoute: TriageRoute | null;
  routeConfidence: number | null;
  detectedEntities: DetectedEntity[];
  redactionBoxCoords: RedactionBox[];
  countClientName: number | null;
  countPersonPii: number | null;
  countFinancials: number | null;
  countProjectCodename: number | null;
  entityDecisions: Record<string, EntityDecision>;
  signoffRequestedBy: string | null;
  signoffPartnerId: string | null;
  signoffDecidedBy: string | null;
  emails: EmailEntry[];
  aiAuditTrail: AuditEntry[];
};

// --- Discover ---------------------------------------------------------------

export type DiscoverCard = {
  id: string;
  title: string;
  contentType: string | null;
  format: string | null;
  practice: string | null;
  industry: string | null;
  geography: string | null;
  confidentialityTier: number | null;
  sourceSystem: string | null;
  nativeFileType: string | null;
  previewUri: string | null;
  authorName: string | null;
  engagementName: string | null;
  reuseCount: number | null;
  freshnessScore: number | null;
  createdDate: string | null;
  assetCategory: string | null;
  topicArea: string | null;
  topicSub: string | null;
  /** AI taxonomy tags (ai_classify against the Taxonomy Manager); null until tagged. */
  tax?: AssetTax | null;
  entitled: boolean;
  gated: boolean;
};

export type AssetTax = {
  practice: string | null;
  subPractice: string | null;
  industry: string | null;
  subIndustry: string | null;
  geography: string | null;
};

export type DiscoverResult = {
  cards: DiscoverCard[];
  withheldCount: number;
  gatedCards: DiscoverCard[];
  /** Vector Search ranking for the query (asset ids, best-first). Present only
   *  when a query was given; the client blends it with keyword scoring. */
  semanticIds?: string[];
};

export type PersonRow = {
  id: string;
  name: string;
  role: string | null;
  practice: string | null;
  entitlementPractices: string[];
  entitlementMaxTier: number | null;
};

// --- Access requests --------------------------------------------------------

export type AccessRequestRow = {
  id: string;
  assetId: string | null;
  assetTitle: string | null;
  requesterId: string | null;
  requesterName: string | null;
  ownerPartnerId: string | null;
  ownerPartnerName: string | null;
  status: 'pending' | 'approved' | 'denied';
  requestedDate: string | null;
  decidedDate: string | null;
};

// --- Enrich -----------------------------------------------------------------

export type StaleCandidate = {
  assetId: string;
  title: string | null;
  practice: string | null;
  contentType: string | null;
  lifecycleState: string | null;
  freshnessScore: number | null;
  isStale: boolean | null;
  retirementFlag: boolean | null;
  reuseCount: number | null;
  lastReviewedDate: string | null;
  ownerPartnerName: string | null;
  confidentialityTier: number | null;
};

export type DedupMember = {
  assetId: string;
  title: string | null;
  isCanonical: boolean | null;
  lifecycleState: string | null;
  lastReviewedDate: string | null;
  reuseCount: number | null;
};
export type DedupCluster = {
  dedupClusterId: string;
  members: DedupMember[];
};

// --- Activity ---------------------------------------------------------------

export type ActivityEvent = {
  kind: 'audit';
  asset_id: string;
  at: string;
  by: string;
  action: string;
  notes: string | null;
  tool: string | null;
};
