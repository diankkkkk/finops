/**
 * Server boot — the ONE place where all backend pieces get wired together.
 *
 * Template responsibilities, in order:
 *   1. Read `config/app.json` (the use-case knobs — agent endpoint, warehouse,
 *      dashboard, Delta sync tables, branding, scripted demo chain).
 *   2. Create the AppKit app with the 3 plugins we rely on:
 *        - server()     → Express, OBO auth forwarding, serve-the-client
 *        - lakebase()   → Postgres pool backed by Databricks Lakebase
 *        - analytics()  → SQL-warehouse-backed typed queries (AnalyticsView)
 *   3. Run Drizzle migrations against Lakebase (safe-to-re-run on boot).
 *   4. One-shot sync of Delta tables into the Lakebase mirror (`syncFromDelta`)
 *      so the app has an OLTP-friendly local copy of the read-only lakehouse.
 *   5. Get-or-create the MLflow experiment that will hold agent traces, then
 *      `mlflow.init(...)` so `@openai/agents` runs are recorded automatically.
 *   6. Register the Express routes (config, chat, domain CRUD, admin).
 *
 * Where things live:
 *   • `config/app.json`        — branding, Genie space ID, agent model, MLflow
 *                                 experiment path, Delta source tables, the
 *                                 scripted assistant prompts.
 *   • `db/schema.ts`, `db/migrate.ts` — Lakebase tables (app state).
 *   • `db/sync.ts`             — one-shot Delta → Lakebase copy at boot.
 *   • `db/queries/*.ts`        — domain queries (queue, Discover, taxonomy…).
 *   • `agent/sanitizeops.ts`   — the assistant: tools + instructions.
 *   • `lib/classifyAssets.ts`, `lib/triage.ts` — AI tagging + real-time triage.
 *   • `routes/*.ts`            — REST endpoints.
 *   • `client/src/shared/types.ts` — shared domain types.
 */
import { installLogger } from './lib/logger.js';
installLogger();

import {
  createApp,
  server,
  lakebase,
  analytics,
} from '@databricks/appkit';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';
import { z } from 'zod';

import * as mlflow from 'mlflow-tracing';

import { createDb } from './db/index.js';
import { runMigrations, ensureWorkflowColumns } from './db/migrate.js';
import { seedGovernance, seedExpertise } from './db/queries/govern.js';
import { seedDemoEngagements, seedDiscoverVolume } from './db/queries/demoSeed.js';
import { syncFromDelta } from './db/sync.js';
import { classifyAssets } from './lib/classifyAssets.js';
import { trackView } from './lib/usage-tracker.js';
import { ensureMlflowExperiment } from './lib/mlflow.js';

import { registerConfigRoutes } from './routes/config.js';
import { registerChatRoutes } from './routes/chat.js';
import { registerReturnsRoutes } from './routes/returns.js';
import { registerIntakeRoutes } from './routes/intake.js';
import { registerTaxonomyRoutes } from './routes/taxonomy.js';
import { registerDiscoverPeopleRoutes } from './routes/discoverPeople.js';
import { registerScopeRoutes } from './routes/scope.js';
import { registerScopeAdminRoutes } from './routes/scopeAdmin.js';
import { makeIsScopeAdmin } from './lib/admin.js';
import { seedScopeConfig } from './db/queries/scopeConfig.js';
import { registerActivityRoutes } from './routes/activity.js';
import { registerAdminRoutes } from './routes/admin.js';
import { registerDevLogRoutes } from './routes/dev-log.js';

// ============================================================================
// Config
// ============================================================================

type AppConfig = {
  /** Genie space ID (32-char hex) the assistant's `ask_genie` tool queries. */
  genieSpaceId?: string;
  /** Pinned MLflow experiment id, used by AppHeader's "Experiment" link.
   * Optional — most demos rely on `agentMlflowExperimentPath` below to
   * auto-create a per-app experiment instead of pinning a legacy one. */
  mlflowExperimentId?: string;
  /** Workspace path where the agent's traces will be recorded. Auto-
   * created at server boot if it doesn't exist; the resulting experiment
   * id is published as `agentMlflowExperimentId` on /api/config and is
   * what the chat "View trace" deep-link points at.
   *
   * IMPORTANT: leave this set in `config/app.json`. If empty, traces have
   * nowhere to land and the chat shows "Trace pending…" forever — which
   * is also why the previous version of this template had a real value
   * baked in. The path should be unique per app (we use the app name)
   * so multiple demos in the same workspace don't share an experiment.
   *
   * Format: `/Users/<email>/<app-name>-agent-traces`
   * Example: `/Users/me@example.com/firm-knowledge-copilot-agent-traces`
   *
   * The path is created via the MLflow REST API (POST /api/2.0/mlflow/
   * experiments/create); the running app's principal must have CAN_EDIT
   * on the parent folder. In Databricks Apps the service principal owns
   * its own /Users/<sp> folder, so the standard pattern works in prod
   * too. See `lib/mlflow.ts` for the bootstrap. */
  agentMlflowExperimentPath?: string;
  agentModel?: string;
  branding: { appName: string };
  assistantScript?: Array<{
    label: string;
    prompt: string;
    triggerAfter?: string[];
  }>;
  data?: {
    catalog: string;
    schema: string;
    tables: {
      sanitizationQueue: string;
      discoverableAssets: string;
      people: string;
      accessRequests: string;
      assetLifecycle: string;
      sanitizationTriage?: string;
    };
  };
  /** UC Volume path that holds the rendered preview images. The preview
   *  proxy route serves bytes from here. */
  previewVolumePath?: string;
  /** UC Volume holding the 'meridian' corpus (_manifest/manifest.csv). The
   *  Intake connected-sources endpoints read it. */
  meridianVolumePath?: string;
};

// ─────────────────────────────────────────────────────────────────────────
// Validate config/app.json at boot — fail fast with one clear message
// instead of letting a typo surface as a 500 deep in the agent loop or
// a literal `<your-email>` reaching MLflow.
//
// Schema mirrors the `AppConfig` type above; `_*_help` keys in the JSON
// are documentation and pass through unread. Unknown extra keys are
// allowed (`.passthrough()`-equivalent — we only assert the required shape).
// ─────────────────────────────────────────────────────────────────────────

const tablesSchema = z.object({
  sanitizationQueue: z.string().min(1),
  discoverableAssets: z.string().min(1),
  people: z.string().min(1),
  accessRequests: z.string().min(1),
  assetLifecycle: z.string().min(1),
  // Optional — the ML predictions table. db/sync.ts falls back to the
  // queue's triage_route if the table doesn't exist yet.
  sanitizationTriage: z.string().optional(),
});

const appConfigSchema = z
  .object({
    genieSpaceId: z.string().optional(),
    mlflowExperimentId: z.string().optional(),
    agentMlflowExperimentPath: z.string().optional(),
    agentModel: z.string().optional(),
    branding: z.object({ appName: z.string().min(1) }),
    assistantScript: z
      .array(
        z.object({
          label: z.string().optional(),
          prompt: z.string().min(1),
          triggerAfter: z.array(z.string()).optional(),
        }),
      )
      .optional(),
    data: z
      .object({
        catalog: z.string().min(1),
        schema: z.string().min(1),
        tables: tablesSchema,
      })
      .optional(),
    previewVolumePath: z.string().optional(),
    meridianVolumePath: z.string().optional(),
  })
  .passthrough(); // _*_help keys + future fields are fine

const CONFIG_PATH = resolve(
  dirname(fileURLToPath(import.meta.url)),
  '../config/app.json',
);

function loadAppConfig(): AppConfig {
  let raw: string;
  try {
    raw = readFileSync(CONFIG_PATH, 'utf8');
  } catch (e) {
    throw new Error(
      `[config] Could not read ${CONFIG_PATH}: ${(e as Error).message}`,
    );
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch (e) {
    throw new Error(
      `[config] ${CONFIG_PATH} is not valid JSON: ${(e as Error).message}`,
    );
  }

  const result = appConfigSchema.safeParse(parsed);
  if (!result.success) {
    const issues = result.error.issues
      .map((i) => `  • ${i.path.join('.') || '<root>'}: ${i.message}`)
      .join('\n');
    throw new Error(
      `[config] ${CONFIG_PATH} failed validation:\n${issues}`,
    );
  }

  // Surface unfilled placeholders like "/Users/<your-email>/..." that
  // would otherwise cause a confusing MLflow 404 / dashboard 403 later.
  // Two tiers:
  //   - WARN for optional fields with a graceful empty-path fallback
  //     (mlflow paths are opt-in; missing → "Trace pending…" but the app
  //      still boots and serves the demo).
  //   - ERROR for fields the rest of the boot depends on (the dashboard
  //     iframe + data sync — empty <placeholder> means the agent didn't
  //     substitute and the app will half-work in confusing ways).
  const hasPlaceholder = (v: unknown): v is string =>
    typeof v === 'string' && /<[^>]+>/.test(v);

  const warnPlaceholders: Array<[string, string | undefined]> = [
    ['agentMlflowExperimentPath', result.data.agentMlflowExperimentPath],
    ['mlflowExperimentId', result.data.mlflowExperimentId],
  ];
  for (const [k, v] of warnPlaceholders) {
    if (hasPlaceholder(v)) {
      console.warn(
        `[config] ${k} contains an unfilled <placeholder>: ${v} — feature will be skipped at boot.`,
      );
    }
  }

  const errorPlaceholders: Array<[string, string | undefined]> = [
    ['branding.appName', result.data.branding?.appName],
    ['data.catalog', result.data.data?.catalog],
    ['data.schema', result.data.data?.schema],
  ];
  const unfilled = errorPlaceholders.filter(([, v]) => hasPlaceholder(v));
  if (unfilled.length > 0) {
    const list = unfilled
      .map(([k, v]) => `  • ${k} = ${v} (contains a <placeholder>)`)
      .join('\n');
    throw new Error(
      `[config] ${CONFIG_PATH} has unfilled placeholders — replace them with real values:\n${list}`,
    );
  }

  return result.data as AppConfig;
}

const appConfig = loadAppConfig();

// Populated by ensureMlflowExperiment() below; read by /api/config.
let agentExperimentId: string | null = null;

// ============================================================================
// Error logging — compact by default so bulk-insert failures (DrizzleQueryError
// with thousands of params) don't flood the terminal.
// ============================================================================

function logErrorCompact(prefix: string, err: unknown): void {
  const e = err as {
    name?: string;
    message?: string;
    stack?: string;
    cause?: { code?: string; detail?: string; constraint?: string; table?: string };
    query?: string;
  };
  // Drizzle stuffs the full query + every parameter value into err.message,
  // which can be 100k+ chars on bulk inserts — truncate everything hard.
  const parts = [truncate(e.message ?? String(err), 300)];
  if (e.cause?.code) parts.push(`pg=${e.cause.code}`);
  if (e.cause?.constraint) parts.push(`constraint=${e.cause.constraint}`);
  if (e.cause?.detail) parts.push(`detail=${truncate(e.cause.detail, 200)}`);
  if (e.query) parts.push(`query=${truncate(e.query, 200)}`);

  // Print the header + stack frames in a SINGLE console.error call so the
  // logger emits one timestamp/level prefix with indented continuation lines.
  // Strip the leading "Name: message" lines from e.stack (Node duplicates the
  // message at the top) — we already printed the message above.
  const header = `${prefix} ${parts.join(' | ')}`;
  const frames = e.stack
    ? e.stack
        .split('\n')
        .filter((l) => l.trimStart().startsWith('at '))
        .slice(0, 12)
        .map((l) => truncate(l.trimStart(), 300))
        .join('\n')
    : '';
  console.error(frames ? `${header}\n${frames}` : header);
}

function truncate(s: string, n: number): string {
  return s.length > n ? `${s.slice(0, n)}… (+${s.length - n} chars)` : s;
}

process.on('unhandledRejection', (reason) => {
  logErrorCompact('[unhandledRejection]', reason);
});

process.on('uncaughtException', (err) => {
  logErrorCompact('[uncaughtException]', err);
});

// ============================================================================
// Boot
// ============================================================================

const t0 = Date.now();
const ms = () => `${Date.now() - t0}ms`;

const appkit = await createApp({
  plugins: [
    server({ autoStart: false }),
    // Pass full resource paths so AppKit's resource registry can resolve
    // permissions + bundle bindings (suppresses the dev-mode "missing
    // required resources" warning). The actual pg.Pool connection still
    // uses PGHOST/PGDATABASE/PGPORT/PGSSLMODE from env.
    lakebase({
      branch: process.env.LAKEBASE_BRANCH,
      database: process.env.LAKEBASE_DATABASE,
    }),
    analytics({}),
  ],
});
console.log(`[boot +${ms()}] AppKit created`);

const db = createDb(appkit.lakebase.pool);

// Surface pg-pool error events so transient driver failures don't crash
// the process with "Unhandled 'error' event". Real bug; must log.
appkit.lakebase.pool.on('error', (err: Error) => {
  logErrorCompact('[pg-pool]', err);
});

// ============================================================================
// Migration gate — block DB-dependent routes until migrations finish.
//
// Server starts accepting traffic immediately so the UI's shell can render,
// but any /api/* route that touches the DB waits on `migrationsReady`. If
// migrations finish in time → request proceeds normally. If they exceed the
// timeout → 503 + Retry-After so the browser retries (not a 500 the user
// has to chase).
//
// If migrations actually FAIL, `migrationsReady` rejects and the gate
// returns 503 with the real error message — which is a real bug worth
// surfacing in the browser.
// ============================================================================

// Routes that don't touch the DB and should NOT block on migrations.
// Lets the AppHeader render user identity + warehouse status during boot
// instead of spinning a 503 until the gate clears.
const STARTUP_SAFE_PATHS = new Set([
  '/api/config',
  '/api/me',
  '/api/warehouse',
]);
const STARTUP_SAFE_PREFIXES = ['/api/log/'];

let migrationsDone = false;
let migrationsFailure: Error | null = null;
// Resolved once migrations + sync complete; rejected on failure.
// Re-assigned in the background-init block below; declared here so the
// middleware can close over it.
let migrationsReady: Promise<void> = new Promise(() => {
  // No-op until the background-init block replaces this.
});

// ============================================================================
// Routes — register immediately so server can start while DB catches up.
// ============================================================================

// dbdemos-tracker: one view per page load. Only HTML GETs (not /api, not assets).
appkit.server.extend((app) => {
  app.use((req, _res, next) => {
    if (req.method === 'GET' && !req.path.startsWith('/api') && req.headers.accept?.includes('text/html')) trackView(req, req.path);
    next();
  });
});

appkit.server.extend((app) => {
  // Never stale-cache the HTML shell. The client is a single-page app whose
  // entry (index.html and the SPA routes /, /operations, /analytics, …) points
  // at content-hashed /assets/* bundles. Those assets are immutable and safe to
  // cache forever, but if the browser caches the HTML entry it keeps loading an
  // OLD bundle after a redeploy — the "changes don't show without a hard refresh"
  // problem. Force revalidation of the HTML only; leave /api and /assets alone.
  app.use((req, res, next) => {
    const p = req.path;
    if (!p.startsWith('/api') && !p.startsWith('/assets/')) {
      res.setHeader('Cache-Control', 'no-store, no-cache, must-revalidate');
      res.setHeader('Pragma', 'no-cache');
    }
    next();
  });

  // Gate DB-dependent routes until migrations are ready. Lives BEFORE
  // route registration so it applies to every /api/* handler.
  app.use('/api', async (req, res, next) => {
    if (migrationsDone) return next();
    if (STARTUP_SAFE_PATHS.has(req.path)) return next();
    if (STARTUP_SAFE_PREFIXES.some((p) => req.path.startsWith(p))) return next();
    if (migrationsFailure) {
      // Surface the real failure in the browser, not just the terminal.
      // Don't try to recover here.
      res.status(503).json({
        error: `Database initialization failed: ${migrationsFailure.message}`,
      });
      return;
    }
    try {
      await Promise.race([
        migrationsReady,
        new Promise((_, rej) =>
          setTimeout(() => rej(new Error('startup-timeout')), 5000),
        ),
      ]);
      next();
    } catch (e) {
      const isTimeout =
        e instanceof Error && e.message === 'startup-timeout';
      res.set('Retry-After', '2').status(503).json({
        error: isTimeout
          ? 'Database is still initializing — please retry in a moment.'
          : `Database initialization failed: ${(e as Error).message}`,
      });
    }
  });

  registerConfigRoutes(app, {
    appConfig,
    getAgentExperimentId: () => agentExperimentId,
  });
  registerChatRoutes(app, {
    db,
    appConfig: {
      genieSpaceId: appConfig.genieSpaceId,
      agentModel: appConfig.agentModel,
    },
  });
  registerReturnsRoutes(app, {
    db,
    previewVolumePath:
      appConfig.previewVolumePath ??
      '/Volumes/proserv/knowledge_intelligence_hub/raw_data',
    genieSpaceId: appConfig.genieSpaceId,
    catalogSchema: appConfig.data ? `${appConfig.data.catalog}.${appConfig.data.schema}` : null,
  });
  registerActivityRoutes(app, { db });
  registerAdminRoutes(app, { db, data: appConfig.data });
  registerIntakeRoutes(app, {
    db,
    meridianVolumePath:
      appConfig.meridianVolumePath ??
      '/Volumes/proserv/knowledge_intelligence_hub/meridian',
    catalogSchema: appConfig.data ? `${appConfig.data.catalog}.${appConfig.data.schema}` : null,
  });
  registerTaxonomyRoutes(app, { db });
  registerDiscoverPeopleRoutes(app, { db });
  registerScopeRoutes(app, { db });
  registerScopeAdminRoutes(app, { db, isAdmin: makeIsScopeAdmin((appConfig as { scopeAdminEmails?: string[] }).scopeAdminEmails) });

  if (process.env.DEV_CLIENT_ERROR_LOG === '1') {
    registerDevLogRoutes(app, logErrorCompact);
    console.log('[boot] DEV_CLIENT_ERROR_LOG=1 → /api/log/client-error enabled');
  }

  // Global error handler — Express 5 forwards unhandled async rejections
  // here automatically, so routes don't need individual try/catch blocks.
  // Logs a compact summary; huge params/queries (e.g. DrizzleQueryError with
  // 12k-param bulk inserts) would otherwise flood the terminal and crash it.
  app.use(
    (
      err: Error,
      req: import('express').Request,
      res: import('express').Response,
      _next: import('express').NextFunction,
    ) => {
      logErrorCompact(`[500] ${req.method} ${req.path}`, err);
      if (!res.headersSent) {
        res.status(500).json({ error: err.message });
      }
    },
  );
});

await appkit.server.start();
console.log(`[boot +${ms()}] Server listening — background init in progress…`);

// ============================================================================
// Background init — migrations, sync, MLflow run after server is up.
// Requests that hit the DB before migrations finish will fail; that's fine
// for dev — the UI will retry on next navigation.
// ============================================================================

// Resolve MLflow experiment ID (HTTP call) in parallel with DB init,
// but defer mlflow.init() until after sync — otherwise the SDK instruments
// sync queries that have no parent span and produces noisy warnings.
const mlflowIdPromise = (async () => {
  if (!appConfig.agentMlflowExperimentPath) {
    // Loud warning so this never silently breaks the "View trace" link in
    // the chat (the symptom is "Trace pending…" forever — see FeedbackRow).
    // Set `agentMlflowExperimentPath` in config/app.json. See the field
    // doc on AppConfig above for the recommended format.
    console.warn(
      '[boot] config.agentMlflowExperimentPath is empty — agent traces will NOT be recorded and the chat "View trace" link will show "Trace pending…". Set a path like "/Users/<your-email>/<app-name>-agent-traces" in config/app.json.',
    );
    return null;
  }
  const host = (process.env.DATABRICKS_HOST ?? '').replace(/\/$/, '').replace(/^(?!https?:\/\/)/, 'https://');
  if (!host) {
    console.warn('[boot] DATABRICKS_HOST not set — skipping MLflow experiment bootstrap.');
    return null;
  }
  try {
    const id = await ensureMlflowExperiment(host, appConfig.agentMlflowExperimentPath);
    console.log(`[boot +${ms()}] MLflow experiment resolved (id=${id}) — traces will land at ${appConfig.agentMlflowExperimentPath}`);
    return id;
  } catch (e) {
    console.warn(
      `[boot] MLflow experiment bootstrap failed for ${appConfig.agentMlflowExperimentPath} — "View trace" link will show "Trace pending…":`,
      (e as Error).message,
    );
    return null;
  }
})();

// Migrations → sync → then activate MLflow tracing. The promise here is
// what the /api gate middleware awaits.
migrationsReady = (async () => {
  try {
    await runMigrations(db);
    await ensureWorkflowColumns(db);
    await seedGovernance(db);
    await seedScopeConfig(db); // publish v1 of the scope config (expert priors) once
    console.log(`[boot +${ms()}] Migrations up to date`);
    if (appConfig.data) {
      await syncFromDelta(db, appConfig.data);
      console.log(`[boot +${ms()}] Delta sync done`);
      // Reseed the expert graph AFTER the sync — seedGovernance ran before
      // people were mirrored, so on a fresh/empty DB it would have seeded
      // nothing. This is a no-op once expertise is already populated.
      await seedExpertise(db);
      console.log(`[boot +${ms()}] Expertise seeded`);
      // Synthetic demo engagements (M&A + migration) into "Uploaded Today".
      await seedDemoEngagements(db);
      console.log(`[boot +${ms()}] Demo engagements seeded`);
      // Big-firm discoverable volume (thousands) for a realistic Discover page.
      await seedDiscoverVolume(db);
      console.log(`[boot +${ms()}] Discover volume seeded`);
      // Tag any untagged / stale assets with ai_classify (background — the app
      // serves immediately; Discover shows tags as they land).
      void classifyAssets(db);
    }
    migrationsDone = true;
  } catch (e) {
    // Real failure — surfaced to the browser below.
    // The gate middleware reads `migrationsFailure` and returns it to the
    // browser so the user sees the failure inline, not just in the terminal.
    migrationsFailure = e instanceof Error ? e : new Error(String(e));
    logErrorCompact('[boot] DB init failed:', e);
    throw migrationsFailure;
  }
})();
// Swallow the rejection at the top level — the gate handles it. Without
// this, the promise rejection logs a second time via unhandledRejection.
migrationsReady.catch(() => {});

(async () => {
  // Wait for migrations to complete (or fail) before doing MLflow setup —
  // MLflow doesn't depend on the DB, but ordering keeps the boot log readable.
  await migrationsReady.catch(() => {/* gate already surfaced this */});
  // Now safe to enable tracing — sync queries are done.
  agentExperimentId = await mlflowIdPromise;
  if (agentExperimentId) {
    mlflow.init({ trackingUri: 'databricks', experimentId: agentExperimentId });
    console.log(`[boot +${ms()}] MLflow tracing active`);

    // Silence one specific mlflow-tracing warning that fires for every
    // Lakebase query made outside an agent turn (route handlers persisting
    // messages, list endpoints, etc.). The Lakebase pool auto-creates an
    // OTel `lakebase.query` span on every pool.query call; when there's
    // no parent mlflow trace (because the call isn't inside withSpan),
    // mlflow-tracing's exporter logs "No trace ID found for span
    // lakebase.query. Skipping." once per query.
    //
    // This is intentional behavior — those queries don't belong in an
    // agent trace — but it produces log noise on every chat-stream
    // request (~3 queries before the agent runs). Inside an agent turn,
    // queries DO get adopted via withSpan (see chat-stream/agent-stream.ts).
    const origWarn = console.warn.bind(console);
    console.warn = (...args: unknown[]) => {
      const first = args[0];
      if (
        typeof first === 'string' &&
        first.includes('No trace ID found for span lakebase.query')
      ) {
        return;
      }
      origWarn(...args);
    };
  }
})();
