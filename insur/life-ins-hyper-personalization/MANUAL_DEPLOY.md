# Manual deployment steps

Most of this demo deploys via the Databricks Asset Bundle (`databricks.yml`): the
pipeline job and the Streamlit app. A few components can't be deployed by a bundle and
must be set up manually.

## 1. Data + models (via bundle job or setup notebook)

Deploy and run the bundle, or run `setup/setup.py` interactively:

```bash
databricks bundle deploy -t dev --var host=<workspace-url>
databricks bundle run life_ins_pipeline -t dev
```

This builds the `${catalog}.${schema}` tables the app and dashboard read from.

## 2. Genie space (manual)

The app's "Data Assistant" tab embeds a Genie space. Genie spaces are not
DAB-deployable.

1. In the workspace, create a Genie space over the demo schema's tables
   (`customers_silver`, `policies_silver`, `customer_segments_hdbscan`, etc.).
2. Copy its space ID.
3. Set `DATABRICKS_GENIE_SPACE_ID` on the app (env var), or the `genie_space_id`
   bundle variable.

## 3. AI/BI dashboard (manual import)

`dashboard/Intelligent Personalization for Insurance.lvdash.json` is an AI/BI
(Lakeview) dashboard. Import it and bind it to a warehouse:

1. In the workspace: **Dashboards → Create → Import**, select the `.lvdash.json`.
2. Bind it to a SQL Warehouse.
3. Copy the published dashboard ID and set `DATABRICKS_DASHBOARD_ID` (and
   `DATABRICKS_WORKSPACE_ID`) on the app so it embeds correctly.

## 4. App environment variables

Set on the deployed app (see `life-demo/app.yaml`):

| Env var | Value |
|---------|-------|
| `DATABRICKS_WAREHOUSE_ID` | your SQL Warehouse ID |
| `DATABRICKS_GENIE_SPACE_ID` | Genie space from step 2 |
| `DATABRICKS_DASHBOARD_ID` | dashboard from step 3 |
| `DATABRICKS_WORKSPACE_ID` | numeric workspace ID (`o=`) |

## Teardown

Run `setup/teardown.py` to drop the demo schema and all its tables. Delete the Genie
space, imported dashboard, and (via `databricks bundle destroy`) the job and app.
