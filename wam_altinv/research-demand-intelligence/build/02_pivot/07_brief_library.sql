-- Brief Studio persistence: a UC Volume for generated briefs + a metadata table
-- for listing. Briefs are written as markdown files to the volume (governed
-- artifact) and indexed in brief_library. App SP gets read/write.

CREATE VOLUME IF NOT EXISTS ${catalog}.${schema}.briefs
  COMMENT 'Generated market & demand briefs (markdown), governed in Unity Catalog';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.brief_library (
  brief_id    STRING NOT NULL COMMENT 'Unique brief id',
  title       STRING COMMENT 'Brief title',
  model       STRING COMMENT 'Serving endpoint that generated it',
  context     STRING COMMENT 'User-provided additional context / focus',
  scope       STRING COMMENT 'Scope (asset classes / segment / free text)',
  body        STRING COMMENT 'Brief body (markdown)',
  volume_path STRING COMMENT 'Path to the saved .md in the briefs volume',
  created_ts  TIMESTAMP COMMENT 'Generation time',
  created_by  STRING COMMENT 'Requesting user / app'
) USING DELTA
COMMENT 'Index of generated briefs saved to the briefs volume.';

-- App service principal needs to list/read/write briefs.
GRANT READ VOLUME ON VOLUME ${catalog}.${schema}.briefs
  TO `${app_sp}`;
GRANT WRITE VOLUME ON VOLUME ${catalog}.${schema}.briefs
  TO `${app_sp}`;
GRANT SELECT, MODIFY ON TABLE ${catalog}.${schema}.brief_library
  TO `${app_sp}`;
