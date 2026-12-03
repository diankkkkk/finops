import {
  text,
  timestamp,
  date,
  uuid,
  integer,
  doublePrecision,
  jsonb,
  pgSchema,
  index,
  uniqueIndex,
  boolean,
} from 'drizzle-orm/pg-core';

/**
 * Lakebase schema, under `app.*` — Meridian Advisory "Firm Knowledge Copilot".
 *
 * Three groups:
 *   1. Chat state      (conversations, messages, feedback) — REUSE AS-IS.
 *   2. Delta mirror    (assets, sanitization_triage, people, access_requests,
 *                      asset_lifecycle) — the OLTP copies of the lakehouse
 *                      gold tables that db/sync.ts pulls at boot.
 *   3. Write-surface   The append-only `emails[]` + `ai_audit_trail[]` JSONB
 *                      on `assets` (and `ai_audit_trail` on `access_requests`)
 *                      power the Activity timeline. The agent's atomic clear
 *                      write appends the redaction/clear decision per row.
 *
 * The primary entity is `assets` (NOT returns). The sanitization console
 * works the in-sanitization queue; the agent's "clear asset" flips
 * lifecycle_state In-sanitization → Cleared and the after (redacted) image
 * takes over.
 */
export const appSchema = pgSchema('app');

// ============================================================================
// Chat state — reuse as-is
// ============================================================================

export const conversations = appSchema.table(
  'conversations',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    userEmail: text('user_email').notNull(),
    title: text('title').notNull(),
    kind: text('kind', { enum: ['default', 'demo_dock'] })
      .notNull()
      .default('default'),
    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
    updatedAt: timestamp('updated_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
  },
  (t) => [
    index('conversations_user_idx').on(t.userEmail, t.updatedAt),
    index('conversations_kind_idx').on(t.userEmail, t.kind),
  ],
);

export const messages = appSchema.table(
  'messages',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    conversationId: uuid('conversation_id')
      .notNull()
      .references(() => conversations.id, { onDelete: 'cascade' }),
    role: text('role', { enum: ['user', 'assistant', 'system'] }).notNull(),
    content: text('content').notNull(),
    position: integer('position').notNull(),
    traceId: text('trace_id'),
    thinking: jsonb('thinking').$type<ThinkingEntry[]>().notNull().default([]),
    error: text('error'),
    canceled: boolean('canceled').notNull().default(false),
    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
  },
  (t) => [
    uniqueIndex('messages_convo_pos_uq').on(t.conversationId, t.position),
  ],
);

export const feedback = appSchema.table(
  'feedback',
  {
    id: uuid('id').primaryKey().defaultRandom(),
    messageId: uuid('message_id')
      .notNull()
      .references(() => messages.id, { onDelete: 'cascade' }),
    userEmail: text('user_email').notNull(),
    value: text('value', { enum: ['up', 'down'] }).notNull(),
    rationale: text('rationale'),
    traceId: text('trace_id'),
    mlflowAssessmentId: text('mlflow_assessment_id'),
    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
  },
  (t) => [index('feedback_message_idx').on(t.messageId)],
);

// ============================================================================
// Delta mirror — Firm Knowledge
// ============================================================================

/**
 * The primary entity. Union of the in-sanitization queue
 * (`gold_sanitization_queue`) and the cleared/discoverable layer
 * (`gold_discoverable_assets`). Carries the before/after preview URIs +
 * detected entities + redaction box coords for the console hero.
 *
 * `lifecycleState` is the demo's pivot: 'in_sanitization' → 'cleared' on the
 * agent's clear write. `sanitized` flips true, `clearedBy`/`clearedAt` stamp,
 * the redaction decision is appended to `aiAuditTrail`.
 */
export const assets = appSchema.table(
  'assets',
  {
    id: text('id').primaryKey(), // asset_id
    title: text('title').notNull(),
    contentType: text('content_type'),
    format: text('format'),
    practice: text('practice'),
    industry: text('industry'),
    geography: text('geography'),
    // Discover classification facets (from the gold layer).
    assetCategory: text('asset_category'),
    topicArea: text('topic_area'),
    topicSub: text('topic_sub'),
    confidentialityTier: integer('confidentiality_tier'), // 0–3
    sourceSystem: text('source_system'),
    nativeFileType: text('native_file_type'),
    previewUri: text('preview_uri'),
    beforePreviewUri: text('before_preview_uri'),
    afterPreviewUri: text('after_preview_uri'),
    ownerPartnerId: text('owner_partner_id'),
    engagementName: text('engagement_name'), // anonymized (client_alias only)
    authorName: text('author_name'),
    createdDate: date('created_date'),
    reuseCount: integer('reuse_count'),
    freshnessScore: doublePrecision('freshness_score'),

    // Lifecycle pivot. 'in_sanitization' rows are the console queue; the
    // agent's clear write moves them to 'cleared'. 'stale'/'retired' surface
    // on the Enrich page.
    lifecycleState: text('lifecycle_state', {
      enum: ['in_sanitization', 'pending_signoff', 'cleared', 'stale', 'retired'],
    })
      .notNull()
      .default('in_sanitization'),
    sanitized: boolean('sanitized').notNull().default(false),
    clearedBy: text('cleared_by'),
    clearedAt: timestamp('cleared_at', { withTimezone: true }),

    // Sanitize-queue sectioning: NULL = newly uploaded (not yet opened for
    // review); stamped with now() the first time the asset's detail is opened
    // in the review console. Splits the in-sanitization queue into
    // "Newly uploaded" vs "In review".
    reviewStartedAt: timestamp('review_started_at', { withTimezone: true }),

    // The reviewer's saved redaction set for the interactive text viewer:
    // detected identifiers (kept vs redacted) + manually added spans, each
    // with a character range into the document text. NULL = never saved (the
    // viewer then seeds from live FM detection). See RedactionSpan below.
    redactions: jsonb('redactions').$type<RedactionSpan[]>(),

    // Per-entity sanitization decisions, set during review. Keyed by the
    // entity's index in detected_entities. { idx: 'keep' | 'remove' }. An
    // empty object means "not yet reviewed"; the default on first render is
    // every detected entity = 'remove' (auto-redaction proposes removal).
    entityDecisions: jsonb('entity_decisions')
      .$type<Record<string, 'keep' | 'remove'>>()
      .notNull()
      .default({}),
    // Sign-off workflow: when a reviewer routes an asset for partner sign-off
    // instead of publishing directly. The owning partner approves in the
    // Sign-off inbox, which publishes (lifecycle → cleared).
    signoffRequestedBy: text('signoff_requested_by'),
    signoffPartnerId: text('signoff_partner_id'),
    signoffDecidedBy: text('signoff_decided_by'),

    // Detection evidence — JSONB arrays mirrored from the gold queue.
    //   detectedEntities: { type, text, page, confidence }[]
    //   redactionBoxCoords: { page, x, y, w, h, entityType }[]
    detectedEntities: jsonb('detected_entities')
      .$type<DetectedEntity[]>()
      .notNull()
      .default([]),
    redactionBoxCoords: jsonb('redaction_box_coords')
      .$type<RedactionBox[]>()
      .notNull()
      .default([]),
    // Pre-computed counts by entity type (from the gold queue).
    countClientName: integer('count_client_name'),
    countPersonPii: integer('count_person_pii'),
    countFinancials: integer('count_financials'),
    countProjectCodename: integer('count_project_codename'),

    // Append-only audit + correspondence (powers the Activity tab timeline).
    emails: jsonb('emails').$type<EmailEntry[]>().notNull().default([]),
    aiAuditTrail: jsonb('ai_audit_trail')
      .$type<AuditEntry[]>()
      .notNull()
      .default([]),

    createdAt: timestamp('created_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
    updatedAt: timestamp('updated_at', { withTimezone: true })
      .notNull()
      .defaultNow(),
  },
  (t) => [
    index('assets_lifecycle_idx').on(t.lifecycleState, t.confidentialityTier),
    index('assets_practice_idx').on(t.practice),
  ],
);

/**
 * Read-only mirror of the triage classifier's batch predictions
 * (`{catalog}.{schema}.gold_sanitization_triage_predictions`, written by the
 * ML notebook). The app never calls the model; sub-ms route lookups come from
 * Lakebase. Refreshed by sync.ts on first boot + on "Reset demo".
 *
 * NOTE: when the predictions table doesn't yet exist, sync falls back to the
 * `triage_route` already on `gold_sanitization_queue`.
 */
export const sanitizationTriage = appSchema.table(
  'sanitization_triage',
  {
    assetId: text('asset_id').primaryKey(),
    predictedRoute: text('predicted_route', {
      enum: ['clear-pass', 'human-review', 'dual-review'],
    }).notNull(),
    routeConfidence: doublePrecision('route_confidence'),
    tier: integer('tier'),
    entityCount: integer('entity_count'),
    predictedAt: timestamp('predicted_at', { withTimezone: true }),
  },
  (t) => [index('triage_route_idx').on(t.predictedRoute)],
);

export const people = appSchema.table('people', {
  id: text('id').primaryKey(), // person_id
  name: text('name').notNull(),
  role: text('role'),
  practice: text('practice'),
  geography: text('geography'),
  entitlementPractices: jsonb('entitlement_practices')
    .$type<string[]>()
    .notNull()
    .default([]),
  entitlementMaxTier: integer('entitlement_max_tier'),
});

export const accessRequests = appSchema.table(
  'access_requests',
  {
    id: text('id').primaryKey(), // request_id
    assetId: text('asset_id'),
    requesterId: text('requester_id'),
    ownerPartnerId: text('owner_partner_id'),
    status: text('status', { enum: ['pending', 'approved', 'denied'] })
      .notNull()
      .default('pending'),
    requestedDate: date('requested_date'),
    decidedDate: date('decided_date'),
    aiAuditTrail: jsonb('ai_audit_trail')
      .$type<AuditEntry[]>()
      .notNull()
      .default([]),
  },
  (t) => [index('access_requests_status_idx').on(t.status)],
);

export const assetLifecycle = appSchema.table(
  'asset_lifecycle',
  {
    assetId: text('asset_id').primaryKey(),
    title: text('title'),
    practice: text('practice'),
    contentType: text('content_type'),
    lifecycleState: text('lifecycle_state'),
    freshnessScore: doublePrecision('freshness_score'),
    isStale: boolean('is_stale'),
    retirementFlag: boolean('retirement_flag'),
    dedupClusterId: text('dedup_cluster_id'),
    isCanonical: boolean('is_canonical'),
    reuseCount: integer('reuse_count'),
    lastReviewedDate: date('last_reviewed_date'),
    ownerPartnerId: text('owner_partner_id'),
    ownerPartnerName: text('owner_partner_name'),
    confidentialityTier: integer('confidentiality_tier'),
    // Append-only audit for retire/collapse actions on the Enrich page.
    aiAuditTrail: jsonb('ai_audit_trail')
      .$type<AuditEntry[]>()
      .notNull()
      .default([]),
  },
  (t) => [index('asset_lifecycle_dedup_idx').on(t.dedupClusterId)],
);

// ============================================================================
// JSONB entry shapes
// ============================================================================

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

/**
 * A reviewer-owned redaction on the document TEXT (the sanitize engine yields
 * text-span detections, not pixel boxes). `start`/`end` are character offsets
 * into the resolved document text. `redact` is the reviewer's decision (true =
 * remove, false = keep). `source` distinguishes an FM-detected identifier from
 * a span the reviewer selected and added by hand.
 */
export type RedactionSpan = {
  start: number;
  end: number;
  entityType: string;
  text: string;
  confidence?: number;
  redact: boolean;
  /** 'detected' = primary FM pass, 'secondary' = second-pass cross-check miss, 'manual' = reviewer-added. */
  source: 'detected' | 'manual' | 'secondary';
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
  action:
    | 'cleared'
    | 'sent_to_dual_review'
    | 'sent_to_signoff'
    | 'signoff_approved'
    | 'signoff_returned'
    | 'rejected'
    | 'access_granted'
    | 'access_denied'
    | 'retired'
    | 'collapsed'
    | 'framework_published'
    | 'note';
  notes?: string;
  tool?: string;
};

export type ThinkingEntry =
  | { kind: 'tool_call'; callId: string; name: string; args: string }
  | { kind: 'tool_output'; callId: string; output: string }
  | { kind: 'intermediate_message'; text: string };
