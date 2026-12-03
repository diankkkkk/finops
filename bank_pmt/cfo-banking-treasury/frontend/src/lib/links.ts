// Workspace links used across the app. The defaults below are baked at build
// time and can be overridden per-deployment with Vite env vars (VITE_*),
// e.g. `VITE_WORKSPACE_URL=https://my-ws.cloud.databricks.com npm run build`.
const env = import.meta.env

/** Target workspace URL (override: VITE_WORKSPACE_URL). */
export const WORKSPACE_URL: string =
  env.VITE_WORKSPACE_URL ?? "https://fevm-fins-demo.cloud.databricks.com"

/** Numeric workspace id used in deep links (override: VITE_WORKSPACE_ID). */
export const WORKSPACE_ID: string = env.VITE_WORKSPACE_ID ?? "7474649573853836"

// Destination for the sidebar's Genie One link-out. Databricks One home for
// business users; no URL param exists for its Ask/Search toggle — users click
// Ask in the search bar there. (In-app Genie chat uses /api/genie/ask instead.)
export const GENIE_ONE_URL: string =
  env.VITE_GENIE_ONE_URL ?? `${WORKSPACE_URL}/one?o=${WORKSPACE_ID}`
