/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_DATABRICKS_WORKSPACE_URL?: string;
  readonly VITE_DATABRICKS_ORG_ID?: string;
  readonly VITE_TECHSTACK_JOB_ID?: string;
  readonly VITE_TECHSTACK_MAS_AGENT_ID?: string;
  readonly VITE_TECHSTACK_KA_AGENT_ID?: string;
  readonly VITE_TECHSTACK_EXPERIMENT_ID?: string;
  readonly VITE_TECHSTACK_GENIE_SPACE_ID?: string;
  readonly VITE_TECHSTACK_LINEAGE_CATALOG?: string;
  readonly VITE_TECHSTACK_LINEAGE_SCHEMA?: string;
  readonly VITE_TECHSTACK_LINEAGE_TABLE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
