# CONTACT — fi-research (Fixed Income Research · WAM / Alt Inv)

---

## 1. Primary Owner & Point of Contact

| Field | Value |
|---|---|
| **Builder / Submitter** | Michael Harrington |
| **Email** | michael.harrington@databricks.com |
| **GitHub handle** | [MikeHarrington15](https://github.com/MikeHarrington15) |
| **Repo** | [github.com/MikeHarrington15/dais-pm-workflow](https://github.com/MikeHarrington15/dais-pm-workflow) |

Michael is the sole named builder in the repository. No additional co-owners or secondary contacts are recorded; the owner identity is captured in the repo-root `.demo-meta.yaml` and the GitHub repo owner.

---

## 2. Demo Identity

| Field | Value |
|---|---|
| **Demo ID** | `fi-research` |
| **Full app name** | `fi-research-intel` (Databricks App bundle name) |
| **Sub-industry** | `wam_altinv` — Wealth & Asset Management / Alternative Investments |
| **Use case** | Fixed Income Research |
| **Pain point addressed** | Siloed workflows on quant research teams |
| **Data sources** | Credit spreads (FRED), company filings (SEC EDGAR), FOMC minutes, internal model results |
| **Stated outcome** | Per-issuer research cycle cut from ~2 weeks to minutes; NLP factor model (Sharpe 0.978 vs. signal-free baseline) flags the downgrade ~2 quarters early |

---

## 3. Live Workspace & Key Asset Coordinates

The demo is deployed to a dedicated workspace. These coordinates are needed to reach the running demo or reproduce it. `${WORKSPACE_HOST}` below = your deployed workspace URL (e.g. `https://<workspace>.cloud.databricks.com`); substitute it to open a link.

| Asset | Value / Link |
|---|---|
| **Workspace** | `fevm-state-street-demo` · `${WORKSPACE_HOST}` |
| **Databricks CLI profile** | `state-street-demo` |
| **UC namespace** | `state_street_demo_catalog.fi_demo` |
| **SQL Warehouse** | [`747ac11320499d14`](${WORKSPACE_HOST}/sql/warehouses/747ac11320499d14) |
| **Deployed app URL** | [fi-research-intel-7474659550336318.aws.databricksapps.com](https://fi-research-intel-7474659550336318.aws.databricksapps.com) |
| **Genie Space** | [`01f15fb7655a1699b6e2350fdb5f4f07`](${WORKSPACE_HOST}/genie/rooms/01f15fb7655a1699b6e2350fdb5f4f07) |
| **Knowledge Assistant endpoint** | `ka-7b4bb194-endpoint` |
| **MAS Supervisor endpoint** | `mas-188bcafe-endpoint` |
| **Consolidated Dashboard** | [`01f15fbda78819d9a3b72b809bd1803f`](${WORKSPACE_HOST}/sql/dashboardsv3/01f15fbda78819d9a3b72b809bd1803f) |
| **MLflow Experiment** | [`4330284198004323`](${WORKSPACE_HOST}/ml/experiments/4330284198004323) |
| **UC Champion Model** | `state_street_demo_catalog.fi_demo.fi_altsig_factor_model` @ `Champion` |

> **Note:** Demo identity is recorded in the repo-root `.demo-meta.yaml`. The live coordinates above are sourced from `ASSETS.md`, `app/databricks.yml`, `app/client/src/lib/assets.ts`, and `data/config.py`.

---

## 4. Maintenance Expectations

The following reflects what is documented in the repo itself (`NEXT_STEPS.md`, `data/README.md`, `ASSETS.md`). No formal SOP document is present in the repository; the statements below are grounded only in what the repo files say.

### 4.1 Current Build State (as of last repo update: 2026-06-05)

| Layer | Status |
|---|---|
| Data foundation (D1–D11, 48 Delta tables) | ✅ Complete — 105/105 story-checks green |
| Agent layer (Genie, KA, MAS, Dashboard) | ✅ Complete — acceptance-passed |
| MLflow artifacts (AltSig factor sweep, 72 runs) | ✅ Complete |
| Databricks App (`fi-research-intel`) | ✅ Scaffold deployed and running; all 4 screens built (`research`, `sentinel`, `altsig`, `construction`) |
| DABs packaging (Lakeflow job for data pipeline) | ⚠️ Not yet done — noted as a post-D11 enhancement in `data/README.md` |

### 4.2 Known Limitations & Deferred Work

The following items are explicitly flagged as incomplete or deferred in the repo — a reproducing agent should be aware of them:

- **DABs data pipeline packaging:** The data pipeline is not yet wrapped in a `databricks.yml` bundle with a Lakeflow job. Migration to a new workspace currently requires manually re-running fetchers and all `data/sql/d*.sql` files in order (see `data/README.md` §"Migrating to a new workspace").
- **`DEMO_AS_OF` re-anchoring:** The `DEMO_AS_OF` parameter shifts "today" and the fresh-escalation window, but the historical event windows (Boeing door-plug 2024-Q1, fallen-angel 2025-Q3) are fixed literals. Full relative re-anchoring is a post-D11 enhancement.
- **Research memory enrichment (Screen 1):** Only Boeing is strongly engineered as a deteriorating issuer; the doc's "wow query" expects three. A denormalized `gold_research_briefing` view with ranked columns is noted as a polish item.
- **Superseded dashboards:** Four earlier API-built per-screen dashboards (`01f15fbc1a34…` and three others) are superseded by the consolidated dashboard and are safe to delete but have not been removed.
- **Stress factor decomposition (Screen 4):** Finer per-position stress attribution and turnover reconciliation (12% actual vs. 6.2% in documentation) are noted as polish items.

### 4.3 Reproducing the Demo in a New Workspace

Per `data/README.md`:

1. Set environment variables or edit `data/config.py`:
   ```
   FI_CATALOG, FI_SCHEMA, FI_WAREHOUSE_ID, FI_PROFILE, FI_DEMO_AS_OF, FI_START_DATE
   ```
2. Re-run the external data fetchers:
   - `data/fetch_fred.py` (macro/spread data)
   - `data/fetch_fomc.py` (FOMC minutes)
   - `data/fetch_edgar.py` (SEC EDGAR filings — ~30 min, uses declared User-Agent)
   - `data/gen_synthetic_ba_docs.py` (synthetic forward documents)
3. Run all `data/sql/d*.sql` files in phase order (D1 → D2 → … → D10), verifying each `dN_story_checks.sql` is green before proceeding.
4. Validate the full gate: `bash data/run_all_checks.sh` (target: 105/105 green).
5. Deploy the app: `databricks bundle deploy` from `app/` using the target workspace profile.

### 4.4 Ongoing Maintenance Expectations

No formal rotation or SLA is documented in the repository. Based on repo content:

- The demo targets a specific named workspace (`fevm-state-street-demo`). Workspace-level credential or endpoint changes (KA, MAS, Genie) will require updates to `app/databricks.yml` and `app/client/src/lib/assets.ts`.
- All data generators are idempotent (`CREATE OR REPLACE` / `IF NOT EXISTS`) and re-runnable without side effects.
- The `ASSETS.md` file is designated the single source of truth for asset IDs and links; the maintenance rule stated there is: *"whenever a new asset is created, add a row here in the same change."*
- The repo contains a `.demo-meta.yaml` (demo identity) but no automated refresh job or documented review cadence. Any SA picking up this demo should contact **michael.harrington@databricks.com** for current status before running it with a customer.

---

## 5. Quick-Reference Checklist for a New SA

- [ ] Confirm workspace `fevm-state-street-demo` is accessible and credentials are valid
- [ ] Verify KA endpoint `ka-7b4bb194-endpoint` and MAS endpoint `mas-188bcafe-endpoint` are running
- [ ] Confirm Genie space `01f15fb7655a1699b6e2350fdb5f4f07` is reachable
- [ ] Run `bash data/run_all_checks.sh` and confirm 105/105 green
- [ ] Open the deployed app and confirm all four screens load without errors
- [ ] Review `NEXT_STEPS.md` for any items added since this document was written
- [ ] Contact michael.harrington@databricks.com with any questions before customer-facing use