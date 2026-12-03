// Shared Genie / workspace constants — used by the in-app Genie chat docks
// and the architecture page. In Live UC mode, the in-app simulated chats
// hand off to these URLs so users land in the real Databricks workspace.
//
// Host + Genie space are read from Vite build-time env vars so the demo is
// portable across workspaces; the defaults below just keep the reference
// deployment working out of the box. Override at build time with, e.g.:
//   VITE_DATABRICKS_HOST=<your-workspace>.cloud.databricks.com
//   VITE_GENIE_SPACE_ID=<your-genie-space-id>

// Normalize a workspace host: strip trailing slash, prepend https:// if the
// value is scheme-less (mirrors the backend asset_catalog._host() helper).
function normalizeHost(h: string): string {
  const trimmed = h.replace(/\/$/, "");
  if (!trimmed) return "";
  return /^https?:\/\//.test(trimmed) ? trimmed : `https://${trimmed}`;
}

export const WORKSPACE_HOST = normalizeHost(
  import.meta.env.VITE_DATABRICKS_HOST ||
    "fe-vm-naeem-serverless-demo.cloud.databricks.com",
);
export const GENIE_SPACE_ID =
  import.meta.env.VITE_GENIE_SPACE_ID || "01f1573283da16c6a645a068cdf8e2dc";
export const GENIE_SPACE_NAME = "Banking FP&A v2";
export const GENIE_SPACE_URL = `${WORKSPACE_HOST}/genie/rooms/${GENIE_SPACE_ID}`;
