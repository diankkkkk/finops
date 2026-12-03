import { migrate } from 'drizzle-orm/node-postgres/migrator';
import { sql } from 'drizzle-orm';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import type { AppDb } from './index.js';

/**
 * Idempotent column additions layered on top of the committed migrations.
 * Lets the sanitize-workflow columns (per-entity decisions + sign-off fields)
 * land without regenerating the Drizzle migration set. `ADD COLUMN IF NOT
 * EXISTS` is a no-op once applied, so this is safe on every boot.
 */
export async function ensureWorkflowColumns(db: AppDb): Promise<void> {
  await db.execute(sql`
    ALTER TABLE app.assets
      ADD COLUMN IF NOT EXISTS entity_decisions jsonb NOT NULL DEFAULT '{}'::jsonb,
      ADD COLUMN IF NOT EXISTS signoff_requested_by text,
      ADD COLUMN IF NOT EXISTS signoff_partner_id text,
      ADD COLUMN IF NOT EXISTS signoff_decided_by text
  `);

  // v2 — fully-functional additions layered idempotently on the same pattern.
  //  body_md      : the published framework's markdown body (Step 2b output).
  //  derived_from : source asset id a framework was extracted from (provenance).
  //  tags         : governed tag assignments chosen from the admin taxonomy,
  //                 e.g. {"engagement_type":"Market Entry","market":"EMEA"}.
  await db.execute(sql`
    ALTER TABLE app.assets
      ADD COLUMN IF NOT EXISTS body_md text,
      ADD COLUMN IF NOT EXISTS derived_from text,
      ADD COLUMN IF NOT EXISTS tags jsonb NOT NULL DEFAULT '{}'::jsonb,
      ADD COLUMN IF NOT EXISTS doc_text text
  `);

  // Sanitize-review additions (layered on the same idempotent pattern):
  //  review_started_at : NULL = newly uploaded; stamped on first review open.
  //                      Splits the console queue into two sections.
  //  redactions        : the reviewer's saved redaction set for the inline
  //                      text viewer (detected kept/redacted + manual spans).
  await db.execute(sql`
    ALTER TABLE app.assets
      ADD COLUMN IF NOT EXISTS review_started_at timestamptz,
      ADD COLUMN IF NOT EXISTS redactions jsonb
  `);

  // Discover classification facets synced from the gold layer.
  await db.execute(sql`
    ALTER TABLE app.assets
      ADD COLUMN IF NOT EXISTS asset_category text,
      ADD COLUMN IF NOT EXISTS topic_area text,
      ADD COLUMN IF NOT EXISTS topic_sub text
  `);

  // Admin-managed tag taxonomy. A dimension (e.g. "engagement_type")
  // holds an ordered set of allowed values; users may ONLY pick from these —
  // no free-tagging. Admins add/edit dimensions + values.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.tag_taxonomy (
      dimension    text NOT NULL,
      label        text NOT NULL,
      value        text NOT NULL,
      sort_order   integer NOT NULL DEFAULT 0,
      created_by   text,
      created_at   timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (dimension, value)
    )
  `);

  // Synthetic-but-real-shaped Salesforce layer: the user's
  // engagements + profile that drive the default relevance view. Mirrors the
  // shape a real Salesforce connector would land (engagement attrs + staffing).
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.sf_engagements (
      engagement_id text PRIMARY KEY,
      name          text NOT NULL,
      account       text,
      industry      text,
      practice      text,
      geography     text,
      stage         text,
      status        text,               -- 'active' | 'past'
      start_date    date,
      close_date    date
    )
  `);
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.sf_staffing (
      user_email    text NOT NULL,
      engagement_id text NOT NULL,
      role          text,
      PRIMARY KEY (user_email, engagement_id)
    )
  `);
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.sf_user_profile (
      user_email  text PRIMARY KEY,
      full_name   text,
      function    text,                 -- e.g. 'Strategy', 'Deal Advisory'
      practice    text,
      geography   text,
      max_tier    integer NOT NULL DEFAULT 2
    )
  `);

  // Discover feedback (Tier 2): per-user, per-asset feedback captured in the
  // Discover open-document view. Two independent signals:
  //   relevance / applicability : 1–5 star ratings on how useful the tool's
  //                               recommendation was (feedback on tool quality,
  //                               NOT the asset's own content quality).
  //   flagged + flag_reason      : the user flagging an asset as out-of-date or
  //                               inaccurate so a curator can review it.
  // One row per (asset, user); re-rating or re-flagging upserts the same row.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.asset_feedback (
      asset_id      text NOT NULL,
      user_email    text NOT NULL,
      relevance     integer,              -- 1..5, null = not rated
      applicability integer,              -- 1..5, null = not rated
      flagged       boolean NOT NULL DEFAULT false,
      flag_reason   text,                 -- 'out_of_date' | 'inaccurate' | free text
      flag_note     text,
      updated_at    timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (asset_id, user_email)
    )
  `);

  // Discover "Organizer" (Tier 2): each user's personal collections of assets.
  //  bucket = a system collection ('reviewed' | 'saved' | 'downloaded') OR a
  //  custom folder id ('folder:<uuid>'). Reviewed is auto-stamped on open,
  //  downloaded on download, saved on an explicit bookmark.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.user_assets (
      user_email text NOT NULL,
      asset_id   text NOT NULL,
      bucket     text NOT NULL,
      added_at   timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (user_email, asset_id, bucket)
    )
  `);
  //  Custom folders defined by a saved search: `criteria` is the {query, filters,
  //  dims} captured when the folder was created, so it behaves as a smart folder
  //  collecting everything matching that topic / search.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.user_folders (
      id         text PRIMARY KEY,
      user_email text NOT NULL,
      name       text NOT NULL,
      criteria   jsonb NOT NULL DEFAULT '{}'::jsonb,
      created_at timestamptz NOT NULL DEFAULT now()
    )
  `);

  // Taxonomy Manager (Intake admin): a three-axis editable taxonomy —
  // Practices (hierarchical: practice → sub-practice), Industries (flat), and
  // Geographies (flat) — plus a Coverage matrix controlling which Practice ×
  // Industry combinations are active per geography. FKs cascade so deleting a
  // practice/industry/geography removes its sub-practices + coverage rows.
  // Coverage stores EXCEPTIONS only: a row's presence means that combination is
  // turned OFF for that geography (default is on). Seeded by seedTaxonomyManager.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.tax_practices (
      id         text PRIMARY KEY,
      name       text NOT NULL,
      sort_order integer NOT NULL DEFAULT 0
    )
  `);
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.tax_sub_practices (
      id          text PRIMARY KEY,
      practice_id text NOT NULL REFERENCES app.tax_practices(id) ON DELETE CASCADE,
      name        text NOT NULL,
      sort_order  integer NOT NULL DEFAULT 0
    )
  `);
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.tax_industries (
      id         text PRIMARY KEY,
      name       text NOT NULL,
      sort_order integer NOT NULL DEFAULT 0
    )
  `);
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.tax_sub_industries (
      id          text PRIMARY KEY,
      industry_id text NOT NULL REFERENCES app.tax_industries(id) ON DELETE CASCADE,
      name        text NOT NULL,
      sort_order  integer NOT NULL DEFAULT 0
    )
  `);
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.tax_geographies (
      id         text PRIMARY KEY,
      name       text NOT NULL,
      sort_order integer NOT NULL DEFAULT 0
    )
  `);
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.tax_coverage (
      geography_id text NOT NULL REFERENCES app.tax_geographies(id) ON DELETE CASCADE,
      practice_id  text NOT NULL REFERENCES app.tax_practices(id) ON DELETE CASCADE,
      industry_id  text NOT NULL REFERENCES app.tax_industries(id) ON DELETE CASCADE,
      active       boolean NOT NULL DEFAULT false,
      PRIMARY KEY (geography_id, practice_id, industry_id)
    )
  `);

  // Real-time triage: AI inputs (ai_classify tier/type, ai_extract counts), the
  // model's own route, who scored it, and auto-clear eligibility.
  await db.execute(sql`
    ALTER TABLE app.sanitization_triage
      ADD COLUMN IF NOT EXISTS ai_tier integer,
      ADD COLUMN IF NOT EXISTS doc_type text,
      ADD COLUMN IF NOT EXISTS count_client_name integer,
      ADD COLUMN IF NOT EXISTS count_person_pii integer,
      ADD COLUMN IF NOT EXISTS count_financials integer,
      ADD COLUMN IF NOT EXISTS count_project_codename integer,
      ADD COLUMN IF NOT EXISTS scored_by text,
      ADD COLUMN IF NOT EXISTS auto_clear boolean NOT NULL DEFAULT false,
      ADD COLUMN IF NOT EXISTS model_route text
  `);
  // Training labels from reviewer decisions (mirrored to Delta for retraining).
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.triage_labels (
      id                     bigserial PRIMARY KEY,
      asset_id               text NOT NULL,
      confidentiality_tier   integer,
      ai_tier                integer,
      entity_count           integer,
      count_client_name      integer,
      count_person_pii       integer,
      count_financials       integer,
      count_project_codename integer,
      predicted_route        text,
      route_confidence       double precision,
      final_route            text NOT NULL,
      outcome                text NOT NULL,
      decided_by             text,
      labeled_at             timestamptz NOT NULL DEFAULT now()
    )
  `);

  // AI taxonomy tags: one row per asset, classified by ai_classify against the
  // Taxonomy Manager. taxonomy_hash records which taxonomy version produced the
  // tags, so a taxonomy edit marks every row stale for re-classification.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.asset_taxonomy (
      asset_id      text PRIMARY KEY,
      practice      text,
      sub_practice  text,
      industry      text,
      sub_industry  text,
      geography     text,
      taxonomy_hash text NOT NULL,
      classified_at timestamptz NOT NULL DEFAULT now()
    )
  `);

  // Outreach actions from the Discover People/Experts views (feature-flagged).
  // One row per (user, person, kind); persists Message / intro requests so the
  // action link reads "Sent"/"Requested" across reloads + gives an audit trail.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.outreach (
      user_email text NOT NULL,
      person_id  text NOT NULL,
      kind       text NOT NULL,              -- 'message' | 'intro'
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (user_email, person_id, kind)
    )
  `);

  // Expertise graph (Tier 2, item #8): per-person topic expertise with the
  // signals that rank an expert — depth (number of relevant engagements),
  // recency (months since last relevant work), seniority, and availability.
  // at_risk flags expertise not yet codified into any reusable artifact.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.expertise (
      person_id        text NOT NULL,
      topic            text NOT NULL,
      practice         text,
      industry         text,
      geography        text,
      engagement_count integer NOT NULL DEFAULT 1,
      months_since_last integer NOT NULL DEFAULT 0,
      seniority        text,                 -- Partner | Principal | Manager | Consultant
      availability     text,                 -- 'available' | 'limited' | 'booked'
      at_risk          boolean NOT NULL DEFAULT false,
      PRIMARY KEY (person_id, topic)
    )
  `);

  // --- Scope logic v2 (flag scope_logic_v2) --------------------------------
  // Per-user customization of the derived Discover scopes. One row per user;
  // the engine applies these AROUND the derivation (never edits the graph).
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.user_scope_overrides (
      user_email           text PRIMARY KEY,
      pins_json            jsonb NOT NULL DEFAULT '{}'::jsonb,   -- { regions:[], industries:[], practices:[] }
      hides_json           jsonb NOT NULL DEFAULT '{}'::jsonb,   -- same shape
      excluded_engagements jsonb NOT NULL DEFAULT '[]'::jsonb,   -- [engagementId|name]
      default_scope        text,                                -- 'narrow'|'recommended'|'broaden'|null
      updated_at           timestamptz NOT NULL DEFAULT now()
    )
  `);

  // Per-user confirmed primary + locks. A locked dimension pins the Narrow
  // anchor regardless of engagement evidence. Separate from app.sf_user_profile
  // (which is the read-only HR/source-of-record profile).
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.user_scope_profile (
      user_email       text PRIMARY KEY,
      primary_region   text,
      primary_practice text,
      primary_industry text,
      locks_json       jsonb NOT NULL DEFAULT '{}'::jsonb,       -- { region:bool, industry:bool, practice:bool }
      updated_at       timestamptz NOT NULL DEFAULT now()
    )
  `);

  // Append-only implicit-signal log (pin/hide/not_relevant) that feeds the
  // admin suggestions inbox in Phase 2. Never edits the graph directly.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.scope_feedback (
      id           bigserial PRIMARY KEY,
      user_email   text NOT NULL,
      dimension    text NOT NULL,              -- 'region'|'industry'|'practice'
      value        text NOT NULL,
      anchor_value text,
      action       text NOT NULL,              -- 'pin'|'unpin'|'hide'|'unhide'|'not_relevant'
      created_at   timestamptz NOT NULL DEFAULT now()
    )
  `);

  // --- Admin Configure (Phase 2) -------------------------------------------
  // Versioned scope config: config_json (weights/thresholds/caps/companion/…) +
  // edges_json (the three relationship graphs). Exactly one published row at a
  // time is what the engine reads; drafts are edited before publishing.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.scope_config_versions (
      version      bigserial PRIMARY KEY,
      status       text NOT NULL DEFAULT 'draft',   -- 'draft'|'published'|'archived'
      config_json  jsonb NOT NULL DEFAULT '{}'::jsonb,
      edges_json   jsonb NOT NULL DEFAULT '{}'::jsonb,  -- { region:[[a,b,w]], industry:[...], practice:[...] }
      created_by   text,
      created_at   timestamptz NOT NULL DEFAULT now(),
      published_at timestamptz,
      note         text
    )
  `);
  // Append-only audit of every edit/publish/rollback/suggestion decision.
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.scope_audit_log (
      id         bigserial PRIMARY KEY,
      actor      text,
      action     text NOT NULL,                 -- 'save_draft'|'publish'|'rollback'|'accept_suggestion'|'reject_suggestion'
      version    bigint,
      diff_json  jsonb NOT NULL DEFAULT '{}'::jsonb,
      created_at timestamptz NOT NULL DEFAULT now()
    )
  `);
  // Admin suggestions inbox, fed by aggregated user feedback (Phase 2.5 job).
  await db.execute(sql`
    CREATE TABLE IF NOT EXISTS app.scope_suggestions (
      id             bigserial PRIMARY KEY,
      dimension      text NOT NULL,
      node_a         text NOT NULL,
      node_b         text NOT NULL,
      current_weight double precision,
      proposed_weight double precision,
      support_users  integer NOT NULL DEFAULT 0,
      status         text NOT NULL DEFAULT 'open',  -- 'open'|'accepted'|'rejected'
      created_at     timestamptz NOT NULL DEFAULT now(),
      decided_by     text,
      decided_at     timestamptz
    )
  `);
}

/**
 * Runs committed SQL migrations from ./drizzle/ at app startup.
 *
 * - Safe to call on every boot: Drizzle's migrator tracks applied migrations
 *   in a meta table and is a no-op if everything is up to date.
 * - In dev, the current user is the project owner (DDL allowed).
 * - In prod, the service principal runs this on first deploy, becomes the
 *   owner of `app` schema, and can run future migrations.
 *
 * NB: the migrations folder path is computed relative to this source file so
 * it resolves both under tsx-watch (dev) and tsdown-bundled (prod).
 */
export async function runMigrations(db: AppDb): Promise<void> {
  const here = dirname(fileURLToPath(import.meta.url));
  // Dev: server/db/migrate.ts → ../../drizzle
  // Prod (bundled to dist/server.js): dist/ → ../drizzle
  const candidates = [
    resolve(here, '../../drizzle'),
    resolve(here, '../drizzle'),
  ];
  const fs = await import('node:fs');
  const migrationsFolder = candidates.find((p) => fs.existsSync(p));
  if (!migrationsFolder) {
    throw new Error(
      `No Drizzle migrations folder found. Tried: ${candidates.join(', ')}. ` +
        `Run \`npm run db:generate\` first.`,
    );
  }
  await migrate(db, { migrationsFolder });
}
