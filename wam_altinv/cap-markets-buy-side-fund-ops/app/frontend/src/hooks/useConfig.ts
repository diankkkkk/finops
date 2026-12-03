/**
 * Fetches workspace config from the backend /api/config endpoint.
 * Cached globally so it's only fetched once per page load.
 */

let _cached: WorkspaceConfig | null = null;
let _promise: Promise<WorkspaceConfig> | null = null;

export interface WorkspaceConfig {
  workspaceUrl: string;
  workspaceId: string;
  dashboardId: string;
  genieSpaceId: string;
  catalog: string;
  schema: string;
}

export async function fetchConfig(): Promise<WorkspaceConfig> {
  if (_cached) return _cached;
  if (_promise) return _promise;
  _promise = fetch('/api/config').then(r => r.json()).then(data => {
    _cached = data;
    return data;
  });
  return _promise;
}

export function getCachedConfig(): WorkspaceConfig | null {
  return _cached;
}

/**
 * Build the Databricks One Genie URL from config.
 */
export function buildGenieUrl(config: WorkspaceConfig): string {
  return `${config.workspaceUrl}/genie/rooms/${config.genieSpaceId}?isDbOne=true&utm_source=databricks-one&o=${config.workspaceId}`;
}

/**
 * Build the Databricks One Dashboard URL from config.
 */
export function buildDashboardUrl(config: WorkspaceConfig): string {
  return `${config.workspaceUrl}/dashboardsv3/${config.dashboardId}/published?isDbOne=true&utm_source=databricks-one&o=${config.workspaceId}`;
}
