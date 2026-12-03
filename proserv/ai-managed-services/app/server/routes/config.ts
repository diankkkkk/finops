import type { Application } from 'express';
import { getExecutionContext } from '@databricks/appkit';
import { getCurrentUserInfo } from '../lib/user.js';
import { execSql } from '../db/sync.js';

/**
 * App metadata routes: /api/config, /api/me, /api/warehouse, /api/resources.
 * Stateless reads that describe "what is this app" to the client.
 */

// Configs are passed in (not read from disk again) so the caller owns the
// parse + validation step.
type Deps = {
  appConfig: {
    mlflowExperimentId?: string;
    dashboardId: string;
    /** Optional workspace resource ids exposed by /api/resources. */
    pipelineId?: string;
    warehouseId?: string;
    genieSpaceId?: string;
    kaEndpointName?: string;
    lakebaseProjectId?: string;
    appUrl?: string;
    mlModelName?: string;
    pdfVolumePath?: string;
    data?: {
      catalog: string;
      schema: string;
      tables: {
        clientScorecard: string;
        findings: string;
        remediationPaths: string;
      };
    };
    branding: { appName: string };
    assistantScript?: Array<{
      label: string;
      prompt: string;
      triggerAfter?: string[];
    }>;
    assistantDemoRail?: boolean;
    assistantStarters?: { dm?: string[]; vp?: string[] };
  };
  getAgentExperimentId: () => string | null;
};

/** One workspace resource as exposed by /api/resources. */
type ResourceEntry = { id: string; url: string };

/** Compose a deep-link URL from the workspace host + resource id. Returns
 *  an empty string if either is missing so the client can render the tile
 *  inert without an extra null check. */
function composeUrl(host: string, path: string, id: string | undefined): string {
  if (!host || !id) return '';
  return `${host}${path}${id}`;
}

/** Build the full resources map, one entry per resource. Server-side
 *  composition keeps URL templates in ONE place and the client never has
 *  to know what host it's on. */
function buildResources(
  host: string,
  cfg: Deps['appConfig'],
): Record<string, ResourceEntry> {
  const catalog = cfg.data?.catalog ?? '';
  const schema = cfg.data?.schema ?? '';
  const catalogPath = catalog && schema ? `/explore/data/${catalog}/${schema}` : '';
  const modelPath = cfg.mlModelName ? `/explore/data/models/${cfg.mlModelName.replace(/\./g, '/')}` : '';
  // pdfVolumePath looks like `/Volumes/<catalog>/<schema>/<volume>` —
  // the workspace UI maps it to `/explore/data/volumes/<catalog>/<schema>/<volume>`.
  const volumeUiPath = cfg.pdfVolumePath
    ? cfg.pdfVolumePath.replace(/^\/Volumes\//, '/explore/data/volumes/')
    : '';

  return {
    dashboard: {
      id: cfg.dashboardId ?? '',
      url: composeUrl(host, '/dashboardsv3/', cfg.dashboardId),
    },
    genie: {
      id: cfg.genieSpaceId ?? '',
      url: composeUrl(host, '/genie/rooms/', cfg.genieSpaceId),
    },
    pipeline: {
      id: cfg.pipelineId ?? '',
      url: composeUrl(host, '/pipelines/', cfg.pipelineId),
    },
    // RT warehouse tile links to the workspace-wide SQL warehouses list,
    // not a single warehouse page — operators usually want to browse and
    // compare warehouses, not deep-link into one. The id is kept so other
    // consumers can grab it.
    warehouse: {
      id: cfg.warehouseId ?? '',
      url: host ? `${host}/compute/sql-warehouses` : '',
    },
    lakebase: {
      id: cfg.lakebaseProjectId ?? '',
      url: composeUrl(host, '/lakebase/projects/', cfg.lakebaseProjectId),
    },
    ka: {
      id: cfg.kaEndpointName ?? '',
      url: composeUrl(host, '/ml/endpoints/', cfg.kaEndpointName),
    },
    // AI Gateway is a workspace-wide page (no id) — same URL for every
    // demo in this workspace.
    gateway: {
      id: '',
      url: host ? `${host}/ml/ai-gateway` : '',
    },
    // Databricks One — the unified Genie + agent experience landing page.
    databricksOne: {
      id: '',
      url: host ? `${host}/one` : '',
    },
    // Agent Bricks — workspace-wide landing page. Used as the default for
    // the Agent Bricks tile on /platform.
    agentBricks: {
      id: '',
      url: host ? `${host}/ml/agents` : '',
    },
    catalog: { id: `${catalog}.${schema}`, url: host && catalogPath ? `${host}${catalogPath}` : '' },
    model: { id: cfg.mlModelName ?? '', url: host && modelPath ? `${host}${modelPath}` : '' },
    volume: { id: cfg.pdfVolumePath ?? '', url: host && volumeUiPath ? `${host}${volumeUiPath}` : '' },
    // App URL is on a different host (*.databricksapps.com), so we don't
    // compose — it's stored verbatim.
    app: { id: cfg.appUrl ?? '', url: cfg.appUrl ?? '' },
  };
}

/**
 * Bundle (DAB) deploys: the Genie space IDs only exist after the setup job
 * runs, so the job's export_resources task writes them to
 * `<catalog>.<schema>.app_settings(key, value)` instead of app env. When
 * GENIE_SPACE_ID env is empty, read it from there (found → cached by the
 * caller; missing → retried on the next request, at most once a minute).
 */
let lastGenieLookup = 0;
async function lookupGenieSpaceId(
  data: Deps['appConfig']['data'],
): Promise<string> {
  const wh = process.env.DATABRICKS_WAREHOUSE_ID;
  if (!wh || !data?.catalog || !data?.schema) return '';
  if (Date.now() - lastGenieLookup < 60_000) return '';
  lastGenieLookup = Date.now();
  try {
    const rows = await execSql<{ value: string }>(
      wh,
      `SELECT value FROM \`${data.catalog}\`.\`${data.schema}\`.app_settings WHERE key = 'genie_space_id'`,
    );
    return rows[0]?.value ?? '';
  } catch (e) {
    console.warn('[config] app_settings lookup failed', (e as Error).message);
    return '';
  }
}

export function registerConfigRoutes(app: Application, deps: Deps): void {
  // GET /api/config — branding, dashboard id, MLflow links, script chain.
  // The data-backend endpoint (MAS / Genie) lives server-side ONLY; the
  // client never needs to know the name. Don't expose credentials/connection
  // strings on this endpoint.
  app.get('/api/config', (_req, res) => {
    const { appConfig, getAgentExperimentId } = deps;
    res.json({
      mlflowExperimentId: appConfig.mlflowExperimentId ?? null,
      agentMlflowExperimentId: getAgentExperimentId(),
      dashboardId: appConfig.dashboardId,
      genieSpaceId: appConfig.genieSpaceId ?? '',
      branding: appConfig.branding,
      assistantScript: appConfig.assistantScript ?? [],
      assistantDemoRail: appConfig.assistantDemoRail ?? false,
      assistantStarters: appConfig.assistantStarters ?? null,
    });
  });

  // GET /api/me — who's viewing. Logic lives in lib/user.ts so it's
  // consistent with getCurrentUserEmail elsewhere.
  app.get('/api/me', (req, res) => {
    const info = getCurrentUserInfo(req);
    const ctx = getExecutionContext();
    const isUserContext = 'isUserContext' in ctx && ctx.isUserContext === true;
    res.json({ ...info, isUserContext });
  });

  // GET /api/resources — workspace resource ids + deep-link URLs.
  // Composed server-side from DATABRICKS_HOST + config/app.json. The
  // PlatformDiagram panel fetches this at mount and renders each tile as
  // a clickable link when the URL is non-empty.
  app.get('/api/resources', async (_req, res) => {
    const host = (process.env.DATABRICKS_HOST ?? '').replace(/\/+$/, '');
    if (!deps.appConfig.genieSpaceId) {
      const id = await lookupGenieSpaceId(deps.appConfig.data);
      if (id) deps.appConfig.genieSpaceId = id;
    }
    res.json(buildResources(host, deps.appConfig));
  });
}
