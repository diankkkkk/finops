# Manual Deploy — components not covered by the Asset Bundle

The Databricks App in this repo deploys via the Databricks Asset Bundle
(`databricks.yml`): `databricks bundle deploy -t dev`. The app **references** the
resources below by name/ID (wired through the `${var.*}` bundle variables and the
app's `resources` block), but these components are **created out-of-band** — they
either aren't DAB-deployable today or live in a separate data/AI pipeline outside
this application repo.

Provision them first, then set the matching bundle variables (see
`databricks.yml` → `variables`) for your target before `bundle deploy`.

> Use generic / synthetic entities only — no real customer names, logos, or PII.
> Keep secrets in Databricks secret scopes and data in Unity Catalog.

---

## 1. Genie Space — natural-language SQL

- **Bundle variables:** `genie_space_id`, `genie_space_name`
- **Why manual:** Genie spaces are not a DAB resource type. Create in the UI
  (Genie → New space) over the `ahtsa.awm` schema, then copy the space ID from
  the URL.
- App binding: `resources.apps.app.resources[genie-space]`.

## 2. Mosaic AI Supervisor Agent (MAS) — serving endpoint

- **Bundle variable:** `serving_endpoint_name` (consumed by the app as
  `MAS_ENDPOINT_NAME`; see `server/routes/portfolio-chat.ts`)
- **Why manual:** Agent Bricks Supervisor Agents and their serving endpoints are
  created through Agent Bricks, not DABs. Build the supervisor + its sub-agents,
  deploy the serving endpoint, then set `serving_endpoint_name` to the endpoint
  name (e.g. `mas-xxxxxxxx-endpoint`).
- App binding: `resources.apps.app.resources[serving-endpoint]` (permission
  `CAN_QUERY`).

## 3. Knowledge Assistant (KA) sub-agent + Vector Search

- **Why manual:** Knowledge Assistant agents and Vector Search indexes are not
  DAB-deployable. The KA is a sub-agent of the MAS above; it reads three Vector
  Search indexes in `ahtsa.awm`:
  `vs_signals`, `vs_sec_filings`, `vs_earnings_transcripts`.
- Create the Vector Search endpoint + indexes, then attach them as KA sources.
  No direct app binding — reached transitively via the MAS endpoint.

## 4. Data pipeline & Unity Catalog tables (`ahtsa.awm`)

- **Bundle variables:** `sql_warehouse_id`, `files_id` / `files_path`
- **Why manual:** The bronze/silver/gold tables, the `gold_app_*` serving tables,
  the SEC-filing pipeline, and the daily/monthly refresh jobs live in a separate
  data-engineering project (notebooks + Lakeflow jobs), not in this app repo. If
  you later fold that pipeline into a bundle, add its jobs/pipelines here via
  `include:` — this app only needs a warehouse pointed at the finished schema.
- Point the app's `sql-warehouse` resource at a serverless SQL Warehouse that can
  read `ahtsa.awm`.

## 5. Lakebase (Postgres) instance

- **Bundle variables:** `postgres_branch`, `postgres_database`
- **Why manual:** The Lakebase project/branch/database are provisioned
  separately. Obtain the full resource names:
  - `databricks postgres list-branches projects/{project-id}` → `.name`
  - `databricks postgres list-databases {branch-name}` → `.name`
- App binding: `resources.apps.app.resources[postgres]` (permission
  `CAN_CONNECT_AND_CREATE`). The app creates its own audit tables on startup.

## 6. Lakeview (AI/BI) dashboard — optional

- **Why listed:** The demo's Lakeview dashboard is an existing workspace asset
  referenced by ID. Lakeview dashboards *are* DAB-deployable
  (`resources.dashboards`) — if you want it managed by this bundle, export the
  dashboard JSON into the repo and add a `dashboards` resource. Until then it is
  deployed/maintained manually.

---

### Deploy order

1. Provision items 1–5 above (and optionally 6) in the target workspace.
2. Set the target's bundle variables in `databricks.yml` (or via `--var` /
   `DATABRICKS_BUNDLE_VAR_*`) and the host (`DATABRICKS_HOST` or `-p <profile>`).
3. `databricks bundle validate -t dev`
4. `databricks bundle deploy -t dev`
5. `databricks bundle run app -t dev`
