import { createHash } from 'node:crypto';
import { Application } from 'express';
import { getWorkspaceClient } from '@databricks/appkit';
import { FIRM_NAME } from './branding';

interface AppKitWithLakebaseAndServer {
  lakebase: { query(text: string, params?: unknown[]): Promise<{ rows: Record<string, unknown>[] }> };
  server: { extend(fn: (app: Application) => void): void };
}

// Default Foundation Model endpoint — overridden by OUTREACH_MODEL_ENDPOINT env binding.
const DEFAULT_MODEL = 'databricks-claude-sonnet-4-5';

const TABLE_EXISTS_SQL = `
  SELECT 1 FROM information_schema.tables
  WHERE table_schema = 'app' AND table_name = 'outreach_drafts'`;
const SETUP_SCHEMA_SQL = `CREATE SCHEMA IF NOT EXISTS app`;
const CREATE_TABLE_SQL = `
  CREATE TABLE IF NOT EXISTS app.outreach_drafts (
    id SERIAL PRIMARY KEY,
    household_id TEXT NOT NULL,
    -- SHA-256 fingerprint of the full outreach context (advisor identity + cascade content),
    -- not just the advisor; kept the historical column name for migration compatibility.
    advisor_key TEXT NOT NULL DEFAULT '',
    draft_text TEXT NOT NULL,
    model TEXT,
    generated_on DATE NOT NULL DEFAULT CURRENT_DATE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
  )`;
// Idempotent migration so tables created before advisor_key existed carry the column.
const ADD_ADVISOR_KEY_SQL = `
  ALTER TABLE app.outreach_drafts ADD COLUMN IF NOT EXISTS advisor_key TEXT NOT NULL DEFAULT ''`;
// Rows written under the old schema have advisor_key='' and can never match a real hash, so they
// are dead cache entries. Purge them once on boot to avoid orphaned rows accumulating forever.
const PURGE_ORPHAN_DRAFTS_SQL = `DELETE FROM app.outreach_drafts WHERE advisor_key = ''`;

// The cached draft is derived from the advisor identity AND the cascade context fed to the
// prompt, so the cache key must fingerprint the ENTIRE context, not just the advisor. Hashing
// the full context means a same-day re-run with changed cascade content (new summary/talking
// points) is a cache MISS and regenerates, while identical inputs correctly hit — and
// context-less callers no longer all collapse into one shared bucket. Relies on ctx being
// built with a fixed field order (see the ctx literal in the route) for a stable hash.
function cacheKeyFor(ctx: OutreachContext): string {
  return createHash('sha256').update(JSON.stringify(ctx)).digest('hex');
}

function buildSystemPrompt(): string {
  return (
    `You are a senior financial advisor at ${FIRM_NAME} writing a personal outreach email to a private-wealth client.\n` +
    'Voice: first-person, warm, insightful, professional — never pushy, never sales-scripted.\n' +
    'Length: 150–220 words, plain text only (no markdown, no bullet symbols, no asterisks).\n' +
    'Structure: start with a genuine observation grounded in the client data provided; then either (a) propose a\n' +
    'review meeting when attrition risk is elevated or the next review date is within 60 days, or (b) offer to share\n' +
    'your thinking on a fresh opportunity when the relationship is steady.\n' +
    'Constraints: client-facing prose only — never reference internal scores, internal system names, coaching\n' +
    'phrasing, or metric labels. Include "Dear [Name]," as the greeting. End with "Warm regards," on its own line, ' +
    'followed by the advisor name and then the advisor title on separate lines.'
  );
}

interface OutreachContext {
  household_name?: string;
  next_review_date?: string;
  relationship_since?: string;
  latest_activity?: string;
  responsiveness_narrative?: string;
  financial_complexity?: string;
  propensity_to_expand?: string;
  liquidity_signal?: string;
  nextgen_signal?: string;
  philanthropic_signal?: string;
  top_opportunity_value?: string | number;
  held_away_amount?: string | number;
  wallet_share?: string | number;
  named_trusts?: string;
  attrition_level?: string;
  talking_points?: string[];
  plain_summary?: string;
  advisor_name?: string;
  advisor_title?: string;
}

function buildUserPrompt(household_id: string, ctx: OutreachContext): string {
  const lines: string[] = ['Client context for this outreach email:'];
  lines.push(`Household ID: ${household_id}`);
  if (ctx.household_name) lines.push(`Client: ${ctx.household_name}`);
  if (ctx.relationship_since) lines.push(`Relationship since: ${ctx.relationship_since}`);
  if (ctx.next_review_date) lines.push(`Next scheduled review: ${ctx.next_review_date}`);
  if (ctx.latest_activity) lines.push(`Most recent activity: ${ctx.latest_activity}`);
  if (ctx.responsiveness_narrative) lines.push(`Engagement profile: ${ctx.responsiveness_narrative}`);
  if (ctx.financial_complexity) lines.push(`Financial complexity: ${ctx.financial_complexity}`);
  if (ctx.propensity_to_expand) lines.push(`Propensity to expand: ${ctx.propensity_to_expand}`);
  if (ctx.liquidity_signal) lines.push(`Liquidity signal: ${ctx.liquidity_signal}`);
  if (ctx.nextgen_signal) lines.push(`Next-gen signal: ${ctx.nextgen_signal}`);
  if (ctx.philanthropic_signal) lines.push(`Philanthropic signal: ${ctx.philanthropic_signal}`);
  if (ctx.top_opportunity_value != null) lines.push(`Top opportunity value: ${ctx.top_opportunity_value}`);
  if (ctx.held_away_amount != null) lines.push(`Held-away assets: ${ctx.held_away_amount}`);
  if (ctx.wallet_share != null) lines.push(`Current wallet share: ${ctx.wallet_share}`);
  if (ctx.named_trusts) lines.push(`Named trusts: ${ctx.named_trusts}`);
  if (ctx.attrition_level) lines.push(`Attrition risk level: ${ctx.attrition_level}`);
  if (ctx.plain_summary) lines.push(`\nAgent cascade summary: ${ctx.plain_summary}`);
  if (ctx.talking_points?.length) {
    lines.push(`Key themes: ${ctx.talking_points.slice(0, 5).join('; ')}`);
  }
  if (ctx.advisor_name) lines.push(`Advisor name: ${ctx.advisor_name}`);
  if (ctx.advisor_title) lines.push(`Advisor title: ${ctx.advisor_title}`);
  lines.push('\nPlease write the outreach email now.');
  return lines.join('\n');
}

export async function setupOutreachLakebaseRoutes(appkit: AppKitWithLakebaseAndServer) {
  // True once the table (with advisor_key) is confirmed present. The cache queries
  // reference advisor_key, so we only touch the cache when the schema is ready —
  // otherwise we cleanly bypass it instead of throwing 'column does not exist' per request.
  let cacheReady = false;

  // Bootstrap table — wrapped in try/catch so a boot failure never crashes the app.
  try {
    const { rows } = await appkit.lakebase.query(TABLE_EXISTS_SQL);
    if (rows.length === 0) {
      await appkit.lakebase.query(SETUP_SCHEMA_SQL);
      await appkit.lakebase.query(CREATE_TABLE_SQL);
      console.log('[lakebase] Created table app.outreach_drafts');
    }
    // Always run — brings pre-existing tables up to the current schema.
    await appkit.lakebase.query(ADD_ADVISOR_KEY_SQL);
    // Drop cache rows orphaned by the schema change (advisor_key='' can't match any hash).
    await appkit.lakebase.query(PURGE_ORPHAN_DRAFTS_SQL);
    cacheReady = true;
  } catch (err) {
    console.warn('[lakebase] outreach_drafts setup failed — caching disabled:', (err as Error).message);
  }

  appkit.server.extend((app) => {
    // POST so that context fields can be sent as a JSON body.
    // Cache key = household_id + CURRENT_DATE + a hash of the full context (advisor identity
    // and cascade content), so a same-day request regenerates whenever that context changes.
    app.post('/api/outreach-draft', async (req, res) => {
      // req.body is `any` from Express; narrow it once to a typed context bag so
      // every field read below is type-safe (keeps this file lint-clean).
      const body = (req.body ?? {}) as OutreachContext & { household_id?: string };
      // req.query values are string | ParsedQs | arrays; take only a plain string.
      const queryId = typeof req.query.household_id === 'string' ? req.query.household_id : '';
      const household_id = queryId || body.household_id || '';
      if (!household_id) {
        res.status(400).json({ error: 'household_id required' });
        return;
      }

      // Build the canonical context once (fixed field order) so the same context always
      // hashes to the same cache key regardless of incoming JSON key order.
      const ctx: OutreachContext = {
        household_name: body.household_name,
        next_review_date: body.next_review_date,
        relationship_since: body.relationship_since,
        latest_activity: body.latest_activity,
        responsiveness_narrative: body.responsiveness_narrative,
        financial_complexity: body.financial_complexity,
        propensity_to_expand: body.propensity_to_expand,
        liquidity_signal: body.liquidity_signal,
        nextgen_signal: body.nextgen_signal,
        philanthropic_signal: body.philanthropic_signal,
        top_opportunity_value: body.top_opportunity_value,
        held_away_amount: body.held_away_amount,
        wallet_share: body.wallet_share,
        named_trusts: body.named_trusts,
        attrition_level: body.attrition_level,
        talking_points: Array.isArray(body.talking_points) ? body.talking_points : undefined,
        plain_summary: body.plain_summary,
        advisor_name: body.advisor_name,
        advisor_title: body.advisor_title,
      };

      // Fingerprint of advisor identity + cascade context — see cacheKeyFor.
      // (Stored in the advisor_key column, retained for migration compatibility.)
      const advisorKey = cacheKeyFor(ctx);

      // Cache hit — return today's row without calling the model. Skipped if the schema
      // migration didn't complete, so we never issue a query against a missing column.
      if (cacheReady) {
        try {
          const cacheResult = await appkit.lakebase.query(
            `SELECT draft_text, model FROM app.outreach_drafts
             WHERE household_id = $1 AND advisor_key = $2 AND generated_on = CURRENT_DATE
             ORDER BY created_at DESC LIMIT 1`,
            [household_id, advisorKey]
          );
          if (cacheResult.rows.length > 0) {
            res.setHeader('X-Cache', 'HIT');
            res.json({
              draft_text: cacheResult.rows[0].draft_text as string,
              model: (cacheResult.rows[0].model as string) ?? DEFAULT_MODEL,
              cached: true,
            });
            return;
          }
        } catch (err) {
          // Cache unavailable — fall through to generation.
          console.warn('[outreach] cache check failed:', (err as Error).message);
        }
      }

      // Endpoint name: env binding first, else the default FM name.
      const endpointName = process.env.OUTREACH_MODEL_ENDPOINT ?? DEFAULT_MODEL;

      try {
        const ws = getWorkspaceClient({});
        await ws.config.ensureResolved();
        const host = ws.config.host;
        if (!host) {
          res.status(503).json({ error: 'DATABRICKS_HOST not configured' });
          return;
        }

        const authHeaders = new Headers({ 'Content-Type': 'application/json' });
        await ws.config.authenticate(authHeaders);

        const payload = {
          messages: [
            { role: 'system', content: buildSystemPrompt() },
            { role: 'user', content: buildUserPrompt(household_id, ctx) },
          ],
          max_tokens: 450,
        };

        const upstream = await fetch(`${host}/serving-endpoints/${endpointName}/invocations`, {
          method: 'POST',
          headers: authHeaders,
          body: JSON.stringify(payload),
        });

        if (!upstream.ok) {
          const text = await upstream.text().catch(() => '');
          console.error('[outreach] upstream error', upstream.status, text.slice(0, 300));
          res.status(503).json({ error: 'FM endpoint error', detail: text.slice(0, 300) });
          return;
        }

        const json = (await upstream.json()) as {
          choices?: Array<{ message?: { content?: string } }>;
        };
        const draft_text = json?.choices?.[0]?.message?.content?.trim() ?? '';

        if (!draft_text) {
          res.status(503).json({ error: 'Empty response from model' });
          return;
        }

        // Write-through cache insert (non-fatal on failure; skipped if schema isn't ready).
        if (cacheReady) {
          try {
            await appkit.lakebase.query(
              `INSERT INTO app.outreach_drafts (household_id, advisor_key, draft_text, model) VALUES ($1, $2, $3, $4)`,
              [household_id, advisorKey, draft_text, endpointName]
            );
          } catch (insertErr) {
            console.warn('[outreach] cache insert failed:', (insertErr as Error).message);
          }
        }

        res.setHeader('X-Cache', 'MISS');
        res.json({ draft_text, model: endpointName, cached: false });
      } catch (err) {
        console.error('[outreach] generation failed:', err);
        res.status(503).json({ error: (err as Error).message });
      }
    });
  });
}
