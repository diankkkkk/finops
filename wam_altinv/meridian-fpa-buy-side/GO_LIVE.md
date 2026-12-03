# GO_LIVE.md — runbook to take Meridian live (once the catalog exists)

Everything is authored, verified offline, and committed locally on branch
`build/meridian-fpa-demo`. The ONLY blocker is creating the `meridian_fpa` catalog on
`fevm-serverless-stable-bwlw4h`. This runbook is the exact sequence to go live.

## 0. Unblock: create the catalog
FEVM grant `019fa4fb-9ed8-7679-b9cd-898dd827b6c8` (external_data_source → CREATE CATALOG) was
approved but propagation to the metastore lagged. A background monitor retries:
```
databricks catalogs create meridian_fpa \
  --storage-root "s3://fevm-shared-root-bucket-useast1/nvirginia-prod/3772812300652260/meridian_fpa" \
  --profile meridian
```
If it never propagates, create catalog `meridian_fpa` in the **UI** (Catalog → Create, Default
Storage) and `GRANT ALL PRIVILEGES ON CATALOG meridian_fpa TO \`soheyl.rafi@databricks.com\`;`.
Fallback: use a schema in `serverless_stable_bwlw4h_catalog` and set `MERIDIAN_CATALOG` to it.

## 1. Load data  (Phase 1 finish)
```
.venv/bin/python src/load_to_uc.py --profile <your-profile> --warehouse <your-warehouse-id> \
    --catalog meridian_fpa --schema core
```
Verify: `SELECT count(*) FROM meridian_fpa.core.fact_gl` = 2700.

## 2. Semantic layer + reforecast + narratives  (Phases 2 & 5)
```
.venv/bin/python src/run_sql.py sql/01_semantic_layer.sql --profile <your-profile> --warehouse <your-warehouse-id> --catalog meridian_fpa --schema core
.venv/bin/python src/run_sql.py sql/02_reforecast.sql      --profile <your-profile> --warehouse <your-warehouse-id> --catalog meridian_fpa --schema core
.venv/bin/python src/run_sql.py sql/03_ai_narratives.sql   --profile <your-profile> --warehouse <your-warehouse-id> --catalog meridian_fpa --schema core
```
Verify KPIs vs. the reconciliation report: `v_expense_ratio_quarterly` → 2026-Q1 ≈ 50.4 bps,
2026-Q2 ≈ 54.5 bps; `SELECT * FROM fn_qoq_waterfall('2026-Q1','2026-Q2')` sums to the move;
`fact_reforecast` is non-empty (ai_forecast ran).

## 3. Genie space + benchmark  (Phase 3)
```
.venv/bin/python src/setup_genie.py create --warehouse <your-warehouse-id>
# → note the space_id, put it in app.yaml (MERIDIAN_GENIE_SPACE_ID) and databricks.yml
.venv/bin/python src/setup_genie.py benchmark --space <space_id>
```
Gate: aim 20/22+; iterate INSTRUCTIONS in setup_genie.py if any fail. Grades →
`data/output/genie_benchmark_grades.json`.

## 4. Agent  (Phase 6)
Create a Supervisor Agent (MAS) combining the Ask Meridian Genie space + UC functions
`fn_expense_ratio_bps`, `fn_qoq_waterfall` as tools (grant EXECUTE to the agent SP). Wire its
endpoint into `MERIDIAN_AGENT_ENDPOINT`. The Autonomous Finance view already renders proposals;
point `/api/agent/proposals` at the endpoint.

## 5. Build frontend + deploy app  (Phases 4 & 7)
```
cd app/frontend && npm install && npm run build   # outputs to static/ (NOT dist/)
cd ../.. && databricks bundle deploy -t dev -p meridian
databricks bundle run meridian_fpa_app -t dev -p meridian
databricks apps get meridian-fpa --profile <your-profile>   # get URL
```
Or the whole thing: `PROFILE=meridian ./build.sh`.

## 6. Verify + screenshot  (Phase 7 gate)
- `databricks apps logs meridian-fpa` → "App started successfully"
- Load the URL; click each of the 7 views; confirm live data + glass-box SQL.
- Screenshot each view; confirm the arc reads end to end (DEMO_SCRIPT.md).

## Verified facts (don't re-discover)
- **MCP databricks tools are pinned to DEFAULT profile (wrong workspace)** — use REST + CLI
  with `--profile meridian` for everything on the target.
- Warehouse id `<your-warehouse-id>` (Serverless Starter, running).
- Foundation model for narratives: `databricks-claude-sonnet-4-6` (confirmed present).
- ai_forecast needs `observed => TABLE(...)`, Pro/Serverless SQL, outputs `{col}_forecast/_upper/_lower`.
- Apps upload excludes `dist/`, `node_modules/`, `.venv/` → frontend builds to `static/`.
- I am in workspace group `admins` but NOT `metastore_admins`; catalog create is metastore-gated.
