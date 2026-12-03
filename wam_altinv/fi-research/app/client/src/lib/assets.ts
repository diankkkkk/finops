// Live Databricks asset registry — mirrors repo-root ASSETS.md.
// Used by the per-screen ArchitectureBar to deep-link to the real assets that
// back each screen ("it's real, not a mock").

// Workspace host + org id back the per-screen deep links. They can be injected
// at build time via VITE_WORKSPACE_HOST / VITE_DATABRICKS_ORG_ID (see
// .env.example); when unset they fall back to the deployed demo workspace so the
// links work out of the box (the client is rebuilt on-platform, where .env is
// not present). Override the env vars to point at a different workspace.
export const WORKSPACE_HOST =
  import.meta.env.VITE_WORKSPACE_HOST ?? 'https://fevm-state-street-demo.cloud.databricks.com';
export const ORG_ID = import.meta.env.VITE_DATABRICKS_ORG_ID ?? '';
// The champion-model training notebook ("under the hood it's your own Python").
// Override VITE_CHAMPION_NOTEBOOK_URL to point elsewhere; otherwise it opens the
// real notebook object by id in the deploy workspace.
export const CHAMPION_NOTEBOOK_URL = import.meta.env.VITE_CHAMPION_NOTEBOOK_URL ?? '';

export const ASSETS = {
  warehouseId: '747ac11320499d14',
  genieSpaceId: '01f15fb7655a1699b6e2350fdb5f4f07',
  kaEndpoint: 'ka-7b4bb194-endpoint',
  masEndpoint: 'mas-188bcafe-endpoint',
  dashboardId: '01f15fbda78819d9a3b72b809bd1803f',
  mlflowExperimentId: '4330284198004323',
  championNotebookId: '4330284198004321', // /Workspace/.../fi_demo/s3_mlflow_altsig
  ucModel: 'state_street_demo_catalog.fi_demo.fi_altsig_factor_model',
  volume: 'state_street_demo_catalog.fi_demo.filings',
} as const;

const o = `?o=${ORG_ID}`;

export const ASSET_LINKS = {
  genie: `${WORKSPACE_HOST}/genie/rooms/${ASSETS.genieSpaceId}${o}`,
  ka: `${WORKSPACE_HOST}/ml/endpoints/${ASSETS.kaEndpoint}`,
  mas: `${WORKSPACE_HOST}/ml/endpoints/${ASSETS.masEndpoint}`,
  dashboard: `${WORKSPACE_HOST}/sql/dashboardsv3/${ASSETS.dashboardId}`,
  mlflowExperiment: `${WORKSPACE_HOST}/ml/experiments/${ASSETS.mlflowExperimentId}`,
  ucModel: `${WORKSPACE_HOST}/explore/data/models/state_street_demo_catalog/fi_demo/fi_altsig_factor_model`,
  championNotebook: CHAMPION_NOTEBOOK_URL || `${WORKSPACE_HOST}/editor/notebooks/${ASSETS.championNotebookId}`,
  warehouse: `${WORKSPACE_HOST}/sql/warehouses/${ASSETS.warehouseId}`,
  volume: `${WORKSPACE_HOST}/explore/data/volumes/state_street_demo_catalog/fi_demo/filings`,
  schema: `${WORKSPACE_HOST}/explore/data/state_street_demo_catalog/fi_demo`,
} as const;
