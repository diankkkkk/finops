/// <reference types="vite/client" />
declare const __APP_NAME__: string;

interface ImportMetaEnv {
  /** Workspace host for deep-links, e.g. https://<workspace>.cloud.databricks.com */
  readonly VITE_DATABRICKS_HOST?: string;
  /** Genie space id backing the in-app "Ask FP&A" handoff. */
  readonly VITE_GENIE_SPACE_ID?: string;
  /** Unity Catalog name the app reads (mirrors backend FPA_BANK_DEMO_UC_CATALOG). */
  readonly VITE_UC_CATALOG?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
