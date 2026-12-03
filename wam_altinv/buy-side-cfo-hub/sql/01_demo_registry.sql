-- =====================================================================================
-- Buy-Side CFO Demo Hub — the governed demo registry. This one table is the source of truth
-- for the hub's cards: which demos exist, their live app URLs, status, and the Databricks
-- products each showcases. Adding or retiring a demo is a row change here — no code change.
-- Idempotent: CREATE OR REPLACE. Replace {{CATALOG}}/{{SCHEMA}}.
--
-- App URLs are Databricks App URLs in the fins-demo workspace. They follow the pattern
-- https://<app-name>-<workspace-id>.aws.databricksapps.com. The workspace id below is a
-- placeholder token ({{WORKSPACE_ID}}) that setup substitutes, so no id is hardcoded in source.
-- =====================================================================================
USE CATALOG {{CATALOG}};
USE SCHEMA {{SCHEMA}};

CREATE OR REPLACE TABLE demo_registry (
  card_no     INT      COMMENT 'Display order / module number',
  slug        STRING   COMMENT 'Demo slug (matches its fins-demo folder / app name)',
  title       STRING   COMMENT 'Card title',
  persona     STRING   COMMENT 'Primary persona / operating user',
  tagline     STRING   COMMENT 'One-line hook',
  description STRING   COMMENT 'Card body copy',
  app_url     STRING   COMMENT 'Live Databricks App URL (blank = coming soon)',
  status      STRING   COMMENT 'live | coming_soon',
  powered_by  STRING   COMMENT 'Comma-separated Databricks products this demo showcases'
) COMMENT 'Registry of the Buy-Side Office of the CFO demo suite — drives the hub landing cards.';

INSERT INTO demo_registry VALUES
  (1, 'cap-markets-buy-side-fund-ops',
      'Fund Operations',
      'Fund Operations · COO',
      'NAV, reconciliation & performance attribution',
      'Real-time NAV, multi-custodian reconciliation, and performance attribution on one governed dataset — breaks detected automatically and every number traceable to its source.',
      'https://cap-markets-buy-side-fund-ops-{{WORKSPACE_ID}}.aws.databricksapps.com',
      'live',
      'Unity Catalog,Delta Lake,Lakeflow,AI/BI'),
  (2, 'cap-markets-lp-reporting',
      'LP / Investor Reporting',
      'Investor Relations · Fund Reporting',
      'Governed, multi-agent LP investor letters',
      'Bespoke, compliant LP letters generated from the same governed data that produced the NAV — with full chain of custody from source to delivered document, and no separate reconciliation.',
      'https://cap-markets-lp-reporting-{{WORKSPACE_ID}}.aws.databricksapps.com',
      'live',
      'Delta Sharing,Unity Catalog,Agent Bricks,Genie'),
  (3, 'meridian-fpa-buy-side',
      'FP&A & Forecasting',
      'FP&A · Finance',
      'Explain every variance, forecast, and decide',
      'Governed assumptions, live actuals, strategy-level unit economics, and AI-driven forecasting and scenarios — variance to action in minutes, not a multi-week close.',
      'https://meridian-fpa-buy-side-{{WORKSPACE_ID}}.aws.databricksapps.com',
      'live',
      'AI/BI,Genie,Delta Lake,Model Serving');
