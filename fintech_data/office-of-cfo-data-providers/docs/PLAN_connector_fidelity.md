# Plan — Connector-Faithful Bronze / Raw Layer

> **Update (post-implementation):** this is the original design doc. One decision below changed during
> implementation — **Workday was moved off the file+Auto Loader path onto the Workday HCM Lakeflow
> Connector** (`bronze_workday_get_workers` via `Get_Workers` → conform `01h` → `bronze_workday_workers`).
> The "already connector-faithful (files → Auto Loader)" notes about Workday are therefore historical;
> only the **AWS/Azure/GCP billing exports** remain file-based (no managed billing connector exists).
> See `docs/DATA_FLOW.md` / `docs/SOURCES.md` for the as-built state.

**Goal:** Make the raw/bronze layer a faithful mirror of the real source systems a data-provider
CFO org would ingest via **Lakeflow Connect** (Salesforce, NetSuite, ServiceNow, Workday) and
cloud billing exports (AWS/Azure/GCP), with documentation, **so someone can take this app and run
it with their own data**. The app, dashboard, Genie spaces, and all gold tables must stay
**byte-identical** to what they show today.

**Status when written:** design complete, nothing implemented yet. Cloud billing (AWS CUR / Azure /
GCP) and Workday are *already* connector-faithful (`notebooks/01b_generate_cost_feeds.py` →
`01c_ingest_cost_feeds.py` → Auto Loader → `bronze_*` tables → `silver_cloud_cost_unified` /
`silver_personnel_cost_*`). This plan extends that proven pattern to the remaining SaaS-sourced tables.

---

## Decisions locked in (from prior session)

1. **Full raw connector object fidelity** — every standard field + custom `__c` fields + sys/audit
   columns, exactly as the connector lands them (not just a representative subset).
2. **Provider-native cloud feeds** — AWS CUR 2.0, Azure Cost Management export, GCP BigQuery billing
   export as three distinct schemas. ✅ *Already done — no change needed.*
3. **Vendor content costs → NetSuite AP** (VendorBill), and **API usage telemetry → file/stream**
   (keep as direct-generated telemetry, documented as a gateway log export).

---

## The core architectural pattern

**Make bronze connector-faithful, then conform native fields back to the canonical schema gold
already expects.** Gold + app + Genie + `01d` stay untouched.

**Where conforming happens (decided):** in an **ingest/conform notebook** (01c-style), *not* in DLT
silver views. Native raw files → Auto Loader → `bronze_<source>_<object>` (native schema) → conform
step renames native → canonical and **overwrites the existing canonical table names**
(`client_master`, `product_catalog`, …). This keeps the DLT pipeline and `01d_generate_finance_ops`
(which read the canonical tables) 100% unchanged — lowest risk to the "app stays identical" invariant.

> Rationale: `01d` runs before DLT and reads `client_master`/`product_catalog`/`contracts_clm` as
> canonical Delta tables. Conforming only inside DLT would leave `01d` nothing to read (circular).
> Conforming in the ingest step makes the canonical tables genuinely *derived from* the native bronze,
> so a user can swap their own Salesforce/NetSuite data into the raw layer and rerun from ingest on.

```
raw JSON files (crm_feeds/account/*.json)
        │  Auto Loader (cloudFiles, availableNow)
        ▼
bronze_sfdc_account   (native: Id, Name, Segment__c, External_ID__c, CreatedDate, IsDeleted, …)
        │  conform (rename native → canonical, re-apply exact casts/rounding)
        ▼
client_master         (client_id, segment, …)   ← SAME table name, byte-identical values
        │
        ▼
DLT gold + 01d read client_master exactly as today (no edits)
```

The cloud feeds still conform in a DLT view (`silver_cloud_cost_unified`,
`pipelines/dlt_bronze_silver_gold.py:139`) because they aggregate rather than replace a canonical
table — that pattern stays as-is.

### Implementation shape (lowest-risk)

- **`01_generate_synthetic_data.py`**: append one section that reads the 4 canonical tables it already
  builds and lands them as **native Salesforce object files** under a new `crm_feeds` volume. No change
  to existing generation logic.
- **New `01e_ingest_salesforce.py`**: Auto Loader native files → `bronze_sfdc_*`, then conform →
  overwrite `client_master` / `product_catalog` / `contracts_clm` / `entitlements`.
- **Job wiring**: insert `ingest_salesforce` between `generate_synthetic_data` and both
  `generate_finance_ops` and `run_dlt_pipeline` so the conformed tables are live before anything reads them.
- Native id pattern: `Account.Id` = synthetic 18-char SFDC id; canonical key carried in
  `External_ID__c` (realistic external-key pattern) so conform round-trips `client_id` exactly.

---

## Source-system mapping

| Current bronze table | Real source system (Lakeflow Connect) | Native object |
|---|---|---|
| `client_master` | Salesforce | `Account` |
| `product_catalog` | Salesforce | `Product2` + `PricebookEntry` |
| `contracts_clm` | Salesforce | `Contract` (+ `SBQQ__Subscription__c` CPQ fields) |
| `entitlements` | Salesforce | `Entitlement` |
| `gl_revenue` | NetSuite | revenue GL transaction lines |
| `invoices` | NetSuite | `Invoice` transaction |
| `finance_opex_other` | NetSuite | GL account balances |
| `vendor_content_costs` | NetSuite | `VendorBill` (AP) |
| `support_tickets` | ServiceNow | `incident` |
| `api_gateway_logs` | File/stream telemetry | gateway log export (keep as-is, document) |
| `fx_rates`, `cost_center_map` | reference / governance | keep as Delta ref tables |
| **cloud feeds + Workday** | AWS/Azure/GCP/Workday | ✅ already connector-faithful |

---

## Work breakdown

### Phase A — Salesforce-sourced objects
Rewrite the generators in `notebooks/01_generate_synthetic_data.py` to emit **native Salesforce
object schemas** landed as raw files (JSON, mirroring the Lakeflow Salesforce connector), then Auto
Loader them into `bronze_sfdc_*` tables:

- `bronze_sfdc_account` — `Id`, `Name`, `Type`, `Industry`, `BillingCountry`, `AnnualRevenue`,
  `OwnerId`, `CreatedDate`, `LastModifiedDate`, `IsDeleted`, + `Segment__c`, `Tier__c`,
  `Region__c`, `Account_Status__c`, `Account_Manager__c`.
- `bronze_sfdc_product2` + `bronze_sfdc_pricebookentry` — product catalog + list price.
- `bronze_sfdc_contract` — `Id`, `AccountId`, `StartDate`, `EndDate`, `ContractTerm`,
  `Status`, `OwnerId`, + CPQ `SBQQ__` fields for ACV/seats/price model/entitled calls.
- `bronze_sfdc_entitlement` — native `Entitlement` fields.

Add **silver conforming views** to `pipelines/dlt_bronze_silver_gold.py`:
`silver_conform_client_master`, `silver_conform_product_catalog`, `silver_conform_contracts`,
`silver_conform_entitlements` — each projects native → the exact canonical columns the gold layer
reads today (e.g. `Id → client_id`, `Segment__c → segment`, `SBQQ__ACV__c → annual_contract_value_usd`).

Then repoint the ~11 gold `@dlt.table` defs from `br("client_master")` etc. to
`dlt.read("silver_conform_client_master")`. **Column names and values downstream are unchanged.**

### Phase B — NetSuite-sourced objects
- `bronze_netsuite_gl` → conform → `gl_revenue` canonical cols.
- `bronze_netsuite_invoice` → conform → `invoices` canonical cols.
- `bronze_netsuite_vendorbill` → conform → `vendor_content_costs` canonical cols
  (`billing_month`, `product_family_affected`, `cost_usd`, `vendor_name`, `vendor_type`, …).
- `bronze_netsuite_gl_opex` → conform → `finance_opex_other`.

### Phase C — ServiceNow-sourced objects
- `bronze_servicenow_incident` — native `incident` fields (`sys_id`, `number`, `priority`,
  `opened_at`, `contact_type`, `time_worked`, `u_account`, `u_product`, `sys_created_on`) →
  conform → `support_tickets` canonical cols.

### Phase D — Telemetry (keep, document)
`api_gateway_logs` stays direct-generated but is re-documented as a **file/stream telemetry export**
(gateway access log), matching a realistic non-connector ingestion path.

### Phase E — Docs + lineage
- Update `docs/beacon_cfo_lineage.mmd` + regenerate `.png`: SOURCES nodes become named systems
  (Salesforce / NetSuite / ServiceNow / Workday / cloud), add the `bronze_*` + `silver_conform_*`
  nodes and the new Auto Loader edges.
- New `docs/SOURCES.md`: for each canonical column, its native connector object + field, so someone
  swapping in their own Salesforce/NetSuite data knows exactly what maps where.
- Update `docs/STATUS.md`.

---

## Invariants / guardrails

- **Gold schemas and values are frozen.** After each phase, diff gold row counts + key aggregates
  (TTM gross margin ~74.5%, per-provider cloud splits, FP&A functional totals) against a
  pre-change snapshot — they must match exactly.
- **App, Genie metric views, Lakebase serving tables, ML score tables: no changes.**
- Keep generation Spark-native + deterministic (`rand(SEED)`), no Python row loops (existing convention).
- Scale/realism factors (`COST_REALISM_SCALE 3.31`, `CLOUD_TCO_SCALE 1.55`, entitlement scale) move
  into the conforming layer unchanged so magnitudes are preserved.

---

## Execution order

1. Snapshot current gold (row counts + key aggregates) for regression comparison.
2. Phase A (Salesforce) → run pipeline → diff gold → confirm identical.
3. Phase B (NetSuite) → run → diff.
4. Phase C (ServiceNow) → run → diff.
5. Phase D + E (telemetry doc + lineage/docs).
6. Redeploy DAB, smoke-test the app, verify a scene + a Genie question still return the same numbers.

Each phase is independently runnable and verifiable; we stop and compare gold before moving on.
