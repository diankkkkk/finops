-- Grant the Research Workspace app service principal read access to the UDP layer.
-- Required: the deployed app runs as this SP and queries ${schema} for the
-- Demand Intelligence + Opportunities surfaces and the demand Genie space.
-- (${schema}/silver/bronze were granted at app creation; ${schema} is newer.)

GRANT USE SCHEMA ON SCHEMA ${catalog}.${schema}
  TO `${app_sp}`;
GRANT SELECT ON SCHEMA ${catalog}.${schema}
  TO `${app_sp}`;
