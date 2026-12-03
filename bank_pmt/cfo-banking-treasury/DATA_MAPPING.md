# Data mapping

Catalog: **treasury_catalog**. Tables by schema (used in config and backend_real).

## Current settings

| Setting | Value | Env override |
|--------|--------|--------------|
| Warehouse ID | Injected from SQL warehouse app resource (`valueFrom: sql-warehouse`) or env `DATABRICKS_WAREHOUSE_ID` (local default in `config.py`) | `DATABRICKS_WAREHOUSE_ID` |
| Catalog | `treasury_catalog` | `DATABRICKS_CATALOG` |
| Bronze schema | `treasury_bronze` | `DATABRICKS_SCHEMA_BRONZE` |
| Silver schema | `treasury_silver` | `DATABRICKS_SCHEMA_SILVER` |
| Gold schema | `treasury_gold` | `DATABRICKS_SCHEMA_GOLD` |

## Tables (schema → table name)

| Schema | Table |
|--------|--------|
| **treasury_bronze** | fed_account_eod_raw |
| treasury_bronze | bank_account_eod_raw |
| treasury_bronze | deposit_subledger_raw |
| treasury_bronze | securities_positions_raw |
| treasury_bronze | funding_lines_raw |
| **treasury_silver** | fact_account_balance |
| treasury_silver | fact_deposit_balance |
| treasury_silver | fact_securities_position |
| treasury_silver | fact_funding_position |
| **treasury_gold** | exec_fed_position_kpis |
| treasury_gold | exec_cash_position_kpis |
| treasury_gold | exec_reg_headroom_kpis |
| treasury_gold | exec_deposit_stability_kpis |
| treasury_gold | alerts_events |

Full name format: `treasury_catalog.{schema}.{table}` (e.g. `treasury_catalog.treasury_gold.exec_fed_position_kpis`). The dashboard currently reads from **gold** (exec tiles, alerts) and can be extended to use **silver** or **bronze** for detail views.

## Backend: UC vs manual data (backend_real.py)

| Source | What |
|--------|------|
| **Unity Catalog (gold)** | **exec_fed_position_kpis** → Fed balance. **exec_cash_position_kpis** → total cash, fed/operating/correspondent/sweep. **exec_reg_headroom_kpis** → LCR %, NSFR %, LCR headroom, total HQLA, net cash outflow. **exec_deposit_stability_kpis** → uninsured %, cost of funds, total deposits. **alerts_events** → alert rows (severity, message). Plus **alert_rules** (KPI Catalog) using the gold metrics above. |
| **Manual / hardcoded** | Timestamp (server time). Fed tile: change text, chart labels/actual/forecast, daylight OD cap, status. Cash: change text. Regulatory: ILST days. Deposits: change text, chart labels/values (first 4), retail/wholesale. Alerts tile: the 4 summary rows (Fed Position, Uninsured Spike, etc.). **Balance sheet tab** (all cards/charts). **Loans & securities tab** (all). **Funding & capacity tab** (all). |

Silver/bronze tables are not queried yet; balance sheet, loans, and funding payloads are static. See the module docstring at the top of **backend_real.py** for the full list.

## App resources (SQL warehouse and Genie space)

When deploying as a Databricks App, you can attach a **SQL warehouse** and a **Genie space** as app resources. Databricks exposes their IDs via environment variables; in `app.yaml` you reference them with `valueFrom` (see [Access environment variables from resources](https://docs.databricks.com/en/dev-tools/databricks-apps/configure-app.html#environment-variables-from-resources)). Adding a SQL warehouse resource (default key `sql-warehouse`) lets the app use that warehouse for dashboard and Genie without hardcoding the warehouse ID.

### Genie space (Treasury Assistant)

Add the Genie space as an **app resource** so the app gets the space ID and **Can run** permission: [Add a Genie space resource to a Databricks app](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/genie). In **Configure** → **App resources** → **+ Add resource** → **Genie space**, select your treasury Genie space and set permission to **Can run**. The default resource key is `genie-space`; `app.yaml` sets `GENIE_SPACE_ID` via `valueFrom: genie-space`. The app's service principal also needs **USE CATALOG**, **USE SCHEMA**, and **SELECT** on the Unity Catalog objects used by the Genie space.

### User authorization: scopes and best practices (Unity Catalog access)

To have the app access Unity Catalog tables **as the logged-in user** (dashboard and Treasury Assistant), enable **User authorization** and add the right scopes. See [Configure authorization in a Databricks app](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/auth) (Flask and best practices).

**Required user-authorization scopes**

- **`sql`** – Query SQL warehouses and run queries (dashboard and Genie).
- **`dashboards.genie`** – Use Genie (Treasury Assistant). **Required for the Treasury Assistant.** If this scope is missing, the Genie API returns **403 Forbidden / Invalid scope**.

Add these in the app’s **Configure** step → **User authorization** → **+ Add scope**. After adding or changing scopes, **restart the app**; users may need to re-consent when they next open it. Without these scopes, the app cannot use the user’s token to query tables or call Genie.

**Best practices applied in this app**

- **Never log, print, or persist the user token** (`X-Forwarded-Access-Token`). The app reads it only to create per-request clients and does not store or log it.
- **Structured audit-style logs** for Genie: we log outcome (success/failed), `space_id`, and status only—no token, no question text.
- **User token used for data** when present: `/api/dashboard` and `/api/genie/ask` both use the forwarded user token when available, so dashboard and Genie run with the user’s Unity Catalog permissions (row-level security, column masks, etc.).
- **Minimum scopes**: Request only `sql` and `dashboards.genie` (and any defaults required by the platform).

Ensure **DATABRICKS_HOST** is set in the app environment when using user token (the platform often sets it for deployed apps).

**If you see 403 Forbidden / Invalid scope:** Add the **dashboards.genie** scope (Configure → User authorization → + Add scope), save, then **restart the app**. Users may need to accept the new scope when they next open the app.

**If you see "Provided OAuth token does not have required scopes":** The forwarded user token is missing scopes. Add **sql** and **dashboards.genie** in Configure → User authorization → + Add scope, save, **restart the app**, and have users **sign out and back in** (or re-consent) so a new token with those scopes is issued.

### Why it works in Databricks but fails from the app

**In Databricks** you're using **your user identity**. Your user already has access to the Genie space, the warehouse, and the tables.

**From the app** the call can use two identities:

- **With user authorization**: If the app is deployed in Databricks and **User authorization** is enabled, the platform sends the logged-in user's token in the **X-Forwarded-Access-Token** header. The app uses this token for Genie calls so Genie runs **as the user** and inherits their permissions (same as in the Databricks UI). No extra grants for the service principal are needed for Genie in this case.
- **Without user token (or local run)**: The app uses the **service principal** (deployed) or your Databricks config (local). The service principal does **not** get your user permissions unless you grant them.

**Fix (if not using user token):** Grant the **same** access to the identity the app uses:

| What | Who to grant | Where |
|------|--------------|--------|
| **Can run** on the Genie space | App's service principal (when deployed) or the user/token used locally | Genie space → Settings → Permissions (or add as app resource with Can run) |
| **Can use** on the SQL warehouse | Same identity | SQL Warehouses → warehouse → Permissions |
| **USE CATALOG** on the catalog | Same identity | Data → Catalogs → catalog → Permissions |
| **USE SCHEMA** on the schema(s) | Same identity | Schema → Permissions |
| **SELECT** on the tables | Same identity | Table (or schema) → Permissions / Grants |

When the app is deployed, use the app's **service principal** (shown in the app's Configure or Settings). Grant that principal the rows above so it can run the Genie space and query the same data your user can.

### "Tables missing" / PERMISSION_DENIED on Genie space

If you see **"Tables missing – You do not have access to all tables that were specified in this space"** with details like `PERMISSION_DENIED: No access to table 'treasury_catalog.treasury_gold.mv_fibo_...'`, the identity running Genie (your user or the app’s user token) needs **USE CATALOG**, **USE SCHEMA**, and **SELECT** on the tables the Genie space uses.

This app’s Genie space is configured to use these **treasury_gold** objects (materialized views):

| Full name |
|-----------|
| `treasury_catalog.treasury_gold.mv_fibo_alerts` |
| `treasury_catalog.treasury_gold.mv_fibo_fed_position` |
| `treasury_catalog.treasury_gold.mv_fibo_deposit_stability` |
| `treasury_catalog.treasury_gold.mv_fibo_cash_position` |
| `treasury_catalog.treasury_gold.mv_fibo_reg_headroom` |

**What to do**

1. In **Databricks** → **Data** → **Catalogs** → **treasury_catalog** → **treasury_gold** (or **Grants**), grant the **logged-in user** (and any other users who will use the app):
   - **USE CATALOG** on `treasury_catalog`
   - **USE SCHEMA** on `treasury_gold`
   - **SELECT** on each of the five tables above (or **SELECT** on schema `treasury_gold` if that’s how your workspace manages access).
2. If the Genie space was created with a different set of tables, grant **SELECT** on every table/object listed in the error message.
3. Re-open or refresh the app and try the Treasury Assistant again.

The dashboard backend uses `exec_*` tables (e.g. `exec_fed_position_kpis`); the Genie space uses `mv_fibo_*`. Both need to be accessible to the identity that runs the app (user token when user auth is on).

### Fixing "MessageStatus.FAILED" (assistant couldn't complete request)

If the Treasury Assistant shows that it couldn't complete the request, work through these in order:

1. **SQL warehouse**
   - In **Databricks** → **SQL Warehouses**, open the warehouse used by your Genie space.
   - Ensure it is **Started** (not Paused). Start it if needed.
   - Confirm the app's identity (your user or the app's service principal) has **Can use** on this warehouse.

2. **Genie space resource (deployed app only)**
   - In your app’s **Configure** → **App resources**, ensure a **Genie space** resource is added.
   - Select the correct space and set permission to **Can run**.
   - Resource key must match `app.yaml` (default: `genie-space`).

3. **Data permissions**
   - The identity that runs the app (your user locally, or the app’s **service principal** when deployed) must have:
     - **USE CATALOG** on `treasury_catalog` (or the catalog your Genie space uses).
     - **USE SCHEMA** on the schemas that contain the tables in the Genie space.
     - **SELECT** on those tables (e.g. `treasury_gold.*` if the space uses gold tables).
   - In **Databricks** → **Data** → **Catalogs** (or **Grants**), grant these to the app’s service principal or your user.

4. **Genie space setup**
   - In **Databricks** → **AI/BI** → **Genie** → your space → **Settings**:
     - Confirm the space uses the correct **warehouse** and **tables** (e.g. `treasury_catalog.treasury_gold.*`).
     - Add **sample questions** and **instructions** that match your schema so Genie can interpret questions reliably.

5. **Try a simple question**
   - Example: *“What columns are in exec_fed_position_kpis?”* or *“How many rows are in the Fed position table?”*
   - If simple questions work but others fail, rephrase complex ones or add more examples/instructions in the Genie space.

## Alert rules (KPI Catalog)

Alerts are built from two sources:

1. **KPI Catalog rules** (Treasury MVP Dashboard.xlsx → KPI Catalog tab): **alert_rules.py** encodes the “Alertable? = Yes” KPIs and their “Default Threshold / Band”. The real backend evaluates current gold metrics against these rules and appends any triggered alerts.
2. **alerts_events table**: Rows from `treasury_gold.alerts_events` are included as-is.

Rules implemented from KPI Catalog:

| KPI Name | Threshold / Band | Severity |
|----------|------------------|----------|
| Fed EOD Balance | Critical if < $50M | critical |
| LCR % | Red <100%, Amber 100–110%, Green ≥110% | critical / warning |
| NSFR % | Red <100%, Amber 100–110%, Green ≥110% | critical / warning |
| LCR Headroom ($) | Critical if < 0 | critical |
| % Uninsured Deposits | Critical if exceeds policy (proxy ≥35%) | critical / warning |
| Cost of Funds (WAC) | Warning if +25 bps MoM (proxy ≥4.1%) | warning |

To change thresholds or add rules, edit **alert_rules.py**.

## Column names (backend_real.COLUMN_MAP)

Gold tables are read by **backend_real**; expected column names (edit `COLUMN_MAP` in backend_real.py if yours differ):

- **exec_fed_position_kpis**: `eod_balance_amt`, `as_of_date`
- **exec_cash_position_kpis**: `total_cash_usd_amt`, `fed_account_amt`, `operating_accts_amt`, `correspondent_amt`, `sweep_amt`, `as_of_date`
- **exec_reg_headroom_kpis**: `lcr_pct`, `nsfr_pct`, `lcr_headroom_usd`, `total_hqla_amt`, `net_cash_outflow_amt`, `as_of_date`
- **exec_deposit_stability_kpis**: `uninsured_pct`, `cost_of_funds_wac`, `total_deposits_amt`, `as_of_date`
- **alerts_events**: `severity`, `message` or `description`, `created_at`
