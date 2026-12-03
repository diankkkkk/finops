# Data generation & reproducibility

Every table this demo queries is **generated from scratch** by the scripts in this
folder, run in order by [`../setup/setup.sh`](../setup/setup.sh). Nothing is a
committed data file — a fresh workspace rebuilds the whole dataset by running setup.
All objects live in the single schema `${catalog}.${schema}` (see
[`../README.md`](../README.md)).

## What generates what

| Step | Script | Creates / populates |
|------|--------|---------------------|
| Schema + volumes | `00_foundation/01_catalog_schemas_volumes.sql` | the schema + landing volumes |
| Tables | `00_foundation/02_tables.sql` | empty table DDL (foundation + gold) |
| Silver seed | `00_foundation/03_seed_silver.sql` | **synthetic** `client_master` (~150) + `client_flow_executions` (FIX-style) |
| Filing chunks | `00_foundation/04_filing_chunks.sql`, `06_load_chunks.sql` | `filing_chunks` table + load |
| SEC ingest | `00_foundation/05_ingest_sec.py` | downloads **public SEC 10-K/10-Q** from EDGAR → volume (see note) |
| Vector Search | `00_foundation/07_create_vs_index.py`, `08_wait_and_test_vs.py` | delta-sync index over `filing_chunks` |
| Gold seed | `01_demo1/01_seed_gold.sql` | `covered_universe`, `internal_flow_signal`, `materiality_flags`, `client_portfolio_exposure` |
| Doc intelligence | `01_demo1/02_doc_intelligence.py`, `03_load_doc_intelligence.sql`, `08_doc_intelligence_all.sql` | `doc_intelligence` (Vector Search + `ai_query`) |
| Notes + alert | `01_demo1/04_draft_and_alert.py`, `05_load_notes_alerts.sql` | `draft_notes`, `alerts` (Model Serving) |
| Coverage scorecard | `01_demo1/07_coverage_scorecard.sql` | `coverage_scorecard` (`ai_query` + `ai_analyze_sentiment`) |
| Genie | `01_demo1/06_build_genie_space.py`, `02_pivot/06_build_demand_genie.py` | Genie spaces |
| Star schema | `02_pivot/01_star_schema.sql`, `02_seed_dims.sql`, `03_seed_facts.sql` | **synthetic** `FactTrades`/`FactPositions`/`FactRevenue` + `DimAccount`/`DimInstrument`/`DimExchange` |
| Cross-sell | `02_pivot/04_crosssell_scorecard.sql` | `client_crosssell` (`ai_query` propensity) |
| Forecast | `02_pivot/05_demand_forecast.sql` | `product_demand_forecast` (`ai_forecast`) |
| Brief library | `02_pivot/07_brief_library.sql` | `brief_library` table + `briefs` volume |
| Governance + grants | `02_pivot/00_grants.sql`, `08_governance.sql` | UC masking/row-filter functions + SP grants |

All generation is **synthetic and in-workspace** (SQL on the serverless warehouse) —
no vendor feed, no cross-workspace path, no committed dataset. Re-running is safe
(`CREATE ... IF NOT EXISTS` / `OR REPLACE`; seeds use `INSERT OVERWRITE`).

## External dependencies (minimized + justified)

The **only** external source is **SEC EDGAR** (`05_ingest_sec.py`) — public 10-K/10-Q
filings, no authentication, no vendor licensing, downloaded once into a UC Volume and
then chunked/embedded in-workspace. It is used only for the "Coverage & filings"
augmentation layer.

- **It is optional.** Run setup with `RUN_SEC=0` to skip the EDGAR download and Vector
  Search entirely; the synthetic core (demand/flow, cross-sell, forecast, alerts,
  governance) rebuilds with **zero** external calls.
- Because the source is public and free, no Delta Sharing / vendor share is required
  to reproduce it; a fresh deployer with outbound internet regenerates it directly.

## Rebuild from scratch

```bash
APP_PROFILE=<profile> APP_CATALOG=<catalog> APP_SCHEMA=<schema> \
  APP_WAREHOUSE_ID=<warehouse_id> ../setup/setup.sh
```

Run `run_sql.py <file.sql>` to execute any single step by hand.
