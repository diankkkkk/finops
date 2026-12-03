# Build Status

Last updated: 2026-07-29

## Connector-fidelity refactor (2026-07-29)

Raw/bronze layer reworked to mirror real Lakeflow Connect sources so the demo can be re-run on a
customer's own data. Plan: `docs/PLAN_connector_fidelity.md`. Column mapping: `docs/SOURCES.md`.

- **Salesforce** (`bronze_sfdc_*`) → conform `01e` → `client_master`, `product_catalog`, `contracts_clm`, `entitlements`
- **NetSuite** (`bronze_netsuite_*`) → conform `01f` → `gl_revenue`, `invoices`, `finance_opex_other`, `vendor_content_costs`
- **ServiceNow** (`bronze_servicenow_incident`) → conform `01g` → `support_tickets`
- **Workday HCM** (`bronze_workday_get_workers`, `Get_Workers`) → conform `01h` → `bronze_workday_workers`
- Cloud (AWS/Azure/GCP) billing are genuine file exports (no managed connector) → files → Auto Loader → DLT silver conform
- `api_gateway_logs` kept as file/stream telemetry (documented, not a SaaS connector)

Conform = pure native→canonical rename (canonical table names/schemas unchanged), verified
byte-identical via two-way EXCEPT diffs. Gold regression baseline: `docs/gold_baseline.txt`.

## Prior status

Last updated: 2026-06-03

## Phase progress

| Phase | Status | Notes |
|---|---|---|
| 0. Scaffold + git folder | in progress | DAB skeleton being laid down |
| 1. Synthetic data + UC tables | pending | 8 bronze tables, real MA product catalog, 600 clients, ~15M API rows |
| 1b. DLT bronze→silver→gold | pending | 4 gold tables for product P&L, leakage, profitability, vendor margin |
| 2. MLflow models | pending | Overage anomaly (XGBoost), vendor cost forecast (Prophet), propensity (AutoML) |
| 3. Genie spaces + metric views | pending | 3 spaces: product_pl, usage_revenue, renewal_strategy |
| 4. Lakeview dashboard | pending | 3-page AI/BI dashboard |
| 5. Lakebase + workflow tables | pending | pricing_approval, vendor_renegotiation, revenue_true_up |
| 6. Flask app + 4 scenes | pending | Fork of cfo365 Flask, deterministic Genie agent |
| 7. Deploy + verify | pending | Smoke test, screenshot, commit |

## Environment

All environment-specific values are bundle variables in `databricks.yml` (`${var.*}`) or app env vars —
override them per workspace; the values below are the defaults, not hardcoded requirements.

- Workspace host: from your Databricks CLI profile (`--profile <name>`) or the `DATABRICKS_HOST` env var — not hardcoded in the bundle
- CLI profile: your Databricks profile for the target workspace
- Catalog: `${var.catalog}` (uses Databricks Default Storage → all job tasks run on **serverless** compute)
- Schemas: `${var.bronze_schema}`, `${var.silver_schema}`, `${var.gold_schema}`, `${var.audit_schema}`
- Warehouse: `${var.warehouse_id}` (app reads `WAREHOUSE_ID` env var)
- App slug: `beacon-cfo-pulse`
- Bundle root path: `/Workspace/Users/${workspace.current_user.userName}/.bundle/${bundle.name}/${bundle.target}`

## Reference

- `/tmp/cfo-investigate/cfo365/` — original cfo365 codebase for architectural patterns
- Andrea's PRD: https://docs.google.com/document/d/1-sxLOQgU_SDRKporxs0g_JobcA_9Zw1ciokZRoMUTCk/edit
- Andrea's strategy doc: https://docs.google.com/document/d/10vFPDNhCs2HXL2BbwXRTy69HjbSByMv8YEulx6Oi3NQ/edit
