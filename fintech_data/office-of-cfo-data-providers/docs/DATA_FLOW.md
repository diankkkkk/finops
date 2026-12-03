# Beacon CFO Pulse — End-to-End Data Flow

How data moves from source systems to the app, and the data model at each layer. Companion to the
visual diagram (`beacon_cfo_lineage.png`) and the column-level source map (`SOURCES.md`).

```
Source systems ──▶ BRONZE (raw/native + conform) ──▶ SILVER (DLT views) ──▶ GOLD (DLT tables)
                                                                                 │
                          ┌──────────────────────────────────────┬─────────────┤
                          ▼                                        ▼             ▼
                   Lakebase Postgres                        Genie Spaces    (direct reads)
                   (serving tables)                         (metric views)      │
                          └──────────────────┬─────────────────────┴────────────┘
                                             ▼
                                      Beacon CFO Pulse app (Flask)
```

---

## 1. Sources → Bronze

Two ingestion styles, both landing in `beacon_bronze`:

**a) SaaS connectors (Lakeflow Connect)** land native-schema objects, then a **conform step** renames
native fields → the canonical columns the pipeline expects (overwriting the canonical table name):

| Source | Native bronze object(s) | Conform notebook | Canonical table |
|---|---|---|---|
| Salesforce | `bronze_sfdc_account` | `01e` | `client_master` |
| Salesforce | `bronze_sfdc_product2` + `bronze_sfdc_pricebookentry` | `01e` | `product_catalog` |
| Salesforce | `bronze_sfdc_contract` | `01e` | `contracts_clm` |
| Salesforce | `bronze_sfdc_entitlement` | `01e` | `entitlements` |
| NetSuite | `bronze_netsuite_gl` | `01f` | `gl_revenue` |
| NetSuite | `bronze_netsuite_invoice` | `01f` | `invoices` |
| NetSuite | `bronze_netsuite_gl_opex` | `01f` | `finance_opex_other` |
| NetSuite | `bronze_netsuite_vendorbill` | `01f` | `vendor_content_costs` |
| ServiceNow | `bronze_servicenow_incident` | `01g` | `support_tickets` |
| Workday HCM | `bronze_workday_get_workers` (`Get_Workers`) | `01h` | `bronze_workday_workers` |

**b) File exports → Auto Loader** (`01b` lands raw files in a UC Volume, `01c` ingests with `cloudFiles`):

| Source | Format | Bronze table |
|---|---|---|
| AWS Cost & Usage Report | Parquet | `bronze_aws_cur` |
| Azure Cost Management export | CSV | `bronze_azure_cost` |
| GCP BigQuery billing export | JSON | `bronze_gcp_billing` |
| API gateway telemetry | (direct) | `api_gateway_logs` |

Reference tables: `fx_rates`, `cost_center_map`.

See `SOURCES.md` for every canonical column's native carrier field.

---

## 2. Bronze → Silver → Gold (DLT: `pipelines/dlt_bronze_silver_gold.py`)

**Silver** = in-memory `@dlt.view`s (cleansing/joining/monthly grain), notably
`silver_cloud_cost_unified` (normalizes the 3 cloud feeds → one FOCUS-like schema),
`silver_personnel_cost_*` (Workday → fully-loaded cost), `silver_revenue_monthly`,
`silver_content_cost_family_monthly`, `silver_product_revenue_share`.

**Gold** = persisted `@dlt.table`s in `beacon_gold`, the semantic layer the rest of the stack reads:

| Gold table | Grain | Feeds |
|---|---|---|
| `product_pl_monthly` | product × month × region | app Scene 1, dashboard, Genie |
| `product_tco_monthly` | product × month | app Scene 1, Lakebase serving |
| `product_cost_detail_monthly` | product × month × category × component | Lakebase serving |
| `usage_vs_entitlement` | client × product × month | app Scene 2, Genie |
| `client_profitability` | client (TTM) | app Scene 4, Genie |
| `vendor_margin_attribution` | vendor × month | app Scene 3 |
| `support_cost_client_monthly` | client × month | `client_profitability`, FP&A |
| `revenue_assurance_monthly` | client × product × month | app Assurance scene |
| `fpa_expense_monthly` | function × month | app FP&A scene |
| ML score tables: `overage_anomaly_scores`, `vendor_cost_forecast`, `client_propensity_scores` | | app + dashboard |

---

## 3. Gold → Serving layers

### Lakebase Postgres (`beacon_cfo` schema) — sub-second app lookups
The Scene 1 product drill-down needs point-query latency, so `08_sync_lakebase_serving.py`
materializes small TTM aggregates from gold into Postgres. **These reconcile exactly to gold** — they
are `SUM`/round rollups of `product_tco_monthly` + `product_cost_detail_monthly`, not a separate model.

| Postgres table | Grain | Built from (gold) | Key columns |
|---|---|---|---|
| `serving_product_tco` | product (PK `product_id`) | `product_tco_monthly` (TTM sum) | revenue/content/cloud(+aws/azure/gcp)/personnel/total TTM, gross & operating margin $/%, `personnel_fte` |
| `serving_product_cost_components` | product × cost_category × component × service_group | `product_cost_detail_monthly` (TTM sum) | `cost_usd`, `fte` (indexed on `product_id`) |
| `serving_product_tco_trend` | product × month | `product_tco_monthly` | monthly revenue/content/cloud/personnel/operating_margin (indexed on `product_id`) |
| `pricing_approval_workflow` | one row per pending approval | seeded (`lakebase/01_ddl.sql` + `02_seed.sql`); written back by the app | approval/decision workflow state — the **only read-write** serving table |

The three `serving_*` tables are **read-only, rebuilt each run** (`DROP`+`CREATE`+`INSERT`);
`pricing_approval_workflow` persists human decisions written by the app. App SP reads via
`GRANT SELECT ... TO PUBLIC`.

### Genie Spaces — natural-language SQL
UC metric views (`05_create_genie_metric_views.py`) over gold power 3 spaces: Product P&L,
Usage & Revenue Leakage, Renewal Strategy. The app embeds them by space ID.

---

## 4. Serving → App (Flask, `app/app.py`)

The app reads **only** gold, the Lakebase serving tables, and Genie — never bronze/silver:

- **Gold via SQL warehouse** (`beacon_gold.*`): FP&A, revenue-assurance, product-P&L, usage scenes
  query gold Delta directly through the warehouse for live numbers.
- **Lakebase via Postgres** (`beacon_cfo.*`): Scene 1 product drill-down does indexed point queries
  (`serving_product_tco` / `_cost_components` / `_tco_trend`); Scene 5 reads & writes
  `pricing_approval_workflow` (approve/deny). Credentials are short-lived tokens minted from the
  instance (`generate_database_credential`), cached in-process.
- **Genie**: chat panel proxies questions to the 3 spaces by ID.

**Layer boundary:** the connector-fidelity refactor changed only how the raw layer is *sourced*. Because
conform overwrites the canonical bronze table names, silver/gold/serving/Genie/app are all produced
identically — the app required **no changes**.

---

## Orchestration (`resources/data_setup_job.yml`)

`setup_catalog_and_schemas` → `generate_synthetic_data` (+ SFDC/NetSuite natives) →
`conform_salesforce` → `generate_finance_ops` (+ NetSuite/ServiceNow natives) →
`conform_netsuite` + `conform_servicenow` ; in parallel `generate_cost_feeds` → `ingest_cost_feeds`.
All conforms + cost ingest gate `run_dlt_pipeline` → 3 ML trainings → `create_metric_views` →
`grant_app_sp` → `sync_lakebase_serving`. Serverless throughout.
