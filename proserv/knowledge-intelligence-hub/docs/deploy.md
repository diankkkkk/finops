# Deploy from scratch

Back to [README](../README.md). Teardown: [`teardown.sh`](../README.md#teardown).

## Prerequisites

- **Workspace** with Unity Catalog, serverless compute, a serverless (or Pro)
  SQL warehouse, and these features enabled: Databricks Apps, Lakebase,
  Vector Search, Model Serving (foundation models), AI Functions and Genie.
- **Permissions** to create a schema and volumes in a catalog, create
  serving / Vector Search endpoints, a Lakebase project, a Genie space and an
  app.
- **Local tools:** Databricks CLI v1.0+ authenticated to the workspace
  (`databricks auth login --host <workspace-url> -p <profile>`), Node 20+,
  Python 3.11+ with `databricks-connect pandas numpy faker reportlab pillow`,
  and `psql`.

## Workspace values

The demo ships configured for one workspace (catalog.schema
`proserv.knowledge_intelligence_hub`). To use
another, change the values listed in
[reference.md → Workspace values](reference.md#workspace-values). Below,
`<catalog>.<schema>` means those values and `-p <profile>` is your CLI profile.

## Steps

```bash
# 1. Synthetic data → schema, raw_data volume, source Parquet (Databricks Connect)
DATABRICKS_CONFIG_PROFILE=<profile> python3 data_generation/generate_data.py

# 2. Preview images used by Sanitize / Discover viewers
databricks fs cp -r data_generation/previews  dbfs:/Volumes/<catalog>/<schema>/raw_data/previews  -p <profile>
databricks fs cp -r data_generation/templates dbfs:/Volumes/<catalog>/<schema>/raw_data/templates -p <profile>
DATABRICKS_CONFIG_PROFILE=<profile> python3 data_generation/generate_engagement_pages.py

# 3. Meridian document corpus (255 synthetic PDFs + manifest + index rows)
databricks volumes create <catalog> <schema> meridian MANAGED -p <profile>
databricks fs cp -r data_generation/meridian dbfs:/Volumes/<catalog>/<schema>/meridian -p <profile>

# 4. Lakebase project + database for app state
app/scripts/lakebase_setup_db.sh --db-name knowledge_intelligence_hub --project-id knowledge-intelligence-hub

# 5. Build the app and deploy the bundle (app, pipeline, jobs)
(cd app && npm install && npm run build:source)
databricks bundle deploy -t dev -p <profile>
```

6. **Point the bundle at the new app.** Get the app's service principal with
   `databricks apps get <app_name> -p <profile>` (`service_principal_client_id`)
   and set it as `app_service_principal` in `databricks.yml`.

7. **Document tables.** On the SQL warehouse, run
   `src/deploy/build_meridian_documents.sql` (full text + AI summaries, read
   by Genie) and `src/deploy/build_kb_chunks.sql` (source of the assistant's
   index).

```bash
# 8. Setup job: pipeline, metric view, triage model + endpoint, Genie space,
#    Vector Search endpoint + Discover index
databricks bundle run firm_knowledge_setup -t dev -p <profile>
```

   Then create the assistant's index on the same Vector Search endpoint:

   ```bash
   databricks vector-search-indexes create-index -p <profile> --json '{
     "name": "<catalog>.<schema>.kb_index", "endpoint_name": "kih-vs",
     "primary_key": "id", "index_type": "DELTA_SYNC",
     "delta_sync_index_spec": {"source_table": "<catalog>.<schema>.kb_chunks",
       "pipeline_type": "TRIGGERED",
       "embedding_source_columns": [{"name": "content",
         "embedding_model_endpoint_name": "databricks-gte-large-en"}]}}'
   ```

9. **Wire the new IDs.** Put the Genie space ID printed by the setup job into
   `genie_space_id` (`databricks.yml`) and `genieSpaceId`
   (`app/config/app.json`).

10. **Grant the app service principal** `USE CATALOG`, `USE SCHEMA`, `SELECT`
    and `MODIFY` on the schema, `READ VOLUME` on `raw_data` and `meridian`,
    and `CAN RUN` on the Genie space. (The setup job already grants
    `CAN QUERY` on the triage endpoint.)

```bash
# 11. Lakebase permissions for the app, then redeploy and start it
app/scripts/lakebase_grant_app_credential.sh --app-name knowledge-intelligence-hub \
  --project-id knowledge-intelligence-hub --db-name knowledge_intelligence_hub
databricks bundle deploy -t dev -p <profile>
databricks bundle run firm_knowledge_app -t dev -p <profile>

# 12. Give users access
databricks api patch /api/2.0/permissions/apps/knowledge-intelligence-hub -p <profile> \
  --json '{"access_control_list":[{"user_name":"<email>","permission_level":"CAN_USE"}]}'
```

On first boot the app migrates and seeds Lakebase and tags documents with AI.
Open its URL (`databricks apps get <app_name>`): Sanitize lists the queue.

To update a running deployment or tear it down, see the
[README](../README.md#update-and-teardown). Every step above is idempotent.
