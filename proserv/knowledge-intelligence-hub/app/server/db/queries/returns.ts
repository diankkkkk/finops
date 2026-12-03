/**
 * Domain queries — Meridian Advisory Firm Knowledge Copilot.
 *
 * Primary entity: `app.assets`. Read helpers for the sanitization console
 * (in-sanitization queue + redaction detail), discovery gallery (entitlement-
 * aware), Enrich page (stale/dedup), plus the agent's WRITE helpers:
 *   - clearAsset           — flip In-sanitization → Cleared (the hero write)
 *   - grantAccess          — flip a pending access request to approved
 *   - retireAsset / collapseToCanonical — Enrich-page lighter writes
 *
 * (File kept as queries/returns.ts so the barrel + route imports stay stable;
 *  the exports are the firm-knowledge ones.)
 */
import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';
import type {
  AuditEntry,
  DetectedEntity,
  EmailEntry,
  RedactionBox,
  RedactionSpan,
} from '../schema.js';

export type { AuditEntry, EmailEntry, RedactionSpan } from '../schema.js';

export type LifecycleState =
  | 'in_sanitization'
  | 'pending_signoff'
  | 'cleared'
  | 'stale'
  | 'retired';
export type TriageRoute = 'clear-pass' | 'human-review' | 'dual-review';
export type EntityDecision = 'keep' | 'remove';

// ============================================================================
// Sanitization console — the in-sanitization queue
// ============================================================================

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

const ROUTE_ORDER = sql`CASE t.predicted_route
  WHEN 'dual-review' THEN 0 WHEN 'human-review' THEN 1 ELSE 2 END`;

export type QueueFilters = {
  status?: 'in_sanitization' | 'pending_signoff' | 'cleared' | 'all';
  contentType?: string;
  format?: string;
  tier?: number;
  route?: TriageRoute;
  limit?: number;
};

/**
 * The sanitization queue. By default returns in-sanitization assets sorted
 * dual-review → human-review → clear-pass (most sensitive on top), with the
 * Northstar deck pinned first. Accepts facet filters (content type, format,
 * tier, triage route) and a status selector that also covers pending sign-off
 * and recently cleared rows.
 */
export async function listQueue(
  db: AppDb,
  opts: QueueFilters & { includeCleared?: boolean } = {},
): Promise<QueueRow[]> {
  const limit = opts.limit ?? 500;
  const status = opts.status ?? (opts.includeCleared ? 'all' : 'in_sanitization');
  const stateFilter =
    status === 'all'
      ? sql`a.lifecycle_state IN ('in_sanitization', 'pending_signoff', 'cleared')`
      : sql`a.lifecycle_state = ${status}`;
  const facets = [stateFilter];
  if (opts.contentType) facets.push(sql`a.content_type = ${opts.contentType}`);
  if (opts.format) facets.push(sql`a.format = ${opts.format}`);
  if (opts.tier != null) facets.push(sql`a.confidentiality_tier = ${opts.tier}`);
  if (opts.route) facets.push(sql`t.predicted_route = ${opts.route}`);
  const where = sql.join(facets, sql` AND `);
  const result = await db.execute(sql`
    SELECT
      a.id, a.title, a.content_type, a.format, a.confidentiality_tier,
      a.source_system, a.native_file_type, a.practice, a.engagement_name,
      a.owner_partner_id, a.author_name, a.lifecycle_state, a.sanitized,
      a.preview_uri, a.before_preview_uri, a.after_preview_uri,
      a.count_client_name, a.count_person_pii, a.count_financials,
      a.count_project_codename, a.review_started_at, a.created_at,
      t.predicted_route, t.route_confidence, t.entity_count,
      t.auto_clear, t.scored_by, t.ai_tier
    FROM app.assets a
    LEFT JOIN app.sanitization_triage t ON t.asset_id = a.id
    WHERE ${where}
    ORDER BY
      CASE WHEN a.id = 'AST-NS-DECK' THEN 0 ELSE 1 END,
      -- Active review work first, so the (potentially hundreds of) cleared
      -- assets in the "Complete" section can never truncate a brand-new upload
      -- out of the result window.
      CASE a.lifecycle_state
        WHEN 'in_sanitization' THEN 0 WHEN 'pending_signoff' THEN 1 ELSE 2 END,
      ${ROUTE_ORDER},
      t.route_confidence DESC NULLS LAST,
      a.created_at DESC NULLS LAST
    LIMIT ${limit}
  `);
  return (result.rows as Array<Record<string, unknown>>).map(toQueueRow);
}

/** Distinct facet values for the queue filter controls. */
export async function queueFacets(db: AppDb): Promise<{
  contentTypes: string[];
  formats: string[];
}> {
  const rows = await db.execute(sql`
    SELECT DISTINCT content_type, format FROM app.assets
    WHERE lifecycle_state IN ('in_sanitization', 'pending_signoff')
  `);
  const ct = new Set<string>();
  const fmt = new Set<string>();
  for (const r of rows.rows as Array<Record<string, unknown>>) {
    if (r.content_type) ct.add(r.content_type as string);
    if (r.format) fmt.add(r.format as string);
  }
  return {
    contentTypes: [...ct].sort(),
    formats: [...fmt].sort(),
  };
}

function toQueueRow(r: Record<string, unknown>): QueueRow {
  const route = r.predicted_route as string | null;
  return {
    id: r.id as string,
    title: r.title as string,
    contentType: (r.content_type as string) ?? null,
    format: (r.format as string) ?? null,
    confidentialityTier:
      r.confidentiality_tier === null ? null : Number(r.confidentiality_tier),
    sourceSystem: (r.source_system as string) ?? null,
    nativeFileType: (r.native_file_type as string) ?? null,
    practice: (r.practice as string) ?? null,
    engagementName: (r.engagement_name as string) ?? null,
    ownerPartnerId: (r.owner_partner_id as string) ?? null,
    authorName: (r.author_name as string) ?? null,
    lifecycleState: r.lifecycle_state as LifecycleState,
    sanitized: Boolean(r.sanitized),
    previewUri: (r.preview_uri as string) ?? null,
    beforePreviewUri: (r.before_preview_uri as string) ?? null,
    afterPreviewUri: (r.after_preview_uri as string) ?? null,
    predictedRoute:
      route === 'dual-review' || route === 'human-review' || route === 'clear-pass'
        ? route
        : null,
    routeConfidence: r.route_confidence === null ? null : Number(r.route_confidence),
    autoClear: r.auto_clear === true,
    scoredBy: (r.scored_by as string) ?? null,
    aiTier: r.ai_tier == null ? null : Number(r.ai_tier),
    countClientName: r.count_client_name === null ? null : Number(r.count_client_name),
    countPersonPii: r.count_person_pii === null ? null : Number(r.count_person_pii),
    countFinancials: r.count_financials === null ? null : Number(r.count_financials),
    countProjectCodename:
      r.count_project_codename === null ? null : Number(r.count_project_codename),
    entityCount: r.entity_count === null ? 0 : Number(r.entity_count),
    reviewStartedAt: r.review_started_at ? String(r.review_started_at) : null,
    createdAt: r.created_at ? String(r.created_at) : null,
  };
}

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

export async function getAsset(db: AppDb, id: string): Promise<AssetDetail | null> {
  const result = await db.execute(sql`
    SELECT
      a.*,
      t.predicted_route, t.route_confidence,
      p.name AS owner_partner_name
    FROM app.assets a
    LEFT JOIN app.sanitization_triage t ON t.asset_id = a.id
    LEFT JOIN app.people p ON p.id = a.owner_partner_id
    WHERE a.id = ${id}
    LIMIT 1
  `);
  const r = result.rows[0] as Record<string, unknown> | undefined;
  if (!r) return null;
  const route = r.predicted_route as string | null;
  return {
    id: r.id as string,
    title: r.title as string,
    contentType: (r.content_type as string) ?? null,
    format: (r.format as string) ?? null,
    confidentialityTier:
      r.confidentiality_tier === null ? null : Number(r.confidentiality_tier),
    sourceSystem: (r.source_system as string) ?? null,
    nativeFileType: (r.native_file_type as string) ?? null,
    practice: (r.practice as string) ?? null,
    industry: (r.industry as string) ?? null,
    geography: (r.geography as string) ?? null,
    engagementName: (r.engagement_name as string) ?? null,
    ownerPartnerId: (r.owner_partner_id as string) ?? null,
    ownerPartnerName: (r.owner_partner_name as string) ?? null,
    authorName: (r.author_name as string) ?? null,
    lifecycleState: r.lifecycle_state as LifecycleState,
    sanitized: Boolean(r.sanitized),
    clearedBy: (r.cleared_by as string) ?? null,
    clearedAt: r.cleared_at ? String(r.cleared_at) : null,
    previewUri: (r.preview_uri as string) ?? null,
    beforePreviewUri: (r.before_preview_uri as string) ?? null,
    afterPreviewUri: (r.after_preview_uri as string) ?? null,
    reuseCount: r.reuse_count === null ? null : Number(r.reuse_count),
    freshnessScore: r.freshness_score === null ? null : Number(r.freshness_score),
    createdDate: (r.created_date as string) ?? null,
    predictedRoute:
      route === 'dual-review' || route === 'human-review' || route === 'clear-pass'
        ? route
        : null,
    routeConfidence: r.route_confidence === null ? null : Number(r.route_confidence),
    detectedEntities: (r.detected_entities as DetectedEntity[]) ?? [],
    redactionBoxCoords: (r.redaction_box_coords as RedactionBox[]) ?? [],
    countClientName: r.count_client_name === null ? null : Number(r.count_client_name),
    countPersonPii: r.count_person_pii === null ? null : Number(r.count_person_pii),
    countFinancials: r.count_financials === null ? null : Number(r.count_financials),
    countProjectCodename:
      r.count_project_codename === null ? null : Number(r.count_project_codename),
    entityDecisions: (r.entity_decisions as Record<string, EntityDecision>) ?? {},
    signoffRequestedBy: (r.signoff_requested_by as string) ?? null,
    signoffPartnerId: (r.signoff_partner_id as string) ?? null,
    signoffDecidedBy: (r.signoff_decided_by as string) ?? null,
    emails: (r.emails as EmailEntry[]) ?? [],
    aiAuditTrail: (r.ai_audit_trail as AuditEntry[]) ?? [],
  };
}

export async function queueSummary(db: AppDb) {
  const rows = await db.execute(sql`
    SELECT
      COUNT(*) FILTER (WHERE a.lifecycle_state = 'in_sanitization')::int AS in_sanitization,
      COUNT(*) FILTER (WHERE a.lifecycle_state = 'cleared' AND a.cleared_at IS NOT NULL
        AND a.cleared_at::date = now()::date)::int AS cleared_today,
      COUNT(*) FILTER (WHERE a.lifecycle_state = 'in_sanitization'
        AND t.predicted_route = 'dual-review')::int AS awaiting_dual_review
    FROM app.assets a
    LEFT JOIN app.sanitization_triage t ON t.asset_id = a.id
  `);
  const r = (rows.rows[0] ?? {}) as Record<string, unknown>;
  const signoff = await db.execute(sql`
    SELECT COUNT(*)::int AS n FROM app.assets WHERE lifecycle_state = 'pending_signoff'
  `);
  return {
    in_sanitization: Number(r.in_sanitization ?? 0),
    cleared_today: Number(r.cleared_today ?? 0),
    awaiting_dual_review: Number(r.awaiting_dual_review ?? 0),
    pending_signoff: Number((signoff.rows[0] as { n: number })?.n ?? 0),
  };
}

// ============================================================================
// WRITE — per-entity review + publish / sign-off workflow
// ============================================================================

/**
 * Set the keep/remove decision for a single detected entity (by its index in
 * detected_entities), or for ALL entities at once (bulk approve/restore).
 * Decisions accumulate in the entity_decisions JSONB map.
 */
export async function setEntityDecision(
  db: AppDb,
  args: {
    assetId: string;
    userEmail: string;
    index?: number; // single entity
    decision: EntityDecision;
    bulk?: boolean; // apply to all detected entities
  },
): Promise<AssetDetail | null> {
  const cur = await db.execute(sql`
    SELECT detected_entities, entity_decisions FROM app.assets WHERE id = ${args.assetId}
  `);
  const row = cur.rows[0] as
    | { detected_entities: DetectedEntity[]; entity_decisions: Record<string, EntityDecision> }
    | undefined;
  if (!row) throw new Error(`Asset ${args.assetId} not found`);
  const decisions: Record<string, EntityDecision> = { ...(row.entity_decisions ?? {}) };
  if (args.bulk) {
    const n = (row.detected_entities ?? []).length;
    for (let i = 0; i < n; i++) decisions[String(i)] = args.decision;
  } else if (args.index != null) {
    decisions[String(args.index)] = args.decision;
  }
  await db.execute(sql`
    UPDATE app.assets
    SET entity_decisions = ${JSON.stringify(decisions)}::jsonb, updated_at = now()
    WHERE id = ${args.assetId}
  `);
  return getAsset(db, args.assetId);
}

export type PublishResult = {
  asset_id: string;
  title: string;
  entities_removed: number;
  entities_kept: number;
  outcome: 'cleared' | 'pending_signoff' | 'noop';
  already_decided: boolean;
};

/**
 * Count keep/remove from the entity_decisions map, defaulting any entity that
 * has not been explicitly decided to 'remove' (auto-redaction proposes
 * removing everything detected).
 */
function tallyDecisions(
  entities: DetectedEntity[],
  decisions: Record<string, EntityDecision>,
): { removed: number; kept: number } {
  let removed = 0;
  let kept = 0;
  entities.forEach((_, i) => {
    const d = decisions[String(i)] ?? 'remove';
    if (d === 'keep') kept++;
    else removed++;
  });
  return { removed, kept };
}

/**
 * Finish review. `route` decides the outcome:
 *   - 'publish'  → lifecycle 'cleared', sanitized true, discoverable now.
 *   - 'signoff'  → lifecycle 'pending_signoff', routed to the owning partner.
 * One atomic UPDATE, re-asserting status='in_sanitization' so it can't drift.
 */
export async function finishReview(
  db: AppDb,
  args: {
    assetId: string;
    userEmail: string;
    route: 'publish' | 'signoff';
    notes?: string;
  },
): Promise<PublishResult> {
  return db.transaction(async (tx) => {
    const cur = await tx.execute(sql`
      SELECT id, title, lifecycle_state, owner_partner_id,
             detected_entities, entity_decisions
      FROM app.assets WHERE id = ${args.assetId} FOR UPDATE
    `);
    const row = cur.rows[0] as
      | {
          id: string;
          title: string;
          lifecycle_state: string;
          owner_partner_id: string | null;
          detected_entities: DetectedEntity[];
          entity_decisions: Record<string, EntityDecision>;
        }
      | undefined;
    if (!row) throw new Error(`Asset ${args.assetId} not found`);
    const { removed, kept } = tallyDecisions(
      row.detected_entities ?? [],
      row.entity_decisions ?? {},
    );
    if (row.lifecycle_state !== 'in_sanitization') {
      return {
        asset_id: row.id,
        title: row.title,
        entities_removed: removed,
        entities_kept: kept,
        outcome: 'noop' as const,
        already_decided: true,
      };
    }
    if (args.route === 'signoff') {
      const audit: AuditEntry = {
        at: new Date().toISOString(),
        by: args.userEmail,
        action: 'sent_to_signoff',
        notes:
          args.notes ??
          `Reviewed (${removed} redacted, ${kept} kept). Routed to ${row.owner_partner_id ?? 'partner'} for sign-off.`,
        tool: 'send_for_signoff',
      };
      await tx.execute(sql`
        UPDATE app.assets
        SET lifecycle_state = 'pending_signoff',
            signoff_requested_by = ${args.userEmail},
            signoff_partner_id = ${row.owner_partner_id},
            updated_at = now(),
            ai_audit_trail = ai_audit_trail || ${JSON.stringify([audit])}::jsonb
        WHERE id = ${args.assetId} AND lifecycle_state = 'in_sanitization'
      `);
      return {
        asset_id: row.id,
        title: row.title,
        entities_removed: removed,
        entities_kept: kept,
        outcome: 'pending_signoff' as const,
        already_decided: false,
      };
    }
    const audit: AuditEntry = {
      at: new Date().toISOString(),
      by: args.userEmail,
      action: 'cleared',
      notes:
        args.notes ??
        `Published. ${removed} entities redacted, ${kept} kept. Sanitized version is discoverable.`,
      tool: 'publish_asset',
    };
    await tx.execute(sql`
      UPDATE app.assets
      SET lifecycle_state = 'cleared', sanitized = true,
          cleared_by = ${args.userEmail}, cleared_at = now(), updated_at = now(),
          ai_audit_trail = ai_audit_trail || ${JSON.stringify([audit])}::jsonb
      WHERE id = ${args.assetId} AND lifecycle_state = 'in_sanitization'
    `);
    return {
      asset_id: row.id,
      title: row.title,
      entities_removed: removed,
      entities_kept: kept,
      outcome: 'cleared' as const,
      already_decided: false,
    };
  });
}

/** Backwards-compatible alias used by the agent's clear tool: publish path. */
export async function clearAsset(
  db: AppDb,
  args: { assetId: string; userEmail: string; notes?: string },
): Promise<PublishResult> {
  return finishReview(db, { ...args, route: 'publish' });
}

// ---- Nudge the owning partner (email) ---------------------------------------

export type NudgeDraft = {
  asset_id: string;
  asset_title: string;
  to_name: string;
  to_email: string;
  subject: string;
  body: string;
};

function emailFor(name: string | null): string {
  if (!name) return 'partner@meridian-advisory.example';
  const slug = name.toLowerCase().replace(/[^a-z]+/g, '.').replace(/^\.|\.$/g, '');
  return `${slug}@meridian-advisory.example`;
}

/** Build a default nudge email to the asset's owning partner. */
export async function nudgeDraft(db: AppDb, assetId: string): Promise<NudgeDraft> {
  const rows = await db.execute(sql`
    SELECT a.id, a.title, a.owner_partner_id, a.engagement_name, a.confidentiality_tier,
           p.name AS owner_name
    FROM app.assets a
    LEFT JOIN app.people p ON p.id = a.owner_partner_id
    WHERE a.id = ${assetId}
  `);
  const r = rows.rows[0] as
    | { id: string; title: string; owner_name: string | null; engagement_name: string | null }
    | undefined;
  if (!r) throw new Error(`Asset ${assetId} not found`);
  const name = r.owner_name ?? 'Partner';
  const first = name.split(' ')[0];
  const subject = `Action needed: clear "${r.title}" for reuse`;
  const body =
    `Hi ${first},\n\n` +
    `Your engagement asset "${r.title}"${r.engagement_name ? ` from ${r.engagement_name}` : ''} ` +
    `is waiting in the sanitization queue. Once you review the flagged client and personal ` +
    `details, we can publish a sanitized version for the wider firm to reuse.\n\n` +
    `Could you take a look this week? It takes about two minutes in the Firm Knowledge console.\n\n` +
    `Thanks,\nThe Knowledge team`;
  return {
    asset_id: r.id,
    asset_title: r.title,
    to_name: name,
    to_email: emailFor(r.owner_name),
    subject,
    body,
  };
}

/** Record a sent nudge: append an email entry + audit on the asset. */
export async function recordNudge(
  db: AppDb,
  args: { assetId: string; userEmail: string; to: string; subject: string; body: string },
): Promise<{ asset_id: string; sent: boolean }> {
  const email: EmailEntry = {
    at: new Date().toISOString(),
    direction: 'outgoing',
    from: args.userEmail,
    to: args.to,
    subject: args.subject,
    body: args.body,
  };
  const audit: AuditEntry = {
    at: new Date().toISOString(),
    by: args.userEmail,
    action: 'note',
    notes: `Nudge sent to ${args.to} to review and clear this asset.`,
    tool: 'nudge_owner',
  };
  await db.execute(sql`
    UPDATE app.assets
    SET emails = emails || ${JSON.stringify([email])}::jsonb,
        ai_audit_trail = ai_audit_trail || ${JSON.stringify([audit])}::jsonb,
        updated_at = now()
    WHERE id = ${args.assetId}
  `);
  return { asset_id: args.assetId, sent: true };
}

// ---- Partner sign-off inbox -------------------------------------------------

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

export async function listSignoffQueue(db: AppDb): Promise<SignoffRow[]> {
  const rows = await db.execute(sql`
    SELECT a.id, a.title, a.confidentiality_tier, a.practice, a.source_system,
           a.engagement_name, a.signoff_requested_by, a.preview_uri,
           a.after_preview_uri, a.detected_entities, a.entity_decisions,
           p.name AS signoff_partner_name
    FROM app.assets a
    LEFT JOIN app.people p ON p.id = a.signoff_partner_id
    WHERE a.lifecycle_state = 'pending_signoff'
    ORDER BY a.updated_at DESC
  `);
  return (rows.rows as Array<Record<string, unknown>>).map((r) => {
    const { removed, kept } = tallyDecisions(
      (r.detected_entities as DetectedEntity[]) ?? [],
      (r.entity_decisions as Record<string, EntityDecision>) ?? {},
    );
    return {
      id: r.id as string,
      title: r.title as string,
      confidentialityTier:
        r.confidentiality_tier === null ? null : Number(r.confidentiality_tier),
      practice: (r.practice as string) ?? null,
      sourceSystem: (r.source_system as string) ?? null,
      engagementName: (r.engagement_name as string) ?? null,
      signoffRequestedBy: (r.signoff_requested_by as string) ?? null,
      signoffPartnerName: (r.signoff_partner_name as string) ?? null,
      entitiesRemoved: removed,
      entitiesKept: kept,
      previewUri: (r.preview_uri as string) ?? null,
      afterPreviewUri: (r.after_preview_uri as string) ?? null,
    };
  });
}

export async function signoffDecide(
  db: AppDb,
  args: { assetId: string; userEmail: string; approve: boolean; notes?: string },
): Promise<{ asset_id: string; outcome: 'cleared' | 'returned' | 'noop' }> {
  return db.transaction(async (tx) => {
    const cur = await tx.execute(sql`
      SELECT id, lifecycle_state FROM app.assets WHERE id = ${args.assetId} FOR UPDATE
    `);
    const row = cur.rows[0] as { id: string; lifecycle_state: string } | undefined;
    if (!row) throw new Error(`Asset ${args.assetId} not found`);
    if (row.lifecycle_state !== 'pending_signoff') {
      return { asset_id: row.id, outcome: 'noop' as const };
    }
    if (args.approve) {
      const audit: AuditEntry = {
        at: new Date().toISOString(),
        by: args.userEmail,
        action: 'signoff_approved',
        notes: args.notes ?? 'Partner signed off. Sanitized version is discoverable.',
        tool: 'signoff',
      };
      await tx.execute(sql`
        UPDATE app.assets
        SET lifecycle_state = 'cleared', sanitized = true,
            cleared_by = ${args.userEmail}, cleared_at = now(),
            signoff_decided_by = ${args.userEmail}, updated_at = now(),
            ai_audit_trail = ai_audit_trail || ${JSON.stringify([audit])}::jsonb
        WHERE id = ${args.assetId} AND lifecycle_state = 'pending_signoff'
      `);
      return { asset_id: row.id, outcome: 'cleared' as const };
    }
    const audit: AuditEntry = {
      at: new Date().toISOString(),
      by: args.userEmail,
      action: 'signoff_returned',
      notes: args.notes ?? 'Returned to the content manager for more redaction.',
      tool: 'signoff',
    };
    await tx.execute(sql`
      UPDATE app.assets
      SET lifecycle_state = 'in_sanitization',
          signoff_decided_by = ${args.userEmail}, updated_at = now(),
          ai_audit_trail = ai_audit_trail || ${JSON.stringify([audit])}::jsonb
      WHERE id = ${args.assetId} AND lifecycle_state = 'pending_signoff'
    `);
    return { asset_id: row.id, outcome: 'returned' as const };
  });
}

// ============================================================================
// Discover — entitlement-aware gallery over Cleared sanitized derivatives
// ============================================================================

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
  template: string | null;
  /** AI taxonomy tags (ai_classify against the Taxonomy Manager); null until tagged. */
  tax: AssetTax | null;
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
  /** Gated (entitled=false because of tier) cards that can be requested. */
  gatedCards: DiscoverCard[];
};

/**
 * Entitlement-aware discovery. `maxTier` + `practices` define the viewer's
 * scope (Priya = tier 2 / [Strategy, Operations]; Dana = tier 3 / [Strategy]).
 * Returns entitled cards as the gallery, plus a withheld count and the gated
 * (over-tier) cards so the UI can render the "request access" locked card.
 *
 * `query` is a simple text filter against title/practice/industry — the demo's
 * KA semantic search is narrated by the agent; this powers the gallery itself.
 */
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

export async function discoverFacets(db: AppDb): Promise<DiscoverFacets> {
  const rows = await db.execute(sql`
    SELECT content_type, format, practice, industry, geography,
           confidentiality_tier, tags->>'template' AS template,
           asset_category, topic_area, topic_sub
    FROM app.assets
    WHERE lifecycle_state = 'cleared' AND sanitized = true
  `);
  const ct = new Set<string>();
  const fmt = new Set<string>();
  const practices = new Set<string>();
  const industries = new Set<string>();
  const geographies = new Set<string>();
  const tiers = new Set<number>();
  const templates = new Set<string>();
  const assetCategories = new Set<string>();
  const topicAreas = new Set<string>();
  const topicSubs = new Set<string>();
  for (const r of rows.rows as Array<Record<string, unknown>>) {
    if (r.content_type) ct.add(r.content_type as string);
    if (r.format) fmt.add(r.format as string);
    if (r.practice) practices.add(r.practice as string);
    if (r.industry) industries.add(r.industry as string);
    if (r.geography) geographies.add(r.geography as string);
    if (r.confidentiality_tier != null) tiers.add(Number(r.confidentiality_tier));
    if (r.template) templates.add(r.template as string);
    if (r.asset_category) assetCategories.add(r.asset_category as string);
    if (r.topic_area) topicAreas.add(r.topic_area as string);
    if (r.topic_sub) topicSubs.add(r.topic_sub as string);
  }
  return {
    contentTypes: [...ct].sort(),
    formats: [...fmt].sort(),
    practices: [...practices].sort(),
    industries: [...industries].sort(),
    geographies: [...geographies].sort(),
    tiers: [...tiers].sort((a, b) => a - b),
    templates: [...templates].sort(),
    assetCategories: [...assetCategories].sort(),
    topicAreas: [...topicAreas].sort(),
    topicSubs: [...topicSubs].sort(),
  };
}

export type SiblingDoc = {
  id: string;
  title: string;
  confidentialityTier: number | null;
  lifecycleState: string | null;
  engagementName: string | null;
};

/**
 * Other documents from the SAME engagement as `assetId` (by engagement_name),
 * excluding the asset itself. Powers the Generalize stage's "combine sibling
 * docs into one framework" option. Empty when the asset has no engagement.
 */
export async function getEngagementSiblings(
  db: AppDb,
  assetId: string,
): Promise<SiblingDoc[]> {
  const self = await db.execute(
    sql`SELECT engagement_name FROM app.assets WHERE id = ${assetId}`,
  );
  const eng = (self.rows[0] as { engagement_name?: string } | undefined)?.engagement_name;
  if (!eng) return [];
  const rows = await db.execute(sql`
    SELECT id, title, confidentiality_tier, lifecycle_state, engagement_name
    FROM app.assets
    WHERE engagement_name = ${eng} AND id <> ${assetId}
    ORDER BY title
  `);
  return (rows.rows as Array<Record<string, unknown>>).map((r) => ({
    id: r.id as string,
    title: r.title as string,
    confidentialityTier: r.confidentiality_tier == null ? null : Number(r.confidentiality_tier),
    lifecycleState: (r.lifecycle_state as string) ?? null,
    engagementName: (r.engagement_name as string) ?? null,
  }));
}

/** Filler words ignored by Discover keyword matching. */
const KEYWORD_STOPWORDS = new Set([
  'the', 'and', 'for', 'with', 'from', 'into', 'about', 'our', 'any', 'all', 'how', 'what',
  'which', 'who', 'show', 'find', 'give', 'get', 'need', 'want', 'that', 'this', 'these', 'those',
  'have', 'has', 'are', 'was', 'were', 'can', 'you', 'your', 'some', 'docs', 'documents', 'document',
]);

export async function discover(
  db: AppDb,
  args: {
    query?: string;
    maxTier: number;
    practices: string[];
    contentType?: string;
    format?: string;
    // Governed tag filters (the Discover facets): narrow within the entitled set.
    practice?: string;
    industry?: string;
    geography?: string;
    tier?: number;
    template?: string;
    assetCategory?: string;
    topicArea?: string;
    topicSub?: string;
    limit?: number;
    /** Semantically ranked asset ids from Vector Search, best-first. When
     *  provided, discovery selects and orders by these instead of keyword
     *  matching — entitlement is still enforced in the same query. */
    semanticIds?: string[];
  },
): Promise<DiscoverResult> {
  const limit = args.limit ?? 30;
  const q = (args.query ?? '').trim().toLowerCase();
  const practicesArr = args.practices.length ? args.practices : ['__none__'];
  const ctFilter = args.contentType ? sql`AND a.content_type = ${args.contentType}` : sql``;
  const fmtFilter = args.format ? sql`AND a.format = ${args.format}` : sql``;
  // Governed tag/attribute filters chosen on the Discover page.
  const tagFilter = sql.join(
    [
      args.practice ? sql`AND a.practice = ${args.practice}` : sql``,
      args.industry ? sql`AND a.industry = ${args.industry}` : sql``,
      args.geography ? sql`AND a.geography = ${args.geography}` : sql``,
      args.tier != null ? sql`AND a.confidentiality_tier = ${args.tier}` : sql``,
      args.template ? sql`AND a.tags->>'template' = ${args.template}` : sql``,
      args.assetCategory ? sql`AND a.asset_category = ${args.assetCategory}` : sql``,
      args.topicArea ? sql`AND a.topic_area = ${args.topicArea}` : sql``,
      args.topicSub ? sql`AND a.topic_sub = ${args.topicSub}` : sql``,
    ],
    sql` `,
  );

  const useSemantic = Array.isArray(args.semanticIds) && args.semanticIds.length > 0;

  let matchFilter;
  let orderBy;
  if (useSemantic) {
    // Semantic mode: restrict to the VS-ranked ids, order by their rank.
    const ids = args.semanticIds!;
    matchFilter = sql`AND a.id = ANY(${sql`ARRAY[${sql.join(
      ids.map((i) => sql`${i}`),
      sql`, `,
    )}]::text[]`})`;
    // ORDER BY the position of each id in the semantic list (array_position).
    orderBy = sql`array_position(${sql`ARRAY[${sql.join(
      ids.map((i) => sql`${i}`),
      sql`, `,
    )}]::text[]`}, a.id)`;
  } else {
    // Keyword fallback: tokenize, drop stopwords, and match ANY token at a
    // WORD START (Postgres \m) so "for" no longer hits "transformation".
    // Tokens are reduced to [a-z0-9] so they are safe inside the regex.
    const tokens = q
      .split(/[^a-z0-9]+/)
      .filter((t) => t.length >= 3 && !KEYWORD_STOPWORDS.has(t));
    const searchable = sql`concat_ws(' ', a.title, a.industry, a.practice, a.geography, a.content_type,
      a.format, a.asset_category, a.topic_area, a.topic_sub, a.engagement_name, a.author_name)`;
    matchFilter = tokens.length
      ? sql`AND (${sql.join(
          tokens.map((t) => sql`${searchable} ~* ${'\\m' + t}`),
          sql` OR `,
        )})`
      : sql``;
    orderBy = sql`CASE WHEN a.id IN ('AST-NS-MODEL', 'AST-NS-BOARD', 'AST-NS-DECK') THEN 0 ELSE 1 END,
      a.reuse_count DESC NULLS LAST`;
  }

  const result = await db.execute(sql`
    SELECT
      a.id, a.title, a.content_type, a.format, a.practice, a.industry,
      a.geography, a.confidentiality_tier, a.source_system, a.native_file_type,
      a.preview_uri, a.author_name, a.engagement_name, a.reuse_count,
      a.freshness_score, a.created_date,
      a.asset_category, a.topic_area, a.topic_sub, a.tags->>'template' AS template,
      t.practice AS tax_practice, t.sub_practice AS tax_sub_practice, t.industry AS tax_industry,
      t.sub_industry AS tax_sub_industry, t.geography AS tax_geography,
      (a.confidentiality_tier <= ${args.maxTier}
        AND (a.practice IS NULL OR a.practice = ANY(${sql`ARRAY[${sql.join(
          practicesArr.map((p) => sql`${p}`),
          sql`, `,
        )}]::text[]`}))) AS entitled
    FROM app.assets a
    LEFT JOIN app.asset_taxonomy t ON t.asset_id = a.id
    WHERE a.lifecycle_state = 'cleared' AND a.sanitized = true
    ${matchFilter}
    ${ctFilter}
    ${fmtFilter}
    ${tagFilter}
    ORDER BY ${orderBy}
    LIMIT ${limit}
  `);
  const all = (result.rows as Array<Record<string, unknown>>).map((r) => {
    const entitled = Boolean(r.entitled);
    return {
      id: r.id as string,
      title: r.title as string,
      contentType: (r.content_type as string) ?? null,
      format: (r.format as string) ?? null,
      practice: (r.practice as string) ?? null,
      industry: (r.industry as string) ?? null,
      geography: (r.geography as string) ?? null,
      confidentialityTier:
        r.confidentiality_tier === null ? null : Number(r.confidentiality_tier),
      sourceSystem: (r.source_system as string) ?? null,
      nativeFileType: (r.native_file_type as string) ?? null,
      previewUri: (r.preview_uri as string) ?? null,
      authorName: (r.author_name as string) ?? null,
      engagementName: (r.engagement_name as string) ?? null,
      reuseCount: r.reuse_count === null ? null : Number(r.reuse_count),
      freshnessScore: r.freshness_score === null ? null : Number(r.freshness_score),
      createdDate: (r.created_date as string) ?? null,
      assetCategory: (r.asset_category as string) ?? null,
      topicArea: (r.topic_area as string) ?? null,
      topicSub: (r.topic_sub as string) ?? null,
      template: (r.template as string) ?? null,
      tax:
        r.tax_practice || r.tax_industry || r.tax_geography
          ? {
              practice: (r.tax_practice as string) ?? null,
              subPractice: (r.tax_sub_practice as string) ?? null,
              industry: (r.tax_industry as string) ?? null,
              subIndustry: (r.tax_sub_industry as string) ?? null,
              geography: (r.tax_geography as string) ?? null,
            }
          : null,
      entitled,
      gated: !entitled,
    } as DiscoverCard;
  });
  // Gated assets that have a pending/approvable access request route — show as
  // locked cards (request access). Others are silently withheld + counted.
  const gatedIds = new Set(
    (
      await db.execute(sql`
        SELECT asset_id FROM app.access_requests
      `)
    ).rows.map((r) => (r as { asset_id: string }).asset_id),
  );
  const entitled = all.filter((c) => c.entitled);
  const gated = all.filter((c) => !c.entitled && gatedIds.has(c.id));
  const withheldCount = all.filter((c) => !c.entitled && !gatedIds.has(c.id)).length;
  return { cards: entitled, withheldCount, gatedCards: gated };
}

// ============================================================================
// Access requests — Dana approves Priya's Tier-3 request (lighter write chain)
// ============================================================================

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

export async function listAccessRequests(
  db: AppDb,
  opts: { status?: 'pending' | 'approved' | 'denied' } = {},
): Promise<AccessRequestRow[]> {
  const whereStatus = opts.status ? sql`WHERE ar.status = ${opts.status}` : sql``;
  const rows = await db.execute(sql`
    SELECT
      ar.id, ar.asset_id, a.title AS asset_title,
      ar.requester_id, rq.name AS requester_name,
      ar.owner_partner_id, op.name AS owner_partner_name,
      ar.status, ar.requested_date, ar.decided_date
    FROM app.access_requests ar
    LEFT JOIN app.assets a ON a.id = ar.asset_id
    LEFT JOIN app.people rq ON rq.id = ar.requester_id
    LEFT JOIN app.people op ON op.id = ar.owner_partner_id
    ${whereStatus}
    ORDER BY CASE ar.status WHEN 'pending' THEN 0 ELSE 1 END, ar.requested_date DESC
  `);
  return (rows.rows as Array<Record<string, unknown>>).map((r) => ({
    id: r.id as string,
    assetId: (r.asset_id as string) ?? null,
    assetTitle: (r.asset_title as string) ?? null,
    requesterId: (r.requester_id as string) ?? null,
    requesterName: (r.requester_name as string) ?? null,
    ownerPartnerId: (r.owner_partner_id as string) ?? null,
    ownerPartnerName: (r.owner_partner_name as string) ?? null,
    status: r.status as 'pending' | 'approved' | 'denied',
    requestedDate: (r.requested_date as string) ?? null,
    decidedDate: (r.decided_date as string) ?? null,
  }));
}

export type GrantResult = {
  request_id: string;
  asset_id: string | null;
  asset_title: string | null;
  requester_name: string | null;
  granted: boolean;
  already_decided: boolean;
};

/** Find the pending access request for an asset (or by request id). */
export async function findAccessRequest(
  db: AppDb,
  args: { requestId?: string; assetId?: string },
): Promise<AccessRequestRow | null> {
  const rows = await listAccessRequests(db);
  if (args.requestId) return rows.find((r) => r.id === args.requestId) ?? null;
  if (args.assetId)
    return rows.find((r) => r.assetId === args.assetId && r.status === 'pending') ?? null;
  return null;
}

export async function grantAccess(
  db: AppDb,
  args: { requestId: string; userEmail: string; notes?: string },
): Promise<GrantResult> {
  return db.transaction(async (tx) => {
    const cur = await tx.execute(sql`
      SELECT ar.id, ar.asset_id, ar.status, a.title AS asset_title,
             rq.name AS requester_name
      FROM app.access_requests ar
      LEFT JOIN app.assets a ON a.id = ar.asset_id
      LEFT JOIN app.people rq ON rq.id = ar.requester_id
      WHERE ar.id = ${args.requestId}
      FOR UPDATE OF ar
    `);
    const row = cur.rows[0] as
      | { id: string; asset_id: string | null; status: string; asset_title: string | null; requester_name: string | null }
      | undefined;
    if (!row) throw new Error(`Access request ${args.requestId} not found`);
    if (row.status !== 'pending') {
      return {
        request_id: row.id,
        asset_id: row.asset_id,
        asset_title: row.asset_title,
        requester_name: row.requester_name,
        granted: false,
        already_decided: true,
      };
    }
    const audit: AuditEntry = {
      at: new Date().toISOString(),
      by: args.userEmail,
      action: 'access_granted',
      notes: args.notes ?? `Tier-3 access granted to ${row.requester_name ?? 'requester'}.`,
      tool: 'grant_access',
    };
    await tx.execute(sql`
      UPDATE app.access_requests
      SET status = 'approved', decided_date = now()::date,
          ai_audit_trail = ai_audit_trail || ${JSON.stringify([audit])}::jsonb
      WHERE id = ${args.requestId} AND status = 'pending'
    `);
    return {
      request_id: row.id,
      asset_id: row.asset_id,
      asset_title: row.asset_title,
      requester_name: row.requester_name,
      granted: true,
      already_decided: false,
    };
  });
}

// ============================================================================
// Enrich — stale / retirement candidates + dedup clusters
// ============================================================================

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

export async function listStaleCandidates(
  db: AppDb,
  limit = 30,
): Promise<StaleCandidate[]> {
  const rows = await db.execute(sql`
    SELECT asset_id, title, practice, content_type, lifecycle_state,
           freshness_score, is_stale, retirement_flag, reuse_count,
           last_reviewed_date, owner_partner_name, confidentiality_tier
    FROM app.asset_lifecycle
    WHERE (is_stale = true OR retirement_flag = true)
      AND lifecycle_state <> 'Retired'
    ORDER BY retirement_flag DESC NULLS LAST, freshness_score ASC NULLS LAST
    LIMIT ${limit}
  `);
  return (rows.rows as Array<Record<string, unknown>>).map((r) => ({
    assetId: r.asset_id as string,
    title: (r.title as string) ?? null,
    practice: (r.practice as string) ?? null,
    contentType: (r.content_type as string) ?? null,
    lifecycleState: (r.lifecycle_state as string) ?? null,
    freshnessScore: r.freshness_score === null ? null : Number(r.freshness_score),
    isStale: r.is_stale as boolean | null,
    retirementFlag: r.retirement_flag as boolean | null,
    reuseCount: r.reuse_count === null ? null : Number(r.reuse_count),
    lastReviewedDate: (r.last_reviewed_date as string) ?? null,
    ownerPartnerName: (r.owner_partner_name as string) ?? null,
    confidentialityTier:
      r.confidentiality_tier === null ? null : Number(r.confidentiality_tier),
  }));
}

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

export async function listDedupClusters(db: AppDb): Promise<DedupCluster[]> {
  const rows = await db.execute(sql`
    SELECT asset_id, title, dedup_cluster_id, is_canonical, lifecycle_state,
           last_reviewed_date, reuse_count
    FROM app.asset_lifecycle
    WHERE dedup_cluster_id IS NOT NULL AND dedup_cluster_id <> ''
    ORDER BY dedup_cluster_id, is_canonical DESC NULLS LAST
  `);
  const clusters = new Map<string, DedupCluster>();
  for (const r of rows.rows as Array<Record<string, unknown>>) {
    const cid = r.dedup_cluster_id as string;
    if (!clusters.has(cid)) clusters.set(cid, { dedupClusterId: cid, members: [] });
    clusters.get(cid)!.members.push({
      assetId: r.asset_id as string,
      title: (r.title as string) ?? null,
      isCanonical: r.is_canonical as boolean | null,
      lifecycleState: (r.lifecycle_state as string) ?? null,
      lastReviewedDate: (r.last_reviewed_date as string) ?? null,
      reuseCount: r.reuse_count === null ? null : Number(r.reuse_count),
    });
  }
  return [...clusters.values()].filter((c) => c.members.length > 1);
}

export async function retireAsset(
  db: AppDb,
  args: { assetId: string; userEmail: string; notes?: string },
): Promise<{ asset_id: string; retired: boolean }> {
  const audit: AuditEntry = {
    at: new Date().toISOString(),
    by: args.userEmail,
    action: 'retired',
    notes: args.notes ?? 'Retired stale asset — leaves the searchable layer.',
    tool: 'retire_asset',
  };
  await db.execute(sql`
    UPDATE app.asset_lifecycle
    SET lifecycle_state = 'Retired',
        ai_audit_trail = ai_audit_trail || ${JSON.stringify([audit])}::jsonb
    WHERE asset_id = ${args.assetId}
  `);
  // Mirror onto the primary entity so it leaves the discovery gallery.
  await db.execute(sql`
    UPDATE app.assets SET lifecycle_state = 'retired', updated_at = now()
    WHERE id = ${args.assetId}
  `);
  return { asset_id: args.assetId, retired: true };
}

export async function collapseToCanonical(
  db: AppDb,
  args: { dedupClusterId: string; userEmail: string },
): Promise<{ cluster: string; retired_ids: string[]; canonical_id: string | null }> {
  const rows = await db.execute(sql`
    SELECT asset_id, is_canonical FROM app.asset_lifecycle
    WHERE dedup_cluster_id = ${args.dedupClusterId}
  `);
  const members = rows.rows as Array<{ asset_id: string; is_canonical: boolean | null }>;
  const canonical = members.find((m) => m.is_canonical)?.asset_id ?? null;
  const toRetire = members.filter((m) => !m.is_canonical).map((m) => m.asset_id);
  for (const id of toRetire) {
    await retireAsset(db, {
      assetId: id,
      userEmail: args.userEmail,
      notes: `Collapsed into canonical ${canonical ?? '(none)'} (cluster ${args.dedupClusterId}).`,
    });
  }
  return { cluster: args.dedupClusterId, retired_ids: toRetire, canonical_id: canonical };
}

// ============================================================================
// Activity feed — merged audit timeline across assets + access requests
// ============================================================================

export type ActivityEvent = {
  kind: 'audit';
  asset_id: string;
  at: string;
  by: string;
  action: string;
  notes: string | null;
  tool: string | null;
};

export async function recentActivity(
  db: AppDb,
  limit = 20,
): Promise<ActivityEvent[]> {
  const rows = await db.execute(sql`
    SELECT * FROM (
      SELECT a.id AS asset_id, (e->>'at') AS at, (e->>'by') AS by_email,
             (e->>'action') AS action, (e->>'notes') AS notes, (e->>'tool') AS tool
      FROM app.assets a, jsonb_array_elements(a.ai_audit_trail) AS e
      UNION ALL
      SELECT ar.asset_id, (e->>'at') AS at, (e->>'by') AS by_email,
             (e->>'action') AS action, (e->>'notes') AS notes, (e->>'tool') AS tool
      FROM app.access_requests ar, jsonb_array_elements(ar.ai_audit_trail) AS e
      UNION ALL
      SELECT al.asset_id, (e->>'at') AS at, (e->>'by') AS by_email,
             (e->>'action') AS action, (e->>'notes') AS notes, (e->>'tool') AS tool
      FROM app.asset_lifecycle al, jsonb_array_elements(al.ai_audit_trail) AS e
    ) sub
    ORDER BY at DESC NULLS LAST
    LIMIT ${limit}
  `);
  return (rows.rows as Array<Record<string, unknown>>).map((r) => ({
    kind: 'audit' as const,
    asset_id: (r.asset_id as string) ?? '',
    at: (r.at as string) ?? '',
    by: (r.by_email as string) ?? '',
    action: (r.action as string) ?? '',
    notes: (r.notes as string | null) ?? null,
    tool: (r.tool as string | null) ?? null,
  }));
}

// ============================================================================
// People (persona switcher for Discover)
// ============================================================================

export type PersonRow = {
  id: string;
  name: string;
  role: string | null;
  practice: string | null;
  entitlementPractices: string[];
  entitlementMaxTier: number | null;
};

export async function listPersonas(db: AppDb): Promise<PersonRow[]> {
  const rows = await db.execute(sql`
    SELECT id, name, role, practice, entitlement_practices, entitlement_max_tier
    FROM app.people
    WHERE id IN ('PSN-0001', 'PSN-0002', 'PSN-0003')
    ORDER BY id
  `);
  return (rows.rows as Array<Record<string, unknown>>).map((r) => ({
    id: r.id as string,
    name: r.name as string,
    role: (r.role as string) ?? null,
    practice: (r.practice as string) ?? null,
    entitlementPractices: (r.entitlement_practices as string[]) ?? [],
    entitlementMaxTier:
      r.entitlement_max_tier === null ? null : Number(r.entitlement_max_tier),
  }));
}

/**
 * Intake (SUBMIT). Create a fresh in-sanitization asset from an uploaded
 * document, so it enters the governed lifecycle and lands in the Sanitize
 * console. We record metadata only (no bytes) — the demo pivot is that
 * nothing an uploader submits is discoverable until it has been sanitized.
 */
export async function createIntakeAsset(
  db: AppDb,
  a: {
    id: string;
    title: string;
    nativeFileType: string | null;
    tier: number | null;
    practice: string | null;
    uploader: string | null;
    docText?: string | null;
  },
): Promise<void> {
  await db.execute(sql`
    INSERT INTO app.assets
      (id, title, source_system, native_file_type, confidentiality_tier,
       practice, author_name, created_date, created_at, reuse_count,
       lifecycle_state, sanitized, detected_entities, entity_decisions, doc_text)
    VALUES
      (${a.id}, ${a.title}, 'upload', ${a.nativeFileType}, ${a.tier},
       ${a.practice}, ${a.uploader}, current_date, now(), 0,
       'in_sanitization', false, '[]'::jsonb, '{}'::jsonb, ${a.docText ?? null})
    ON CONFLICT (id) DO NOTHING
  `);
}

/** Read stored uploaded document text for an asset (null if none). */
export async function getAssetDocText(
  db: AppDb,
  id: string,
): Promise<string | null> {
  const res = await db.execute(sql`
    SELECT doc_text FROM app.assets WHERE id = ${id} LIMIT 1
  `);
  const r = res.rows[0] as { doc_text: string | null } | undefined;
  return r?.doc_text ?? null;
}

/**
 * Stamp review_started_at the first time an in-sanitization asset is opened
 * for review. Idempotent — only sets it when still NULL, so the row moves from
 * the "Newly uploaded" section to "In review" exactly once. Returns true when
 * it just transitioned (so the caller can reflect the move).
 */
export async function markReviewStarted(db: AppDb, id: string): Promise<boolean> {
  const res = await db.execute(sql`
    UPDATE app.assets
    SET review_started_at = now(), updated_at = now()
    WHERE id = ${id}
      AND review_started_at IS NULL
      AND lifecycle_state = 'in_sanitization'
    RETURNING id
  `);
  return res.rows.length > 0;
}

/**
 * Manually (re)assign an asset's review category (triage route). Upserts the
 * triage row's predicted_route, and stamps review_started_at so a freshly
 * uploaded ("today") doc moves out of the Uploaded Today inbox into the chosen
 * "Awaiting Review" route section. Used by the per-row category toggle.
 */
export async function setAssetCategory(
  db: AppDb,
  { assetId, route }: { assetId: string; route: 'clear-pass' | 'human-review' | 'dual-review' },
): Promise<{ ok: true; assetId: string; route: string }> {
  await db.execute(sql`
    INSERT INTO app.sanitization_triage (asset_id, predicted_route)
    VALUES (${assetId}, ${route})
    ON CONFLICT (asset_id) DO UPDATE SET predicted_route = EXCLUDED.predicted_route
  `);
  await db.execute(sql`
    UPDATE app.assets
    SET review_started_at = COALESCE(review_started_at, now()), updated_at = now()
    WHERE id = ${assetId} AND lifecycle_state = 'in_sanitization'
  `);
  return { ok: true, assetId, route };
}

/** Load the saved redaction set for an asset (null = never saved). */
export async function getRedactionSet(
  db: AppDb,
  id: string,
): Promise<RedactionSpan[] | null> {
  const res = await db.execute(sql`
    SELECT redactions FROM app.assets WHERE id = ${id} LIMIT 1
  `);
  const r = res.rows[0] as { redactions: RedactionSpan[] | null } | undefined;
  return r?.redactions ?? null;
}

/**
 * Persist the reviewer's redaction set (detected kept/redacted + manual spans)
 * and append a note to the audit trail so the History panel records the save.
 */
export async function saveRedactionSet(
  db: AppDb,
  args: { assetId: string; spans: RedactionSpan[]; userEmail: string; note?: string },
): Promise<{ ok: boolean; count: number }> {
  const redactedCount = args.spans.filter((s) => s.redact).length;
  const note: AuditEntry = {
    at: new Date().toISOString(),
    by: args.userEmail,
    action: 'note',
    notes:
      args.note ??
      `Saved redaction set — ${redactedCount} of ${args.spans.length} span(s) marked to redact`,
  };
  const res = await db.execute(sql`
    UPDATE app.assets
    SET redactions = ${JSON.stringify(args.spans)}::jsonb,
        ai_audit_trail = ai_audit_trail || ${JSON.stringify([note])}::jsonb,
        updated_at = now()
    WHERE id = ${args.assetId}
    RETURNING id
  `);
  if (res.rows.length === 0) throw new Error(`Asset ${args.assetId} not found`);
  return { ok: true, count: args.spans.length };
}

/**
 * Publish an approved framework (Step 2b output) as a NEW firm-owned asset in
 * the shared KB — the derivative that Discover surfaces. It lands 'cleared' +
 * 'sanitized' immediately (it carries no client identifiers by construction),
 * inherits the strictest tier of its source, records provenance, and applies
 * governed tags chosen from the admin taxonomy. Returns the new asset id.
 */
export async function publishFramework(
  db: AppDb,
  a: {
    sourceAssetId: string;
    title: string;
    bodyMd: string;
    level: 'max' | 'min';
    publishedBy: string | null;
    tags?: Record<string, string>;
    /** Generation-parameter tags recorded on the published asset (Discover filters on these). */
    template?: string | null; // human label, e.g. "Growth Strategy"
    format?: 'deck' | 'onepager';
    tier?: number; // 0–3 confidentiality tier chosen at publish
    /** Classify-stage choices — persisted as the Discover facet columns so the
     *  published framework is immediately findable via those filters. */
    assetCategory?: string | null;
    topicArea?: string | null;
    topicSub?: string | null;
    /** Free keyword tags chosen by the reviewer (stored in tags.keywords). */
    keywords?: string[];
  },
): Promise<{ id: string; title: string }> {
  return db.transaction(async (tx) => {
    // Read the source for tier + attribute inheritance (provenance).
    const srcRes = await tx.execute(sql`
      SELECT confidentiality_tier, practice, industry, geography, content_type
      FROM app.assets WHERE id = ${a.sourceAssetId} LIMIT 1
    `);
    const src = srcRes.rows[0] as
      | {
          confidentiality_tier: number | null;
          practice: string | null;
          industry: string | null;
          geography: string | null;
          content_type: string | null;
        }
      | undefined;

    // A published framework is firm-owned IP that carries no client data. The
    // reviewer picks its confidentiality tier at publish (default tier 1,
    // firm-internal). NOT the source's confidential tier.
    const tier = a.tier != null && a.tier >= 0 && a.tier <= 3 ? a.tier : 1;
    // The human-facing output format becomes the asset's `format` (so Discover's
    // format facet surfaces it) and is also recorded as a governed tag.
    const formatLabel =
      a.format === 'onepager' ? '1-page summary' : a.format === 'deck' ? 'Slide deck' : 'Document';
    // Governed tags = the taxonomy dimensions + the generation parameters
    // (template / format / tier). These are exactly what Discover filters on.
    const tags: Record<string, string> = { ...(a.tags ?? {}) };
    if (a.template) tags.template = a.template;
    if (a.format) tags.format = formatLabel;
    tags.tier = String(tier);
    // Free keyword tags from the Classify stage — comma-joined into tags.keywords.
    const keywords = (a.keywords ?? [])
      .map((k) => k.trim())
      .filter(Boolean)
      .slice(0, 12);
    if (keywords.length) tags.keywords = keywords.join(', ');
    // Classification facet columns from the Classify stage (fall back to source).
    const assetCategory = a.assetCategory ?? null;
    const topicArea = a.topicArea ?? null;
    const topicSub = a.topicSub ?? null;

    const id = `AST-FW-${Date.now().toString(36).toUpperCase()}${Math.random()
      .toString(36)
      .slice(2, 6)
      .toUpperCase()}`;
    const audit: AuditEntry = {
      at: new Date().toISOString(),
      by: a.publishedBy ?? 'system',
      action: 'framework_published',
      notes: `Reusable framework (${a.level === 'max' ? 'high-level' : 'detailed'}${
        a.template ? `, ${a.template}` : ''
      }) extracted from ${a.sourceAssetId} and published to the shared knowledge base as a ${formatLabel} at tier ${tier}.`,
      tool: 'publish_framework',
    };
    await tx.execute(sql`
      INSERT INTO app.assets
        (id, title, content_type, format, practice, industry, geography,
         asset_category, topic_area, topic_sub,
         confidentiality_tier, source_system, native_file_type, author_name,
         engagement_name, created_date, reuse_count, freshness_score,
         lifecycle_state, sanitized, cleared_by, cleared_at,
         detected_entities, entity_decisions, body_md, derived_from, tags,
         ai_audit_trail)
      VALUES
        (${id}, ${a.title}, 'Framework', ${formatLabel},
         ${(tags.practice ?? src?.practice) ?? null},
         ${(tags.industry ?? src?.industry) ?? null},
         ${(tags.market ?? tags.geography ?? src?.geography) ?? null},
         ${assetCategory}, ${topicArea}, ${topicSub},
         ${tier}, 'firm_knowledge', '.md', ${a.publishedBy},
         'Firm IP (anonymized)', current_date, 0, 1.0,
         'cleared', true, ${a.publishedBy}, now(),
         '[]'::jsonb, '{}'::jsonb, ${a.bodyMd}, ${a.sourceAssetId},
         ${JSON.stringify(tags)}::jsonb, ${JSON.stringify([audit])}::jsonb)
    `);
    return { id, title: a.title };
  });
}

/**
 * Measure. Knowledge-health KPIs computed natively from app.assets — the SAME
 * live Lakebase corpus that drives Discover and Sanitize — so the MEASURE page
 * reflects the real (hundreds-of-assets) corpus rather than the legacy, now
 * empty, app.asset_lifecycle snapshot. Staleness is derived from freshness_score
 * (< 0.3), matching the Enrich page's freshness threshold.
 */
export async function measureKpis(db: AppDb): Promise<Record<string, unknown>> {
  const STALE = sql`(freshness_score IS NOT NULL AND freshness_score < 0.3)`;
  const head = await db.execute(sql`
    SELECT
      COUNT(*)::int AS total,
      COUNT(*) FILTER (WHERE lifecycle_state = 'cleared')::int AS cleared,
      COUNT(*) FILTER (WHERE lifecycle_state = 'in_sanitization')::int AS in_sanitization,
      COUNT(*) FILTER (WHERE ${STALE})::int AS stale,
      COUNT(*) FILTER (WHERE confidentiality_tier >= 2)::int AS tier23,
      COALESCE(SUM(reuse_count), 0)::int AS total_reuse,
      COALESCE(ROUND(AVG(reuse_count)::numeric, 1), 0) AS avg_reuse
    FROM app.assets
  `);
  const byPractice = await db.execute(sql`
    SELECT practice,
           COUNT(*)::int AS n,
           COALESCE(SUM(reuse_count), 0)::int AS reuse,
           COUNT(*) FILTER (WHERE ${STALE})::int AS stale
    FROM app.assets
    WHERE practice IS NOT NULL
    GROUP BY practice
    ORDER BY reuse DESC
    LIMIT 8
  `);
  const byTier = await db.execute(sql`
    SELECT COALESCE(confidentiality_tier, -1)::int AS tier, COUNT(*)::int AS n
    FROM app.assets
    GROUP BY 1 ORDER BY 1
  `);
  return {
    headline: (head.rows as Array<Record<string, unknown>>)[0] ?? {},
    byPractice: byPractice.rows as Array<Record<string, unknown>>,
    byTier: byTier.rows as Array<Record<string, unknown>>,
  };
}

/**
 * Admin MANAGE console KPIs — the DATE-based knowledge-health signals a tool
 * admin acts on. Computed over app.asset_lifecycle (the full corpus mirror of
 * gold_asset_lifecycle), which carries a real last_reviewed_date per asset.
 * "Stale" here means months-since-last-reviewed (a governance signal), NOT the
 * created-age proxy Discover uses.
 */
export async function measureAdminKpis(db: AppDb): Promise<Record<string, unknown>> {
  const ACTIVE = sql`lifecycle_state <> 'Retired'`;
  const head = await db.execute(sql`
    SELECT
      COUNT(*) FILTER (WHERE ${ACTIVE})::int AS active,
      COUNT(*) FILTER (WHERE ${ACTIVE}
        AND last_reviewed_date < (CURRENT_DATE - INTERVAL '18 months'))::int AS stale18,
      COUNT(*) FILTER (WHERE ${ACTIVE}
        AND last_reviewed_date < (CURRENT_DATE - INTERVAL '24 months'))::int AS stale24,
      COUNT(*) FILTER (WHERE ${ACTIVE}
        AND (is_stale = true OR retirement_flag = true))::int AS retirement_candidates,
      COUNT(*) FILTER (WHERE ${ACTIVE}
        AND dedup_cluster_id IS NOT NULL AND dedup_cluster_id <> ''
        AND COALESCE(is_canonical, false) = false)::int AS duplicate_copies,
      COALESCE(ROUND(AVG(
        CASE WHEN last_reviewed_date IS NOT NULL AND ${ACTIVE}
          THEN (CURRENT_DATE - last_reviewed_date) / 30.44 END
      )::numeric, 1), 0) AS avg_months_since_review
    FROM app.asset_lifecycle
  `);
  // Distribution of active content by months-since-last-review, anchored on the
  // same 18-month cutoff the tiles use.
  const bands = await db.execute(sql`
    SELECT
      COUNT(*) FILTER (WHERE months < 6)::int AS b0,
      COUNT(*) FILTER (WHERE months >= 6 AND months < 18)::int AS b1,
      COUNT(*) FILTER (WHERE months >= 18 AND months < 36)::int AS b2,
      COUNT(*) FILTER (WHERE months >= 36)::int AS b3
    FROM (
      SELECT (CURRENT_DATE - last_reviewed_date) / 30.44 AS months
      FROM app.asset_lifecycle
      WHERE last_reviewed_date IS NOT NULL AND ${ACTIVE}
    ) t
  `);
  return {
    headline: (head.rows as Array<Record<string, unknown>>)[0] ?? {},
    ageBands: (bands.rows as Array<Record<string, unknown>>)[0] ?? {},
  };
}
