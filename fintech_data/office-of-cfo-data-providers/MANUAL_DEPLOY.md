# Manual Deploy Steps

Almost everything ships in the Databricks Asset Bundle (`databricks.yml` + `resources/*.yml`):
the data-setup **job** (all notebooks: catalog/schema setup, synthetic-data generation, connector
conform steps, the DLT pipeline, ML training, metric views, Lakebase setup + serving sync, and the
app-SP grants), the DLT **pipeline**, the **3 Genie spaces** (as `genie_space` resources), and the
**app**. Deploy with:

```bash
databricks bundle deploy --profile <your-workspace-profile>
databricks bundle run beacon_cfo_pulse_app --profile <your-workspace-profile>   # deploy the app first (creates its SP)
databricks bundle run beacon_data_setup   --profile <your-workspace-profile>    # then build data + grant the app SP
```

> **Order matters.** Deploy the app **before** running `beacon_data_setup`. The job's
> `grant_app_sp` task grants the app's service principal both UC table access *and* a Lakebase
> Postgres role, so the app (and its SP) must already exist when the job runs.

## Requirements

- **Databricks CLI >= 1.3.0.** The bundle uses the `genie_space` resource type and the **direct
  deployment engine** (`bundle.engine: direct` in `databricks.yml`), both of which require CLI 1.3.0+.
  If migrating an existing terraform-state deployment, run `databricks bundle deployment migrate`
  once, verify with `databricks bundle plan` (expect no changes to existing resources), then deploy.

The item below is the one true prerequisite the bundle does **not** provision.

---

## 1. Lakebase Autoscaling project (prerequisite)

- **What:** the `beacon-cfo-pulse-db` Lakebase **Autoscaling** project (a.k.a. Database Project) that
  the app and the `setup_lakebase` / `sync_lakebase_serving` / `grant_app_sp` tasks connect to.
- **Why manual:** the bundle references the project by name (`${var.lakebase_instance_name}`) but does
  not provision it. (The bundle *can* now express `postgres_projects` as a resource on CLI 1.3.0+, so
  this could be folded into the bundle in future; today it is created out-of-band.)
- **This is Lakebase _Autoscaling_, not Provisioned.** Use the `w.postgres` SDK module /
  `databricks postgres` CLI — not `w.database` / `databricks database` (that is the older Provisioned
  service and will return "Resource not found" against an Autoscaling project). All notebooks and the
  app connect via the endpoint `projects/<name>/branches/production/endpoints/primary`.
- **How:**
  ```bash
  databricks postgres create-project --project-id beacon-cfo-pulse-db \
    --json '{"spec": {"display_name": "beacon-cfo-pulse-db", "pg_version": "17"}}' \
    --profile <your-workspace-profile>
  ```
  This auto-creates the `production` branch, a `primary` compute endpoint, and the
  `databricks_postgres` database. Set `lakebase_instance_name` in `databricks.yml` if you use a
  different name. The `06_setup_lakebase.py` task then creates the `beacon_cfo` schema and seeds
  `pricing_approval_workflow`; `07_grant_app_sp.py` creates a `SERVICE_PRINCIPAL` Postgres role for
  the app SP and grants it privileges on `beacon_cfo` (so the app can read/write the approval workflow).

> **Databricks Apps cannot bind a Lakebase Autoscaling project as a `postgres` app resource** (that
> integration is Provisioned-only today). The app therefore connects manually via OAuth
> (`w.postgres.generate_database_credential`) — see `app/app.py`. There is intentionally **no**
> `postgres` block in `resources/app.yml`.

## 2. Genie spaces — now deployed by the bundle

The three Genie spaces (Product P&L, Usage & Revenue Leakage, Renewal Strategy) are now **DABs
resources** (`resources/genie_*.genie_space.yml`, backed by `src/*.geniespace.json`) and deploy with
the bundle. The app references them via `${resources.genie_spaces.<key>.id}` — no manual space
creation or ID copying required.

To edit a space in the UI and sync the change back to code:

```bash
databricks bundle generate genie-space --resource genie_product_pl --force \
  --profile <your-workspace-profile>
```

The spaces attach to the curated gold views created by `05_create_genie_metric_views.py`:
`genie_product_pl`, `genie_usage_revenue`, `genie_renewal_strategy`.

## 3. AI/BI (Lakeview) dashboard — if used

- **What:** an optional Lakeview dashboard.
- **Why manual:** created/edited in the workspace UI. If added, express it as a `dashboards` bundle
  resource or reference its ID from the app.

---

> Vector Search and AgentBricks / Knowledge Assistants are **not** used by this demo, so there's nothing
> to deploy for them. If added later, document them here too.
