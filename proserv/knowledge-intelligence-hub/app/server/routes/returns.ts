import type { Application } from 'express';
import { classifyAssets } from '../lib/classifyAssets.js';
import { recordTriageLabel, triageAssets, triageLabelSummary } from '../lib/triage.js';
import express from 'express';
import { spHeaders, appSpHeaders } from '../lib/auth.js';
import {
  collapseToCanonical,
  createIntakeAsset,
  getAssetDocText,
  getRedactionSet,
  saveRedactionSet,
  markReviewStarted,
  setAssetCategory,
  publishFramework,
  measureKpis,
  measureAdminKpis,
  discover,
  discoverFacets,
  finishReview,
  findAccessRequest,
  getAsset,
  grantAccess,
  listAccessRequests,
  listDedupClusters,
  listPersonas,
  listQueue,
  listSignoffQueue,
  listStaleCandidates,
  nudgeDraft,
  queueFacets,
  queueSummary,
  recordNudge,
  retireAsset,
  setEntityDecision,
  signoffDecide,
  getTaxonomy,
  addTaxonomyValue,
  removeTaxonomyValue,
  validateTags,
  getDefaultRelevance,
  getSfProfile,
  getSfEngagements,
  getEngagementSiblings,
  findExperts,
  getAssetFeedback,
  saveAssetRating,
  saveAssetFlag,
  getOrganizer,
  setBucket,
  createFolder,
  deleteFolder,
  type DiscoverCard,
  type TriageRoute,
} from '../db/queries/index.js';
import { getCurrentUserEmail } from '../lib/user.js';
import {
  anonymizeDocument,
  extractFramework,
  frameworkTemplateLabel,
  resolveDocText,
  validateDetections,
  type DetectedIdentifier,
  type GeneralizationLevel,
} from '../lib/sanitize.js';
import type { RedactionSpan } from '../db/queries/index.js';
import { semanticAssetIds } from '../lib/vectorsearch.js';
import { callGenieSpace } from '../agent/tools/genie.js';
import type { AppDb } from '../db/index.js';

/**
 * Firm Knowledge Copilot routes — sanitization console queue, asset detail,
 * clear/dual-review writes, discovery gallery, access requests + grant,
 * Enrich (stale/dedup), personas, and a UC-Volume preview-image proxy.
 *
 * (File kept as routes/returns.ts so server.ts's registerReturnsRoutes import
 *  stays stable.)
 */

function strParam(v: unknown): string | undefined {
  return typeof v === 'string' && v.length > 0 ? v : undefined;
}

// Discover classification taxonomy (mirrors the gold-layer facets the Classify
// stage suggests + persists). asset_category is a flat set; topic_area drives
// which topic_sub values are valid.
const ASSET_CATEGORIES = [
  'Roadmaps/Strategy',
  'Reports & Audits',
  'Models & Analysis',
  'Frameworks',
] as const;
const TOPIC_HIERARCHY: Record<string, string[]> = {
  Strategy: ['Merge/Acquire/JV', 'Growth Strategy', 'New Business', 'New Market', 'Exit Market'],
  Operations: ['Profit Maximization', 'Pricing'],
  Organization: ['Process', 'Restructure'],
  Finance: ['Valuation', 'Risk Management'],
  'External Forces': ['Competitive Analysis', 'Market Shift'],
};

type Deps = { db: AppDb; previewVolumePath: string; genieSpaceId?: string; catalogSchema?: string | null };

/**
 * Discover is the current user's PERSONAL content workspace — scoped to their
 * Salesforce profile (defaults to the seeded consultant, Emily Carter: Tier 2,
 * Strategy, EMEA). Entitlement = their max tier + the practices they work in
 * (profile practice ∪ their staffed engagements' practices). This is the same
 * relevance scope the "Recommended for you" default view uses, so the gallery,
 * KPIs, charts and experts all summarize ONE consistent dataset. Tier still
 * gates: a Tier-3 asset (e.g. the Northstar Board Readout) is withheld from a
 * Tier-2 user — which the "N results withheld" messaging reports.
 */
async function userScope(
  db: AppDb,
  userEmail: string,
): Promise<{ maxTier: number; practices: string[] }> {
  const profile = await getSfProfile(db, userEmail);
  const engagements = await getSfEngagements(db, profile?.userEmail ?? userEmail);
  const practices = new Set<string>();
  if (profile?.practice) practices.add(profile.practice);
  for (const e of engagements) if (e.practice) practices.add(e.practice);
  return {
    maxTier: profile?.maxTier ?? 2,
    practices: practices.size ? [...practices] : ['Strategy'],
  };
}

export function registerReturnsRoutes(app: Application, deps: Deps): void {
  const { db, previewVolumePath, genieSpaceId } = deps;
  const catalogSchema = deps.catalogSchema ?? null;

  // --- Sanitization console -------------------------------------------------
  app.get('/api/queue', async (req, res) => {
    const status = strParam(req.query.status) as
      | 'in_sanitization'
      | 'pending_signoff'
      | 'cleared'
      | 'all'
      | undefined;
    const route = strParam(req.query.route) as TriageRoute | undefined;
    const tierRaw = strParam(req.query.tier);
    res.json(
      await listQueue(db, {
        status,
        contentType: strParam(req.query.contentType),
        format: strParam(req.query.format),
        tier: tierRaw != null ? Number(tierRaw) : undefined,
        route,
        includeCleared: req.query.includeCleared === '1',
      }),
    );
  });

  app.get('/api/queue/facets', async (_req, res) => {
    res.json(await queueFacets(db));
  });

  app.get('/api/queue/summary', async (_req, res) => {
    res.json(await queueSummary(db));
  });

  // --- Intake (SUBMIT) — upload a document into the lifecycle ----------------
  // Records metadata for an uploaded doc as a fresh in-sanitization asset so it
  // enters the governed pipeline and appears in the Sanitize console. Nothing
  // is discoverable until it has been sanitized.
  app.post('/api/intake/upload', express.json({ limit: '4mb' }), async (req, res) => {
    const body = (req.body ?? {}) as {
      filename?: string;
      tier?: number;
      practice?: string;
      docText?: string;
    };
    const filename = strParam(body.filename);
    if (!filename) {
      res.status(400).json({ error: 'filename required' });
      return;
    }
    const id = `AST-UP-${Date.now().toString(36).toUpperCase()}${Math.random()
      .toString(36)
      .slice(2, 6)
      .toUpperCase()}`;
    const ext = filename.includes('.') ? (filename.split('.').pop() ?? null) : null;
    const tier =
      typeof body.tier === 'number' && body.tier >= 0 && body.tier <= 3 ? body.tier : 2;
    // Text extracted client-side (pdfjs) travels with the upload so ANY
    // document can be sanitized — not just the 3 baked-in demo PDFs.
    const docText = strParam(body.docText) ?? null;
    try {
      await createIntakeAsset(db, {
        id,
        title: filename,
        nativeFileType: ext,
        tier,
        practice: strParam(body.practice) ?? null,
        uploader: getCurrentUserEmail(req),
        docText,
      });
      void classifyAssets(db, { ids: [id] });
      void triageAssets(db, [id], catalogSchema);
      res.json({ id, title: filename, lifecycleState: 'in_sanitization', tier });
    } catch (e) {
      res.status(500).json({ error: `upload failed: ${(e as Error).message}` });
    }
  });

  // Measure (MEASURE) — native knowledge-health KPIs (no embedded dashboard).
  app.get('/api/measure/kpis', async (_req, res) => {
    res.json(await measureKpis(db));
  });

  // Manage console — date-based curation KPIs (months-since-last-reviewed).
  app.get('/api/measure/admin-kpis', async (_req, res) => {
    res.json(await measureAdminKpis(db));
  });

  app.get('/api/assets/:id', async (req, res) => {
    const row = await getAsset(db, req.params.id);
    if (!row) {
      res.status(404).json({ error: 'not found' });
      return;
    }
    // NOTE: merely opening an asset must NOT change its state — it stays in
    // "Uploaded Today" / "Awaiting Review" until the reviewer actually starts
    // working on it. review_started_at is stamped on the first redaction save
    // (POST /redactions), which is the real "start review" signal.
    res.json(row);
  });

  // --- Interactive redaction viewer (text-span based) ----------------------
  // Return the document text plus the redaction spans to render inline. On a
  // fresh doc the spans are seeded from live FM detection (each detected
  // identifier located in the text, defaulted to redact=true). Once the
  // reviewer saves, the persisted set is returned verbatim so their keep/redact
  // decisions and manual spans survive a reopen.
  app.post('/api/assets/:id/redaction-doc', express.json({ limit: '8kb' }), async (req, res) => {
    const asset = await getAsset(db, req.params.id);
    if (!asset) {
      res.status(404).json({ error: 'asset not found' });
      return;
    }
    const docText = await resolveAssetText(db, asset);
    if (!docText) {
      res.status(422).json({
        error: 'no source text available for this asset',
        hint: 'Re-upload the document (a PDF whose text can be extracted) to redact it.',
      });
      return;
    }
    const saved = await getRedactionSet(db, req.params.id);
    if (saved) {
      res.json({ assetId: asset.id, title: asset.title, docText, spans: saved, saved: true, live: true });
      return;
    }
    const { detected, live } = await anonymizeDocument(docText);
    const spans = detectedToSpans(docText, detected);
    res.json({ assetId: asset.id, title: asset.title, docText, spans, saved: false, live });
  });

  // Persist the reviewer's redaction set (kept/redacted detected identifiers +
  // manually added spans). Reloaded on reopen.
  app.post('/api/assets/:id/redactions', express.json({ limit: '256kb' }), async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    const raw = Array.isArray(req.body?.spans) ? (req.body.spans as unknown[]) : null;
    if (!raw) {
      res.status(400).json({ error: 'spans[] required' });
      return;
    }
    const spans = raw
      .map((s) => sanitizeSpan(s))
      .filter((s): s is RedactionSpan => s !== null);
    const result = await saveRedactionSet(db, { assetId: req.params.id, spans, userEmail });
    // Saving redactions is the real "start review" signal — stamp
    // review_started_at once so the asset moves into the "In review" section.
    try {
      await markReviewStarted(db, req.params.id);
    } catch {
      /* non-fatal */
    }
    res.json(result);
  });

  // Manually (re)assign an asset's review category (triage route). Moves the
  // doc between the Uploaded Today / Awaiting-Review route sections.
  app.post('/api/assets/:id/category', express.json({ limit: '2kb' }), async (req, res) => {
    const route = req.body?.route;
    if (route !== 'clear-pass' && route !== 'human-review' && route !== 'dual-review') {
      res.status(400).json({ error: 'route must be clear-pass | human-review | dual-review' });
      return;
    }
    const out = await setAssetCategory(db, { assetId: req.params.id, route });
    // Reviewer kept / changed the model's route → training label.
    void recordTriageLabel(db, { assetId: req.params.id, finalRoute: route, kind: 'route', decidedBy: getCurrentUserEmail(req) }, catalogSchema);
    res.json(out);
  });

  // Training labels collected from reviewer decisions (continuous improvement).
  app.get('/api/triage/labels', async (_req, res) => {
    res.json(await triageLabelSummary(db));
  });

  // Per-entity keep/remove decision (single index or bulk over all entities).
  app.post('/api/assets/:id/entity-decision', express.json({ limit: '8kb' }), async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    const decision = req.body?.decision === 'keep' ? 'keep' : 'remove';
    const bulk = req.body?.bulk === true;
    const index = typeof req.body?.index === 'number' ? req.body.index : undefined;
    res.json(await setEntityDecision(db, { assetId: req.params.id, userEmail, decision, bulk, index }));
  });

  // Finish review: publish (→ cleared, discoverable) or send for partner sign-off.
  app.post('/api/assets/:id/finish-review', express.json({ limit: '8kb' }), async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    const route = req.body?.route === 'signoff' ? 'signoff' : 'publish';
    const out = await finishReview(db, { assetId: req.params.id, userEmail, route, notes: strParam(req.body?.notes) });
    if (route === 'publish' && out.outcome === 'cleared') {
      void recordTriageLabel(db, { assetId: req.params.id, finalRoute: 'clear-pass', kind: 'publish', decidedBy: userEmail }, catalogSchema);
    }
    res.json(out);
  });

  // Backwards-compatible publish endpoint (agent clear tool + any old caller).
  app.post('/api/assets/:id/clear', express.json({ limit: '8kb' }), async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    res.json(await finishReview(db, { assetId: req.params.id, userEmail, route: 'publish', notes: strParam(req.body?.notes) }));
  });

  // --- Live sanitization: Step 2a (anonymize) + Step 2b (framework) --------

  // Step 2a — run real AI de-identification over the document's text and
  // return typed detected identifiers + the anonymized text. This drives the
  // review console with real detections instead of pre-baked boxes.
  app.post('/api/assets/:id/anonymize', express.json({ limit: '8kb' }), async (req, res) => {
    const asset = await getAsset(db, req.params.id);
    if (!asset) {
      res.status(404).json({ error: 'asset not found' });
      return;
    }
    // Prefer text extracted at upload (any document); fall back to the
    // baked-in demo PDFs matched by title.
    const docText = await resolveAssetText(db, asset);
    if (!docText) {
      res.status(422).json({
        error: 'no source text available for this asset',
        hint: 'Re-upload the document (a PDF whose text can be extracted) to run live sanitization.',
      });
      return;
    }
    const result = await anonymizeDocument(docText);

    // Independent second-pass cross-check (Databricks SQL AI functions, with an
    // FM fallback). Records agreement/divergence into the audit trail and seeds
    // any second-pass-only MISSES into the redaction set so reviewers see what
    // the primary pass may have missed. Never fails the anonymize response.
    let crossCheck: {
      method: string;
      agreed: number;
      misses: number;
      extras: number;
      live: boolean;
    } | null = null;
    try {
      const v = await validateDetections(docText, result.detected);
      crossCheck = {
        method: v.method,
        agreed: v.matched,
        misses: v.secondaryOnly.length,
        extras: v.primaryOnly.length,
        live: v.live,
      };
      if (v.live) {
        const note = `cross-check (${v.method}): ${v.matched} agreed, ${v.secondaryOnly.length} misses, ${v.primaryOnly.length} extras`;
        console.log(`[cross-check] ${asset.id} — ${note}`);
        await seedSecondaryMisses(db, {
          assetId: asset.id,
          docText,
          primaryDetected: result.detected,
          secondaryMisses: v.secondaryOnly,
          note,
          userEmail: getCurrentUserEmail(req),
        });
      }
    } catch (e) {
      console.warn('[cross-check] skipped:', (e as Error).message);
    }

    res.json({ assetId: asset.id, title: asset.title, ...result, crossCheck });
  });

  // Step 2b — distill a reusable, firm-owned framework from anonymized text at
  // a chosen generalization level ('max' | 'min'), with optional reviewer
  // feedback for iterate-then-approve. The client passes the anonymizedText it
  // got from /anonymize so the two steps chain without re-running detection.
  app.post('/api/assets/:id/extract-framework', express.json({ limit: '64kb' }), async (req, res) => {
    const body = (req.body ?? {}) as {
      anonymizedText?: string;
      level?: string;
      feedback?: string;
      template?: string;
      /** Sibling asset ids to fold into ONE framework (multi-doc synthesis).
       *  Each is anonymized server-side and combined with this doc's text. */
      bundleAssetIds?: unknown;
    };
    const level: GeneralizationLevel = body.level === 'min' ? 'min' : 'max';
    const template = strParam(body.template);
    let text = strParam(body.anonymizedText);
    if (!text) {
      // Fall back to running anonymize first if the client didn't supply text.
      const asset = await getAsset(db, req.params.id);
      const docText = asset ? await resolveAssetText(db, asset) : null;
      if (!docText) {
        res.status(422).json({ error: 'no anonymized text or source text available' });
        return;
      }
      text = (await anonymizeDocument(docText)).anonymizedText;
    }

    // Multi-doc: anonymize each selected sibling and combine into one input, so
    // the framework is synthesized from the whole engagement, not a single file.
    const bundleIds = Array.isArray(body.bundleAssetIds)
      ? (body.bundleAssetIds as unknown[]).filter((v): v is string => typeof v === 'string').slice(0, 8)
      : [];
    let combinedCount = 1;
    if (bundleIds.length) {
      const self = await getAsset(db, req.params.id);
      const parts = [`===== ${self?.title ?? 'Document 1'} =====\n${text}`];
      for (const sid of bundleIds) {
        if (sid === req.params.id) continue;
        const sib = await getAsset(db, sid);
        const sibText = sib ? await resolveAssetText(db, sib) : null;
        if (!sibText) continue;
        const anon = (await anonymizeDocument(sibText)).anonymizedText;
        parts.push(`===== ${sib?.title ?? sid} =====\n${anon}`);
        combinedCount += 1;
      }
      text = parts.join('\n\n');
    }

    const result = await extractFramework(text, level, strParam(body.feedback), template);
    res.json({ assetId: req.params.id, combinedCount, ...result });
  });

  // Sibling documents from the same engagement (multi-doc framework synthesis).
  app.get('/api/assets/:id/siblings', async (req, res) => {
    res.json(await getEngagementSiblings(db, req.params.id));
  });

  // Publish an approved framework as a new firm-owned asset in the shared KB.
  app.post('/api/assets/:id/publish-framework', express.json({ limit: '64kb' }), async (req, res) => {
    const body = (req.body ?? {}) as {
      title?: string;
      bodyMd?: string;
      level?: string;
      tags?: Record<string, string>;
      template?: string;
      tier?: number;
      format?: string;
      assetCategory?: string;
      topicArea?: string;
      topicSub?: string;
      keywords?: unknown;
    };
    const bodyMd = strParam(body.bodyMd);
    if (!bodyMd) {
      res.status(400).json({ error: 'bodyMd (the framework text) is required' });
      return;
    }
    const source = await getAsset(db, req.params.id);
    const title =
      strParam(body.title) ??
      `Reusable framework — ${source?.title ?? req.params.id}`;
    const level: GeneralizationLevel = body.level === 'min' ? 'min' : 'max';
    // Governed tags only — anything not in the admin taxonomy is dropped.
    const tags =
      body.tags && typeof body.tags === 'object'
        ? await validateTags(db, body.tags)
        : undefined;
    // Framework-generation parameters, recorded as governed tags/columns so
    // Discover can filter on them. template → human label; format → 'deck' |
    // 'onepager'; tier → the confidentiality tier assigned to the published asset.
    const template = frameworkTemplateLabel(strParam(body.template));
    const format = body.format === 'onepager' ? 'onepager' : body.format === 'deck' ? 'deck' : undefined;
    const tier =
      typeof body.tier === 'number' && body.tier >= 0 && body.tier <= 3 ? body.tier : undefined;
    // Classification facets from the Classify stage — validated against the
    // taxonomy so Discover's facet columns stay clean.
    const classification = normalizeClassification({
      assetCategory: strParam(body.assetCategory),
      topicArea: strParam(body.topicArea),
      topicSub: strParam(body.topicSub),
    });
    const keywords = Array.isArray(body.keywords)
      ? (body.keywords as unknown[])
          .filter((k): k is string => typeof k === 'string')
          .map((k) => k.trim())
          .filter(Boolean)
          .slice(0, 12)
      : undefined;
    const created = await publishFramework(db, {
      sourceAssetId: req.params.id,
      title,
      bodyMd,
      level,
      publishedBy: getCurrentUserEmail(req),
      tags,
      template,
      format,
      tier,
      assetCategory: classification.assetCategory,
      topicArea: classification.topicArea,
      topicSub: classification.topicSub,
      keywords,
    });
    res.json(created);
  });

  // Classify — suggest a Discover classification (asset_category + topic
  // area/sub + a few keyword tags) for de-identified/framework text, via a
  // Foundation Model, so the reviewer starts from accept/reject chips. Falls
  // back to a deterministic default so the UI always gets a usable suggestion.
  app.post('/api/assets/:id/suggest-classification', express.json({ limit: '64kb' }), async (req, res) => {
    const text = strParam(req.body?.text) ?? '';
    res.json(await suggestClassification(req, text));
  });

  // --- Tag taxonomy (governed; admins curate, users only pick) -------------
  app.get('/api/taxonomy', async (_req, res) => {
    res.json(await getTaxonomy(db));
  });
  app.post('/api/taxonomy', express.json({ limit: '8kb' }), async (req, res) => {
    const b = (req.body ?? {}) as { dimension?: string; label?: string; value?: string };
    const dimension = strParam(b.dimension);
    const value = strParam(b.value);
    if (!dimension || !value) {
      res.status(400).json({ error: 'dimension and value are required' });
      return;
    }
    await addTaxonomyValue(db, {
      dimension,
      label: strParam(b.label) ?? dimension,
      value,
      createdBy: getCurrentUserEmail(req),
    });
    res.json(await getTaxonomy(db));
  });
  app.delete('/api/taxonomy', express.json({ limit: '8kb' }), async (req, res) => {
    const b = (req.body ?? {}) as { dimension?: string; value?: string };
    const dimension = strParam(b.dimension);
    const value = strParam(b.value);
    if (!dimension || !value) {
      res.status(400).json({ error: 'dimension and value are required' });
      return;
    }
    await removeTaxonomyValue(db, { dimension, value });
    res.json(await getTaxonomy(db));
  });

  // --- Default relevance view (Salesforce-driven, before any search) -------
  app.get('/api/discover/default', async (req, res) => {
    res.json(await getDefaultRelevance(db, getCurrentUserEmail(req)));
  });

  // --- Expertise graph: rank experts for a topic ---------------------------
  app.get('/api/experts', async (req, res) => {
    const q = strParam(req.query.q) ?? '';
    res.json(await findExperts(db, q));
  });

  // --- Discover feedback: rate a recommendation + flag stale/inaccurate -----
  app.get('/api/assets/:id/feedback', async (req, res) => {
    res.json(await getAssetFeedback(db, req.params.id, getCurrentUserEmail(req)));
  });

  app.post('/api/assets/:id/rating', express.json({ limit: '8kb' }), async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    const num = (v: unknown) => (v == null ? null : Number(v));
    res.json(
      await saveAssetRating(db, {
        assetId: req.params.id,
        userEmail,
        relevance: num(req.body?.relevance),
        applicability: num(req.body?.applicability),
      }),
    );
  });

  app.post('/api/assets/:id/flag', express.json({ limit: '8kb' }), async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    res.json(
      await saveAssetFlag(db, {
        assetId: req.params.id,
        userEmail,
        flagged: req.body?.flagged !== false,
        reason: strParam(req.body?.reason) ?? null,
        note: strParam(req.body?.note) ?? null,
      }),
    );
  });

  // --- Discover Organizer: personal collections + smart folders -------------
  app.get('/api/me/organizer', async (req, res) => {
    res.json(await getOrganizer(db, getCurrentUserEmail(req)));
  });

  app.post('/api/me/organizer/bucket', express.json({ limit: '8kb' }), async (req, res) => {
    res.json(
      await setBucket(db, {
        userEmail: getCurrentUserEmail(req),
        assetId: strParam(req.body?.assetId) ?? '',
        bucket: strParam(req.body?.bucket) ?? '',
        on: req.body?.on !== false,
      }),
    );
  });

  app.post('/api/me/organizer/folders', express.json({ limit: '16kb' }), async (req, res) => {
    const name = (strParam(req.body?.name) ?? '').trim() || 'Untitled folder';
    const criteria =
      req.body?.criteria && typeof req.body.criteria === 'object' ? req.body.criteria : {};
    res.json(await createFolder(db, { userEmail: getCurrentUserEmail(req), name, criteria }));
  });

  app.delete('/api/me/organizer/folders/:id', async (req, res) => {
    res.json(await deleteFolder(db, { userEmail: getCurrentUserEmail(req), id: req.params.id }));
  });

  // --- Nudge the owning partner --------------------------------------------
  app.get('/api/assets/:id/nudge-draft', async (req, res) => {
    res.json(await nudgeDraft(db, req.params.id));
  });

  app.post('/api/email/rewrite', express.json({ limit: '16kb' }), async (req, res) => {
    const body = strParam(req.body?.body) ?? '';
    const tone = strParam(req.body?.tone) ?? 'warmer and more concise';
    res.json({ body: await rewriteEmail(req, body, tone) });
  });

  app.post('/api/assets/:id/nudge', express.json({ limit: '16kb' }), async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    const to = strParam(req.body?.to) ?? '';
    const subject = strParam(req.body?.subject) ?? '';
    const emailBody = strParam(req.body?.body) ?? '';
    res.json(await recordNudge(db, { assetId: req.params.id, userEmail, to, subject, body: emailBody }));
  });

  // --- Partner sign-off inbox ----------------------------------------------
  app.get('/api/signoff', async (_req, res) => {
    res.json(await listSignoffQueue(db));
  });

  app.post('/api/signoff/:id/decide', express.json({ limit: '8kb' }), async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    const approve = req.body?.approve !== false;
    res.json(await signoffDecide(db, { assetId: req.params.id, userEmail, approve, notes: strParam(req.body?.notes) }));
  });

  // --- Discover -------------------------------------------------------------
  app.get('/api/discover', async (req, res) => {
    const scope = await userScope(db, getCurrentUserEmail(req));
    const query = strParam(req.query.q);
    // Hybrid search: return the FULL entitled set (unrestricted by the query)
    // plus the Vector Search ranking. The client scores keywords over each
    // card's text + its classified taxonomy labels, applies the facets it
    // decomposed from the query, and uses the semantic rank as a tie-breaker /
    // fallback. Restricting to the top-40 VS hits here starved the facet
    // filters ("cloud migration for banks in Europe" → a handful of off-topic
    // cards).
    const semanticIds = query
      ? ((await semanticAssetIds(query, 100)) ?? []).map((h) => h.assetId)
      : undefined;
    const tierRaw = strParam(req.query.tier);
    const result = await discover(db, {
      maxTier: scope.maxTier,
      practices: scope.practices,
      contentType: strParam(req.query.contentType),
      format: strParam(req.query.format),
      practice: strParam(req.query.practice),
      industry: strParam(req.query.industry),
      geography: strParam(req.query.geography),
      tier: tierRaw != null ? Number(tierRaw) : undefined,
      template: strParam(req.query.template),
      assetCategory: strParam(req.query.assetCategory),
      topicArea: strParam(req.query.topicArea),
      topicSub: strParam(req.query.topicSub),
      // Return Emily's FULL entitled discoverable set so the KPI tiles, topic
      // hierarchy and charts aggregate over hundreds of assets. The gallery
      // itself is paginated client-side (a "Show more" slice), so we ship the
      // lightweight card metadata for all of them but only render a page.
      limit: 8000,
    });
    res.json({ ...result, semanticIds });
  });

  app.get('/api/discover/facets', async (_req, res) => {
    res.json(await discoverFacets(db));
  });

  // Intelligent summary of the current result set, via a Foundation Model.
  app.get('/api/discover/summary', async (req, res) => {
    const scope = await userScope(db, getCurrentUserEmail(req));
    const query = strParam(req.query.q) ?? '';
    const result = await discover(db, {
      query,
      maxTier: scope.maxTier,
      practices: scope.practices,
      contentType: strParam(req.query.contentType),
      format: strParam(req.query.format),
    });
    const summary = await summarizeResults(req, query, result.cards, result.withheldCount + result.gatedCards.length);
    res.json({ summary });
  });

  // Genie-backed "deep answer" over the SAME curated Genie space the Ask
  // assistant and the Genie One MCP endpoint use. Unlike /summary (a fast
  // Foundation-Model gloss over the DB rows we already retrieved), this hands
  // the question to Genie, which does its own governed retrieval + SQL and
  // returns a grounded answer. It is SLOW (~15-30s, poll-based) so the client
  // calls it on demand ("Ask Genie about these results"), never on keystroke.
  app.get('/api/discover/ask', async (req, res) => {
    const query = strParam(req.query.q);
    if (!query) {
      res.status(400).json({ error: 'q (question) is required' });
      return;
    }
    if (!genieSpaceId) {
      res.status(503).json({ error: 'Genie is not configured for this app.' });
      return;
    }
    const host = (process.env.DATABRICKS_HOST ?? '').replace(/\/$/, '').replace(/^(?!https?:\/\/)/, 'https://');
    if (!host) {
      res.status(500).json({ error: 'DATABRICKS_HOST not set' });
      return;
    }
    try {
      const { answer } = await callGenieSpace({ req, databricksHost: host }, genieSpaceId, query);
      res.json({ answer, spaceId: genieSpaceId });
    } catch (e) {
      console.error('[discover/ask] genie call failed', (e as Error).message);
      res.status(502).json({ error: 'Genie query failed. Try again in a moment.' });
    }
  });

  app.get('/api/personas', async (_req, res) => {
    res.json(await listPersonas(db));
  });

  // --- Access requests ------------------------------------------------------
  app.get('/api/access-requests', async (req, res) => {
    const status = strParam(req.query.status);
    res.json(
      await listAccessRequests(db, {
        status:
          status === 'pending' || status === 'approved' || status === 'denied'
            ? status
            : undefined,
      }),
    );
  });

  // Create a request for a gated asset (Priya → Dana).
  app.post('/api/access-requests', express.json({ limit: '8kb' }), async (req, res) => {
    const assetId = strParam(req.body?.assetId);
    if (!assetId) {
      res.status(400).json({ error: 'assetId required' });
      return;
    }
    // The pending Northstar request already exists from the seed; if absent
    // for some other asset, surface the existing one or 404 (demo seed-driven).
    const existing = await findAccessRequest(db, { assetId });
    if (existing) {
      res.json(existing);
      return;
    }
    res.status(404).json({ error: 'no seeded request for this asset' });
  });

  app.post('/api/access-requests/:id/grant', express.json({ limit: '8kb' }), async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    res.json(await grantAccess(db, { requestId: req.params.id, userEmail, notes: strParam(req.body?.notes) }));
  });

  // --- Enrich ---------------------------------------------------------------
  app.get('/api/enrich/stale', async (_req, res) => {
    res.json(await listStaleCandidates(db));
  });

  app.get('/api/enrich/duplicates', async (_req, res) => {
    res.json(await listDedupClusters(db));
  });

  app.post('/api/enrich/retire/:id', express.json({ limit: '8kb' }), async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    res.json(await retireAsset(db, { assetId: req.params.id, userEmail }));
  });

  app.post('/api/enrich/collapse/:cluster', async (req, res) => {
    const userEmail = getCurrentUserEmail(req);
    res.json(await collapseToCanonical(db, { dedupClusterId: req.params.cluster, userEmail }));
  });

  // --- Preview image proxy --------------------------------------------------
  // The gold tables store preview_uri like "previews/AST-NS-DECK.png". We
  // serve the bytes from the UC Volume via the Files API so the UI can render
  // <img src="/api/preview/previews/AST-NS-DECK_before.png">. Cached 1h.
  app.get(/^\/api\/preview\/(.+)$/, async (req, res) => {
    const rel = decodeURIComponent((req.params as unknown as string[])[0] ?? '');
    // Guard against path traversal.
    if (rel.includes('..')) {
      res.status(400).json({ error: 'bad path' });
      return;
    }
    const volPath = `${previewVolumePath.replace(/\/$/, '')}/${rel}`;
    try {
      const host = (process.env.DATABRICKS_HOST ?? '').replace(/\/$/, '').replace(/^(?!https?:\/\/)/, 'https://');
      if (!host) {
        res.status(500).json({ error: 'DATABRICKS_HOST not set' });
        return;
      }
      const headers = await spHeaders();
      const url = `${host}/api/2.0/fs/files${volPath.split('/').map(encodeURIComponent).join('/')}`;
      const resp = await fetch(url, { headers });
      if (!resp.ok) {
        res.status(404).json({ error: `preview not found (${resp.status})` });
        return;
      }
      const buf = Buffer.from(await resp.arrayBuffer());
      const ext = rel.split('.').pop()?.toLowerCase();
      const ct =
        ext === 'png' ? 'image/png' : ext === 'pdf' ? 'application/pdf' : 'image/jpeg';
      res.setHeader('Content-Type', ct);
      // Short cache: preview renders get re-generated during demo iteration, so
      // a long TTL leaves stale images in the browser. 30s is enough to avoid
      // re-fetch storms without pinning an outdated render.
      res.setHeader('Cache-Control', 'public, max-age=30');
      res.send(buf);
    } catch (e) {
      res.status(404).json({ error: `preview fetch failed: ${(e as Error).message}` });
    }
  });
}

/**
 * Resolve the source text to sanitize for an asset.
 *
 *  - Always prefer the REAL text stored at upload (assets.doc_text), so
 *    anonymize / redaction / framework operate on the uploaded document's OWN
 *    content — for ANY document, not just the seeded demo PDFs.
 *  - The baked-in Northstar demo-PDF fallback (resolveDocText, which matches by
 *    filename and, loosely, by keyword) is applied ONLY to seeded/demo assets,
 *    never to user uploads. A user upload with no extractable text returns null
 *    (the route reports "no source text") rather than silently borrowing an
 *    unrelated document's content and sanitizing the wrong thing.
 */
async function resolveAssetText(
  db: AppDb,
  asset: { id: string; title: string; sourceSystem: string | null },
): Promise<string | null> {
  const stored = await getAssetDocText(db, asset.id);
  if (stored && stored.trim()) return stored;
  if (asset.sourceSystem !== 'upload') return resolveDocText(asset.title);
  return null;
}

/**
 * Locate each FM-detected identifier inside the document text and turn it into
 * a redaction span. Longer identifiers claim their range first so a substring
 * (e.g. "Acme" inside "Acme Corporation") never steals the span. Every
 * occurrence is highlighted; detected spans default to redact=true.
 */
function detectedToSpans(docText: string, detected: DetectedIdentifier[]): RedactionSpan[] {
  const claimed: Array<[number, number]> = [];
  const overlaps = (s: number, e: number) => claimed.some(([cs, ce]) => s < ce && e > cs);
  const spans: RedactionSpan[] = [];
  const sorted = [...detected].sort((a, b) => b.text.length - a.text.length);
  for (const d of sorted) {
    const needle = d.text;
    if (!needle) continue;
    let from = 0;
    while (from <= docText.length && spans.length < 500) {
      const idx = docText.indexOf(needle, from);
      if (idx < 0) break;
      const start = idx;
      const end = idx + needle.length;
      if (!overlaps(start, end)) {
        claimed.push([start, end]);
        spans.push({
          start,
          end,
          entityType: d.entityType,
          text: needle,
          confidence: d.confidence,
          redact: true,
          source: 'detected',
        });
      }
      from = idx + needle.length;
    }
  }
  spans.sort((a, b) => a.start - b.start);
  return spans;
}

/**
 * Merge second-pass-only misses into the asset's saved redaction set as
 * source:'secondary' spans (default redact:true), without clobbering the
 * reviewer's existing decisions. When nothing is saved yet, seed the base from
 * the primary detections. Reuses detectedToSpans() + saveRedactionSet().
 */
async function seedSecondaryMisses(
  db: AppDb,
  args: {
    assetId: string;
    docText: string;
    primaryDetected: DetectedIdentifier[];
    secondaryMisses: DetectedIdentifier[];
    note: string;
    userEmail: string;
  },
): Promise<void> {
  const existing = await getRedactionSet(db, args.assetId);
  const base = existing ?? detectedToSpans(args.docText, args.primaryDetected);
  const missSpans: RedactionSpan[] = detectedToSpans(args.docText, args.secondaryMisses).map(
    (s) => ({ ...s, source: 'secondary' as const, redact: true }),
  );
  const merged = [...base];
  for (const ms of missSpans) {
    if (!merged.some((b) => ms.start < b.end && ms.end > b.start)) merged.push(ms);
  }
  merged.sort((a, b) => a.start - b.start);
  await saveRedactionSet(db, {
    assetId: args.assetId,
    spans: merged,
    userEmail: args.userEmail,
    note: args.note,
  });
}

/** Validate/normalize one client-supplied span; returns null if malformed. */
function sanitizeSpan(s: unknown): RedactionSpan | null {
  if (!s || typeof s !== 'object') return null;
  const o = s as Record<string, unknown>;
  const start = Number(o.start);
  const end = Number(o.end);
  if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) return null;
  return {
    start: Math.max(0, Math.floor(start)),
    end: Math.floor(end),
    entityType: typeof o.entityType === 'string' ? o.entityType : 'number',
    text: typeof o.text === 'string' ? o.text : '',
    confidence: typeof o.confidence === 'number' ? o.confidence : undefined,
    redact: o.redact !== false,
    source: o.source === 'manual' ? 'manual' : o.source === 'secondary' ? 'secondary' : 'detected',
  };
}

/**
 * Coerce a proposed classification onto the governed taxonomy: asset_category
 * must be one of the four; topic_area must be a known area; topic_sub must be a
 * valid child of the chosen area (else the area's first sub, or null). Any
 * value that isn't recognized is dropped (null) rather than persisted.
 */
function normalizeClassification(input: {
  assetCategory?: string;
  topicArea?: string;
  topicSub?: string;
}): { assetCategory: string | null; topicArea: string | null; topicSub: string | null } {
  const assetCategory =
    input.assetCategory && (ASSET_CATEGORIES as readonly string[]).includes(input.assetCategory)
      ? input.assetCategory
      : null;
  const topicArea = input.topicArea && TOPIC_HIERARCHY[input.topicArea] ? input.topicArea : null;
  let topicSub: string | null = null;
  if (topicArea) {
    const subs = TOPIC_HIERARCHY[topicArea];
    topicSub = input.topicSub && subs.includes(input.topicSub) ? input.topicSub : null;
  }
  return { assetCategory, topicArea, topicSub };
}

export type ClassificationSuggestion = {
  assetCategory: string | null;
  topicArea: string | null;
  topicSub: string | null;
  keywords: string[];
  live: boolean;
};

/** Pull the first JSON object out of a model response (handles code fences). */
function extractJsonObject(raw: string): string | null {
  const start = raw.indexOf('{');
  const end = raw.lastIndexOf('}');
  if (start < 0 || end <= start) return null;
  return raw.slice(start, end + 1);
}

/**
 * Suggest a Discover classification for de-identified/framework text via a
 * Foundation Model. Validates the model's answer against the taxonomy and
 * always returns a usable suggestion (a deterministic default on any failure).
 */
async function suggestClassification(
  req: import('express').Request,
  text: string,
): Promise<ClassificationSuggestion> {
  const fallback: ClassificationSuggestion = {
    assetCategory: 'Frameworks',
    topicArea: 'Strategy',
    topicSub: 'Growth Strategy',
    keywords: [],
    live: false,
  };
  const snippet = text.slice(0, 6000).trim();
  if (!snippet) return fallback;
  try {
    const host = (process.env.DATABRICKS_HOST ?? '').replace(/\/$/, '').replace(/^(?!https?:\/\/)/, 'https://');
    if (!host) return fallback;
    const headers = await appSpHeaders();
    headers.set('Content-Type', 'application/json');
    const system =
      'You classify a de-identified consulting knowledge asset for a discovery catalog. ' +
      'Respond with ONLY compact JSON, no prose and no markdown, of the exact shape: ' +
      '{"assetCategory": string, "topicArea": string, "topicSub": string, "keywords": string[]}. ' +
      `assetCategory must be exactly one of ${JSON.stringify(ASSET_CATEGORIES)}. ` +
      `topicArea must be exactly one of ${JSON.stringify(Object.keys(TOPIC_HIERARCHY))}. ` +
      `topicSub must be one of the sub-topics valid for the chosen topicArea, from ${JSON.stringify(TOPIC_HIERARCHY)}. ` +
      'keywords is 3 to 5 short lowercase keyword tags.';
    const payload = {
      messages: [
        { role: 'system', content: system },
        { role: 'user', content: snippet },
      ],
      max_tokens: 220,
      temperature: 0.1,
    };
    const resp = await fetch(`${host}/serving-endpoints/databricks-gpt-5-4-mini/invocations`, {
      method: 'POST',
      headers,
      signal: AbortSignal.timeout(20000),
      body: JSON.stringify(payload),
    });
    if (!resp.ok) return fallback;
    const data = (await resp.json()) as { choices?: Array<{ message?: { content?: string } }> };
    const raw = data.choices?.[0]?.message?.content?.trim() ?? '';
    const jsonStr = extractJsonObject(raw);
    if (!jsonStr) return fallback;
    const parsed = JSON.parse(jsonStr) as {
      assetCategory?: string;
      topicArea?: string;
      topicSub?: string;
      keywords?: unknown;
    };
    const norm = normalizeClassification(parsed);
    const keywords = Array.isArray(parsed.keywords)
      ? (parsed.keywords as unknown[])
          .filter((k): k is string => typeof k === 'string')
          .map((k) => k.trim().toLowerCase())
          .filter(Boolean)
          .slice(0, 6)
      : [];
    return {
      assetCategory: norm.assetCategory ?? fallback.assetCategory,
      topicArea: norm.topicArea ?? fallback.topicArea,
      topicSub: norm.topicSub ?? (norm.topicArea ? TOPIC_HIERARCHY[norm.topicArea][0] : fallback.topicSub),
      keywords,
      live: true,
    };
  } catch {
    return fallback;
  }
}

/**
 * Ask a Foundation Model to summarize the result set in 2-3 sentences:
 * what the search surfaced, the standout asset, and what is hidden by
 * entitlements. Falls back to a deterministic sentence if the model call
 * fails, so the UI never shows a broken summary.
 */
async function summarizeResults(
  req: import('express').Request,
  query: string,
  cards: DiscoverCard[],
  withheld: number,
): Promise<string> {
  const top = cards.slice(0, 8).map((c) => ({
    title: c.title,
    type: c.contentType,
    source: c.sourceSystem,
    practice: c.practice,
    reuse: c.reuseCount,
  }));
  const fallback =
    cards.length === 0
      ? `No discoverable results for "${query}".`
      : `${cards.length} result${cards.length === 1 ? '' : 's'} for "${query}", led by "${cards[0].title}".${withheld ? ` ${withheld} hidden by entitlements.` : ''}`;
  try {
    const host = (process.env.DATABRICKS_HOST ?? '').replace(/\/$/, '').replace(/^(?!https?:\/\/)/, 'https://');
    if (!host) return fallback;
    const headers = await appSpHeaders();
    headers.set('Content-Type', 'application/json');
    const body = {
      messages: [
        {
          role: 'system',
          content:
            'You summarize internal knowledge-search results for a consultant. Write 2 to 3 plain sentences. State what the search surfaced, name the most reusable asset, and note how many results are hidden by entitlements if any. No preamble, no bullet points, no markdown.',
        },
        {
          role: 'user',
          content: `Query: ${query}\nResults: ${JSON.stringify(top)}\nHidden by entitlements: ${withheld}`,
        },
      ],
      max_tokens: 180,
      temperature: 0.2,
    };
    const resp = await fetch(`${host}/serving-endpoints/databricks-gpt-5-4-mini/invocations`, {
      method: 'POST',
      headers,
      signal: AbortSignal.timeout(20000),
      body: JSON.stringify(body),
    });
    if (!resp.ok) return fallback;
    const data = (await resp.json()) as {
      choices?: Array<{ message?: { content?: string } }>;
    };
    const text = data.choices?.[0]?.message?.content?.trim();
    return text && text.length > 0 ? text : fallback;
  } catch {
    return fallback;
  }
}

/**
 * AI-rewrite an email body. Returns the original on any failure so the
 * composer never loses the user's draft.
 */
async function rewriteEmail(
  req: import('express').Request,
  body: string,
  tone: string,
): Promise<string> {
  if (!body.trim()) return body;
  try {
    const host = (process.env.DATABRICKS_HOST ?? '').replace(/\/$/, '').replace(/^(?!https?:\/\/)/, 'https://');
    if (!host) return body;
    const headers = await appSpHeaders();
    headers.set('Content-Type', 'application/json');
    const payload = {
      messages: [
        {
          role: 'system',
          content:
            'You rewrite a short internal business email. Keep the meaning, the recipient greeting, and the sign-off. Make it ' +
            tone +
            '. Return only the rewritten email body, no preamble, no quotes, no markdown.',
        },
        { role: 'user', content: body },
      ],
      max_tokens: 400,
      temperature: 0.4,
    };
    const resp = await fetch(`${host}/serving-endpoints/databricks-gpt-5-4-mini/invocations`, {
      method: 'POST',
      headers,
      signal: AbortSignal.timeout(20000),
      body: JSON.stringify(payload),
    });
    if (!resp.ok) return body;
    const data = (await resp.json()) as { choices?: Array<{ message?: { content?: string } }> };
    const text = data.choices?.[0]?.message?.content?.trim();
    return text && text.length > 0 ? text : body;
  } catch {
    return body;
  }
}
