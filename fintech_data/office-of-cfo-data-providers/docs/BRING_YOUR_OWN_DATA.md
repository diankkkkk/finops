# Replicate Beacon CFO Pulse With Your Own Data

This guide tells you **what data the demo expects as input** and how to feed it from your own systems
using **Lakeflow Connect** (for SaaS sources) and **Auto Loader** (for cloud-billing / HR file
exports). It covers: which connections to create, which objects/tables to select, what the ingestion
scripts sync to what, and the minimum field contract per canonical table.

> **The single point you change is the *conform* step.** Your source objects land in bronze with your
> systems' native field names; the conform notebooks (`01e`/`01f`/`01g`/`01h`) rename those fields into
> the canonical schema that silver/gold/app expect. Point the pipeline at your data by editing the
> `SELECT` in the relevant conform notebook so each canonical column is fed from the matching field in
> *your* object. Nothing downstream of bronze needs to change.

---

## The pipeline in one picture

![Ingestion overview: source → bronze → conform → canonical → silver](byod_pipeline_overview.png)

There are **two ways in**, depending on the source:

| Path | Sources | How | Conform happens |
|---|---|---|---|
| **A. Lakeflow Connect** | Salesforce, NetSuite, ServiceNow, Workday HCM | Managed connector lands native-schema Delta tables | in a conform notebook (`01e`/`01f`/`01g`/`01h`) |
| **B. File export + Auto Loader** | AWS CUR, Azure Cost Mgmt, GCP billing | Land files in a UC Volume → `cloudFiles` ingest | inside the DLT pipeline (silver views) |

> **Why the split:** the AWS/Azure/GCP **billing exports are genuinely files** — there's no managed
> billing connector — so file + Auto Loader is the right pattern for them. Everything else (Salesforce,
> NetSuite, ServiceNow, **Workday HCM**) has a managed Lakeflow Connect connector, so those land native
> Delta objects directly and are conformed in a notebook.

---

## Path A — Lakeflow Connect (Salesforce / NetSuite / ServiceNow / Workday HCM)

For each SaaS source: create one Lakeflow Connect connection, then an ingestion pipeline that selects
the **tables** below. (Lakeflow Connect UI calls the selectable entities "tables" for all three
connectors, even where the source system calls them "objects" or "records.") The connector lands each
table as a Delta table in your bronze schema. Then point the conform notebook at those tables (or
rename your landing tables to match the demo's expected names).

### Connector status (verified against docs.databricks.com, July 2026)

| Connector | Status | Selection | Max tables/pipeline | Auth | Custom objects/fields |
|---|---|---|---|---|---|
| **Salesforce** | **GA** | pick tables or "All tables" | 250 | OAuth U2M only | Standard **and** custom objects supported; custom fields via schema evolution |
| **NetSuite** | **Public Preview** | pick tables or "All tables" (via SuiteAnalytics Connect on NetSuite2.com) | 200 | Service-account JSON key only | All NetSuite2.com tables except `DeletedRecords`; custom-field support not explicitly documented |
| **ServiceNow** | **GA** | pick tables or "All tables" | 250 | OAuth U2M or ROPC (username/password) | Standard **and** custom tables supported (`u_`-prefixed custom fields by inference) |
| **Workday HCM** | **Beta** | select Workday API domains / reports (e.g. `Get_Workers`) | — | OAuth 2.0 (Client ID + Secret + Refresh Token) | Ingests via Workday API domains (`Get_Workers`, `Get_Payroll_Results`, …); custom-report support per your Workday config |

**Verified caveats to tell the customer:**
- **Workday HCM is Beta** and **NetSuite is Public Preview** — flag both if they need a GA SLA.
  (Salesforce and ServiceNow are GA.) Workspace admins enable the Workday connector from the Previews page.
- **NetSuite** ingests from **NetSuite2.com** (legacy
  `netsuite.com` unsupported), and Databricks docs do **not** pre-enumerate transaction/GL table names —
  discover the real table names (Invoice, VendorBill, transaction/GL) via NetSuite **SuiteAnalytics
  Connect** metadata before building the pipeline.
- **Salesforce CPQ (`SBQQ__*`) objects are not explicitly confirmed** in the connector docs — they are
  standard-managed-package custom objects and *should* ingest as custom objects, but **validate at
  connection time**. If your org doesn't run CPQ, source ACV/seats/discount from wherever you hold them
  (Opportunity, Order, a custom object) and adjust the `01e` conform `SELECT` accordingly.
- **Data-type changes aren't auto-handled** by any of the three (new/renamed/deleted columns are);
  a source field type change needs manual intervention.
- **Incremental ingestion needs a cursor field** (`sys_updated_on`/`sys_created_on` or equivalent);
  tables without one fall back to full-snapshot mode.
- **Confirm exact table availability in the connector UI at connection time** — the object names below
  reflect the demo's modeling; your org's available/selectable set is authoritative.

### Salesforce  → conform notebook `01e_conform_salesforce.py`

**Connection:** Lakeflow Connect → Salesforce. **Objects to select in the ingestion pipeline:**

| Salesforce table (sObject) | Lands as (demo name) | Conforms to |
|---|---|---|
| `Account` | `bronze_sfdc_account` | `client_master` |
| `Product2` | `bronze_sfdc_product2` | `product_catalog` |
| `PricebookEntry` | `bronze_sfdc_pricebookentry` | `product_catalog` (joined for list price) |
| `Contract` (+ CPQ `SBQQ__*` fields if you run Salesforce CPQ — validate availability) | `bronze_sfdc_contract` | `contracts_clm` |
| `Entitlement` | `bronze_sfdc_entitlement` | `entitlements` |

**What the conform script does** (edit the right-hand field to match *your* org):
- `client_master` ← `Account`, filtered to `IsDeleted = false`. Each canonical column ← one Account field.
- `product_catalog` ← `Product2` (`IsDeleted = false`) **joined** to active `PricebookEntry` on
  `ProductCode` to pick up `UnitPrice` as the per-seat list price. A real org has multiple active
  PBEs per product (standard + custom pricebooks, per-currency); the conform picks **one** per product
  (highest active `UnitPrice`) so `product_catalog` stays one row per `product_id`. If you want the
  standard-pricebook price specifically, filter `Pricebook2Id` to your standard pricebook instead.
- `contracts_clm` ← `Contract` (`IsDeleted = false`). ACV / quantity / discount / price-model come from
  the CPQ `SBQQ__` fields.
- `entitlements` ← `Entitlement` (`IsDeleted = false`).

> Custom fields: the demo carries `tier`, `region`, `account_status`, entitled API calls, renewal
> status, etc. on custom `__c` fields (e.g. `Tier__c`, `Region__c`, `API_Calls_Entitled_Monthly__c`). If
> your org names them differently, just change the field on the right side of the `SELECT`. The canonical
> key is carried in `External_ID__c`; use whatever field holds your stable business key.

### NetSuite  → conform notebook `01f_conform_netsuite.py`  *(connector in Public Preview)*

**Connection:** Lakeflow Connect → NetSuite (NetSuite2.com, service-account JSON key). Databricks docs
don't publish a fixed table list — use **SuiteAnalytics Connect** to find the real table names in your
account. The demo needs the following four *conceptual* feeds; select the NetSuite tables that hold this
data (typically the `transaction`/`transactionLine` tables plus GL `account` balances):

| NetSuite data (conceptual) | Lands as | Conforms to |
|---|---|---|
| Revenue transaction accounting lines (rev-rec) | `bronze_netsuite_gl` | `gl_revenue` |
| AR Invoice transactions | `bronze_netsuite_invoice` | `invoices` |
| GL account balances (opex accounts: S&M, G&A) | `bronze_netsuite_gl_opex` | `finance_opex_other` |
| AP VendorBill transactions | `bronze_netsuite_vendorbill` | `vendor_content_costs` |

**What the conform script does:** pure field renames (no filters). Map your NetSuite fields to the
canonical columns listed in the contract below. `posting_period_date` should be the first-of-month date
for the posting period. For `vendor_content_costs`, `class_name` carries the **product family** the
vendor cost is attributed to (NetSuite class/segment), and `entity_name` is the vendor. Since NetSuite
transactions arrive at line grain, you may need to filter by transaction type and/or aggregate to the
grain in the contract — adjust the `SELECT` accordingly.

### ServiceNow  → conform notebook `01g_conform_servicenow.py`

**Connection:** Lakeflow Connect → ServiceNow. **Object to select:** `incident` (or your CSM case table).

| ServiceNow object | Lands as | Conforms to |
|---|---|---|
| `incident` | `bronze_servicenow_incident` | `support_tickets` |

**What the conform script does:** renames native `incident` fields → `support_tickets`. `u_account`
and `u_product` link the ticket to a client/product (use your account/product reference fields);
`time_worked_minutes` is handle time in minutes (silver turns it into a loaded support cost).

### Workday HCM  → conform notebook `01h_conform_workday.py`  *(connector in Beta)*

**Connection:** Lakeflow Connect → Workday HCM (OAuth 2.0: Client ID + Secret + Refresh Token; enabled
by a workspace admin on the Previews page). **Select the `Get_Workers` domain** (a monthly worker
roster snapshot); optionally `Get_Payroll_Results` etc.

| Workday object | Lands as | Conforms to |
|---|---|---|
| `Get_Workers` (worker roster snapshot) | `bronze_workday_get_workers` | `bronze_workday_workers` |

**What the conform script does:** pure field rename — native Workday fields (`Worker_ID`,
`Cost_Center_ID`, `Annual_Base_Pay_Amount`, `Benefits_Load_Percent`, `FTE`, `Effective_Period`, …) →
the canonical `bronze_workday_workers` columns the DLT personnel-cost views read. **Provide one row per
worker × period (monthly snapshot)**, not just current headcount, so historical months compute. Note
`bronze_workday_workers` is produced *only* by this conform step (there's no hand-generated version to
overwrite) — DLT reads the same columns as before.

---

## Path B — File export + Auto Loader (cloud billing)

These sources really are files (there's no managed billing connector). Land them in the UC Volume
`cost_feeds` (subdir per source); `01c_ingest_cost_feeds.py` ingests them with Auto Loader
(`cloudFiles`), and the DLT pipeline conforms them (no separate conform notebook — see
`silver_cloud_cost_unified`).

| Source | Format | Volume subdir | Bronze table | Key expectations |
|---|---|---|---|---|
| **AWS Cost & Usage Report** (CUR 2.0) | Parquet | `aws_cur/` | `bronze_aws_cur` | product family tagged in `resource_tags_user_product`; untagged spend allowed (allocated downstream) |
| **Azure Cost Management export** | CSV (header) | `azure_cost/` | `bronze_azure_cost` | product family in `Tags` JSON (`{"product":"..."}`); `Currency` may be non-USD (converted via `fx_rates`) |
| **GCP BigQuery billing export** | JSON (ndjson) | `gcp_billing/` | `bronze_gcp_billing` | product family in `labels[]` (`key=product`); multi-currency ok |

Two reference tables you must also provide (small, in bronze):
- **`fx_rates`** — `month`, `billing_period` (`yyyy-MM`), `currency`, `usd_per_unit`. Normalizes non-USD
  cloud/payroll to USD.
- **`cost_center_map`** — `cost_center`, `cost_center_name`, `product_family`, `allocation_method`
  (`direct` | `revenue_share` | `headcount`). Maps Workday cost centers (from the Workday HCM feed) to
  product families.

**API gateway telemetry** (`api_gateway_logs`) is not a connector — land your gateway access logs
directly with the columns in the contract below (silver aggregates them to client × product × month).

---

## Bronze → Silver (what the pipeline does with your data)

After conform, the canonical bronze tables feed the **silver layer** — in-memory DLT views
(`@dlt.view`, visible in UC lineage but not persisted) that cleanse, join, normalize currency, and roll
up to a monthly grain. Understanding these tells you *why* the input contract is shaped the way it is,
and where your data's grain matters. Source: `pipelines/dlt_bronze_silver_gold.py`.

### From the SaaS-connector (conformed) tables

| Silver view | Reads | Grain out | Logic |
|---|---|---|---|
| `silver_revenue_monthly` | `gl_revenue` | client × product × month | `SUM(recognized_revenue_usd)`; renames `revenue_month → month`. **Your GL can be many lines per client/product/month — silver sums them.** |
| `silver_entitlement_monthly` | `contracts_clm` + `gl_revenue` (months) | client × product × contract × month | Cross-joins each active contract to the months in its term; derives a monthly `entitled_calls` cap from `api_calls_entitled_monthly` (scaled by a demo factor so utilization has realistic spread). Uses `contract_start`/`contract_end` — those dates must bound the term. |
| `silver_api_usage_monthly` | `api_gateway_logs` | client × product × month | Aggregates raw call rows: `total_calls`, `successful_calls` (status 200), `blocked_overage_calls` (failed entitlement check), `avg_latency_ms`. **Your logs stay per-call; silver does the monthly rollup.** |
| `silver_content_cost_family_monthly` | `vendor_content_costs` | product_family × month | `SUM(cost_usd)` per `product_family_affected`, × a cost-realism scale; renames to `product_family` / `month`. **`product_family_affected` must match `product_catalog.product_family`.** |
| `silver_product_revenue_share` | `product_catalog` + `silver_revenue_monthly` | product × family × month | Each product's share of its family's revenue that month — the driver used to allocate family-level costs down to individual products. |

### From the file-export (Auto Loader) tables

| Silver view | Reads | Grain out | Logic |
|---|---|---|---|
| `silver_cloud_cost_unified` | `bronze_aws_cur`, `bronze_azure_cost`, `bronze_gcp_billing`, `fx_rates` | line item: provider × month × service × family | **Normalizes all 3 clouds into one schema.** Extracts product family from each provider's tag/label format (AWS `resource_tags_user_product`, Azure `Tags` JSON, GCP `labels[]`); untagged → `Unallocated`. Converts non-USD to USD via `fx_rates`. Maps each provider's service name to a cross-cloud `service_group` (Compute/Storage/Networking/Database/Analytics/ML). |
| `silver_cloud_cost_provider_service_family_monthly` | ↑ | provider × service_group × family × month | Redistributes each provider/month's `Unallocated` spend across tagged families by their cost share, × `CLOUD_TCO_SCALE`. |
| `silver_cloud_cost_provider_family_monthly` / `silver_infra_cost_family_monthly` | ↑ | family × month | Rollups (per-provider, then total cloud infra per family). |
| `silver_personnel_cost_center_family_monthly` | `bronze_workday_workers`, `cost_center_map`, `fx_rates`, `product_catalog`, `silver_revenue_monthly` | cost_center × family × month | Fully-loaded monthly cost per worker = `annual_base_pay/12 × (1+benefits_load_pct) × fte`, USD-converted. **Direct** cost centers map to one family; **shared** centers spread across families by revenue share (`revenue_share`) or direct-headcount share (`headcount`) per `cost_center_map.allocation_method`. |
| `silver_personnel_cost_family_monthly` | ↑ | family × month | Rollup of fully-loaded personnel cost + allocated FTE. |

**Grain implications for your data:**
- Revenue, invoices, tickets, GL lines can arrive at **any grain finer than monthly** — silver aggregates. Just supply the `*_month`/date column as a first-of-month date (or a real date silver can `date_trunc`).
- **`product_family` is the backbone dimension.** Content vendor costs, cloud tags/labels, and cost-center mappings all roll up by family and must use the **same family names** as `product_catalog`.
- Cloud spend does **not** need to be pre-tagged 100% — untagged spend is allocated automatically. But the more you tag with the product family, the more accurate the per-product P&L.
- Workday needs a **monthly roster snapshot** (a worker row per month they're active), not just current headcount, so historical months compute correctly.

---

## The input contract (canonical columns)

This is the **minimum** each canonical table must expose after conform. Extra fields are ignored.
Types matter (silver does date math and aggregation). `client_id` / `product_id` / `contract_id` are the
join keys that must be **consistent across all tables**.

### `client_master` (customers)  — from Salesforce Account
| Column | Type | Meaning |
|---|---|---|
| `client_id` | string | stable customer key (join key) |
| `client_name` | string | display name |
| `segment` | string | industry/segment (e.g. Bank, Insurer) |
| `tier` | string | Tier 1/2/3 |
| `region` | string | NA / EMEA / APAC / LATAM |
| `aum_or_revenue_usd_m` | double | customer size ($M) |
| `onboarded_date` | date | first onboarded |
| `account_manager` | string | AM name |
| `account_status` | string | Active / At-Risk / Churned |

### `product_catalog` (your products)  — from Product2 + PricebookEntry
| Column | Type | Meaning |
|---|---|---|
| `product_id` | string | stable product key (join key) |
| `product_name` | string | display name |
| `product_family` | string | **cost/revenue rollup dimension** — must match the family names used in vendor costs & cloud tags |
| `list_price_per_seat_monthly_usd` | double | list price |
| `delivery_mode` | string | API / Web Portal / etc. |
| `launched_date` | date | GA date |
| `is_active` | boolean | active flag |

### `contracts_clm` (subscriptions)  — from Contract + CPQ
| Column | Type | Meaning |
|---|---|---|
| `contract_id` | string | contract key (join key) |
| `client_id`, `product_id` | string | links |
| `contract_start`, `contract_end` | date | term |
| `annual_contract_value_usd` | double | ACV |
| `seats_licensed` | int | seats |
| `api_calls_entitled_monthly` | bigint | monthly entitlement cap |
| `price_model` | string | Flat / Tiered / Usage |
| `discount_pct` | double | 0–1 |
| `renewal_status` | string | Active / Renewed / Up_For_Renewal / Lost |
| `contract_owner_sales` | string | sales owner |

### `entitlements`  — from Entitlement
`entitlement_id`, `contract_id`, `product_id` (string); `entitlement_type` (string: Seat/API);
`quantity_entitled` (bigint); `region_restriction` (string); `start_date`, `end_date` (date).

### `gl_revenue` (recognized revenue lines)  — from NetSuite GL
`gl_line_id` (string); `revenue_month` (date, first-of-month); `client_id`, `product_id`, `contract_id`
(string); `recognized_revenue_usd`, `deferred_revenue_usd` (double); `billing_currency`,
`gl_account_code` (string). **Grain:** one or more lines per client × product × month (silver sums).

### `invoices`  — from NetSuite AR Invoice
`invoice_id`, `client_id`, `product_id`, `contract_id` (string); `invoice_month` (date);
`invoiced_amount_usd` (double); `invoice_status` (string: Paid/Open/Disputed); `billing_basis` (string).

### `finance_opex_other` (S&M / G&A actuals)  — from NetSuite GL balances
`function` (string, e.g. "Sales & Marketing", "G&A"); `month` (date); `actual_usd` (double).
Content/Cloud/Personnel/Support opex come from the gold layer — only supply the functions with no
product-level feed.

### `vendor_content_costs` (data/content vendor spend)  — from NetSuite VendorBill
`cost_id`, `vendor_name`, `vendor_type` (string); `billing_month` (date);
`product_family_affected` (string — **must match `product_catalog.product_family`**); `cost_usd`
(double); `contract_pricing_basis` (string); `license_period_end` (date).

### `support_tickets`  — from ServiceNow incident
`ticket_id`, `client_id`, `product_id` (string); `opened_month` (date); `priority`, `channel` (string);
`handle_minutes` (double). Silver turns handle-minutes into a loaded support cost per client × month.

### `api_gateway_logs` (usage telemetry)  — direct file/stream
`log_id` (string); `timestamp` (timestamp); `client_id`, `product_id`, `api_endpoint` (string);
`request_bytes`, `response_bytes`, `response_status_code`, `latency_ms` (int/long);
`entitlement_check_passed` (boolean); `billable_units` (double). **Grain:** one row per API call.

---

## Adaptation checklist

1. **Create Lakeflow Connect connections** for Salesforce, NetSuite, ServiceNow, and Workday HCM; build
   ingestion pipelines selecting the tables/domains listed above. (Skip any source you don't have.)
2. **Land cloud billing file exports** (AWS/Azure/GCP) into the `cost_feeds` UC Volume subdirs; provide
   `fx_rates` + `cost_center_map`.
3. **Provide `api_gateway_logs`** from your gateway (or skip usage/leakage scenes).
4. **Edit the conform notebooks** (`01e`/`01f`/`01g`/`01h`) so each canonical column is fed from the
   matching field in *your* landed objects. This is the only code you touch.
5. **Keep keys consistent** — `client_id`, `product_id`, `contract_id`, and `product_family` must match
   across tables (they're the join/rollup keys).
6. **Run the setup job** — conform → DLT → serving. Silver/gold/Lakebase/Genie/app are unchanged.

For the exact native-field → canonical-column mapping the demo ships with, see `docs/SOURCES.md`; for
the full downstream flow (silver → gold → Lakebase serving → app), see `docs/DATA_FLOW.md` in the repo.
