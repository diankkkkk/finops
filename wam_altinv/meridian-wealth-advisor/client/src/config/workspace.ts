// Workspace deep-link configuration for the Tech Stack page.
//
// Every value is env-overridable at build time via Vite `import.meta.env`
// (VITE_* vars — see .env.example). No real workspace URL or resource ID is
// baked into source; unset values simply produce inert (`#`) links.

const trimSlash = (s: string) => s.replace(/\/+$/, '');

const WORKSPACE_URL = trimSlash(import.meta.env.VITE_DATABRICKS_WORKSPACE_URL ?? '');
const ORG_ID = import.meta.env.VITE_DATABRICKS_ORG_ID ?? '';

const ids = {
  jobId: import.meta.env.VITE_TECHSTACK_JOB_ID ?? '',
  masAgentId: import.meta.env.VITE_TECHSTACK_MAS_AGENT_ID ?? '',
  kaAgentId: import.meta.env.VITE_TECHSTACK_KA_AGENT_ID ?? '',
  experimentId: import.meta.env.VITE_TECHSTACK_EXPERIMENT_ID ?? '',
  genieSpaceId: import.meta.env.VITE_TECHSTACK_GENIE_SPACE_ID ?? '',
  lineageCatalog: import.meta.env.VITE_TECHSTACK_LINEAGE_CATALOG ?? 'demo',
  lineageSchema: import.meta.env.VITE_TECHSTACK_LINEAGE_SCHEMA ?? 'awm',
  lineageTable: import.meta.env.VITE_TECHSTACK_LINEAGE_TABLE ?? 'gold_app_households',
};

/** Build an absolute workspace URL, or `#` when the workspace URL is not set. */
function wlink(path: string): string {
  if (!WORKSPACE_URL) return '#';
  if (!ORG_ID) return `${WORKSPACE_URL}${path}`;
  const sep = path.includes('?') ? '&' : '?';
  return `${WORKSPACE_URL}${path}${sep}o=${ORG_ID}`;
}

/** Short host label for the footer, e.g. "your-workspace". */
export const workspaceLabel = WORKSPACE_URL
  ? WORKSPACE_URL.replace(/^https?:\/\//, '').split('.')[0]
  : 'your Databricks workspace';

export const techStackLinks = {
  jobRuns: wlink(`/jobs/${ids.jobId}/runs`),
  supervisor: wlink(`/ml/bricks/sa/build/${ids.masAgentId}`),
  knowledgeAssistant: wlink(`/ml/bricks/ka/configure/${ids.kaAgentId}`),
  traces: wlink(`/ml/experiments/${ids.experimentId}/overview/usage`),
  genie: wlink(`/genie/rooms/${ids.genieSpaceId}`),
  lineage: wlink(`/explore/data/${ids.lineageCatalog}/${ids.lineageSchema}/${ids.lineageTable}?activeTab=lineage`),
};
