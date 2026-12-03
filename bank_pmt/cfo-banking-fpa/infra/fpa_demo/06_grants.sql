-- Example grants — edit principals for your workspace / service principal app identity

-- GRANT USE CATALOG ON CATALOG fpa_demo_v2 TO `account users`;
-- GRANT USE SCHEMA ON SCHEMA fpa_demo_v2.gold TO `account users`;
-- GRANT SELECT ON SCHEMA fpa_demo_v2.gold TO `account users`;
-- GRANT SELECT ON SCHEMA fpa_demo_v2.silver TO `account users`;
-- GRANT SELECT ON SCHEMA fpa_demo_v2.bronze TO `account users`;

-- For the Databricks App service principal writing assumptions + audit log:
-- GRANT MODIFY ON TABLE fpa_demo_v2.gold.assumption_register TO `<app_sp_principal>`;
-- GRANT MODIFY ON TABLE fpa_demo_v2.gold.app_interaction_log TO `<app_sp_principal>`;
