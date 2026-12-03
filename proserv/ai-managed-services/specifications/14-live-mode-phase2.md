# 14 — Live Mode: Phase 2 Status & Resume Plan

**Status: PARKED (phase 2).** The published demo is demo mode only. Live mode is built and tested as a
separate, stopped stack. Nothing in it runs unless someone starts it.

## 1. How the demo is protected

| Risk | Protection |
|---|---|
| Demo shows live data or UI | Separate app (`dbgen-sdi-d849bb`) with no `APP_MODE` setting → `mode: demo`. Every live UI element (header badge, scan chips, Live operator tools) is gated on `mode === 'live'`. `/api/mode` returns no scenarios in demo. The live API routes are not registered in demo. |
| Live jobs write demo data | Live has its own schema, volume, pipeline, job and Lakebase database. `advance_day.py` refuses to write to the demo volume. |
| Shared pipeline SQL changes demo output | Both pipelines read the same `transformations/` folder (parameterized by `raw_root` / `cache_table`). After the last SQL change, live day 0 (a copy of the demo data) was md5-identical to demo gold on all 5 gold tables. **Rule: any phase-2 SQL change must pass this md5 check before upload** (§4). |
| Background load on shared compute | The live app is **STOPPED** and the live job schedule is **PAUSED**. The poller only exists inside the live app. |
| Deploy scripts touch the demo's Lakebase role | The grant script no longer reassigns other apps' roles unless `REASSIGN_STALE_SP=1`. **Never set it on the shared branch.** |

Shared code that does run in demo mode (verified working on 2026-11-05):
- Findings matched on `finding_key`.
- The `finding_events` table (truncated on Reset).
- The `sync_state.scan_ts` column.

These are output-neutral for the demo.

**Before presenting the demo:** Admin → Reset → "Zero state: ready to demo". The demo currently holds test state from
the last session.

## 2. What exists (built and verified)

- **Live stack:** all `_d849bb` resources are in `resources.json` → `created_resources.live`.
  - schema `vantage_live_d849bb`
  - pipeline `2bed4dab-…`
  - job `619115490489074` (advance_day → portfolio_scan → freeze_narratives)
  - Lakebase database `dbgen_sdi_live_d849bb`
  - app `dbgen-sdi-live-d849bb`
  - 2 Genie spaces
  - metric view
- **State model:**
  - Stable `finding_key` per finding.
  - `app.finding_events` scan history.
  - Reconcile at boot, on a poller, and after a run.
  - Decisions survive scans; findings are never auto-resolved.
  - A finding re-opens only on a severity change or a new client.
  - Clients dropping out → `changed`; zero clients → no row, shown as "Not seen in latest scan".
- **Live UI:** header badge, New / Changed / Not-seen chips, and Admin Live operator tools.
- **Verified over 10 simulated days:** decisions held, events were written, and a finding appeared and dropped out
  as expected.

## 3. What is scaffolding (not product)

- `data_generation/advance_day.py` and its scenarios. They are hard-wired to the synthetic clients (CLT-06, CLT-08)
  and the generator's behaviour model.
- The Admin scenario picker, **Advance one day** and **Reset live to day 0**.
- Seeding live from the demo parquet.
- `scan_metadata` (the scan clock) written by the simulator.
- Detection thresholds tuned on synthetic data.

## 4. Resume checklist (in order)

**Step 0 — Restart safely**
1. Run `npm ci --include=dev` in `app/`.
2. Run the md5 demo-safety check before any SQL change. It compares demo vs live gold for `gold_findings`,
   `gold_remediation_paths`, `gold_client_scorecard`, `gold_insights` and `gold_finding_root_causes`, using
   `md5(to_json(sort_array(collect_list(to_json(struct(*))))))`. Live must first be reseeded: job run with
   `mode=seed`.
3. Start the live app with `databricks apps start dbgen-sdi-live-d849bb`, or redeploy with
   `ENV_FILE=.env.live bash scripts/deploy.sh`.

**Step 1 — Separate product from simulator**
1. Add a `LIVE_SIMULATOR` setting, off by default. When off, Admin shows Run scan now, schedule and scan history.
   When on, it adds the scenario tools. The server rejects simulator routes when it is off.
2. Add a `simulate` job parameter. If false, skip `advance_day`, using a condition task.
3. Decide the source of the scan clock for real data: run time, latest event timestamp, or written by ingestion.
   The recommendation is the latest event timestamp. Then replace the `scan_metadata` file dependency in
   `01_silver.sql`.

**Step 2 — Input data contract**
Write `specifications/15-input-data-contract.md`. For every dataset the pipeline reads (incidents,
incident_activity, interactions, clients, contracts, analysts and utilization, architects, engagements and quarterly
P&L, ARR, rate card, client managers, config, scan clock), document:
- columns, types, grain and keys;
- whether it's required or optional;
- which findings depend on it;
- the likely source system;
- a validation query.

**Step 3 — Remove simulator-shaped assumptions in silver** (each one gated by the md5 check)
1. Incident "latest version" currently prefers the `resolved` row. Real CDC needs an `updated_ts`, using AUTO CDC.
2. `read_files` on parquet should become streaming bronze from Lakeflow Connect or Auto Loader.
3. Reference datasets should become slowly-changing tables with effective dates where history matters (contracts).

**Step 4 — Real ingestion**
1. Build Lakeflow Connect, or landing-zone ingestion, for the contract's datasets into the live schema.
2. Run the live job on a schedule (un-pause it).

**Step 5 — Calibrate on real data** (not to produce demo outcomes)
1. Review the detection rules in `config/detection_rules` against the customer's distribution.
2. Review the FND-01 baseline method. Today it is the *current* practice median + 0.8, so at most ~half the clients
   in a small practice can qualify. Option: a fixed historical baseline. Decide on real data.
3. FND-03 sits on its threshold on the synthetic data. Real data decides whether it needs hysteresis.

**Step 6 — Live consumption surfaces (optional)**
1. Decide whether live needs the AI/BI dashboard. Ask Genie in live already uses the live Genie spaces (the
   Supervisor was retired, spec 05).
2. Update `architecture.md` with the live ingestion path.

**Step 7 — Verify**
1. Repeat the verification list in spec 13 (Live mode section) on real data.
2. Repeat the demo md5 check and the demo Reset → zero state.

## 5. Operational notes

- **Deploy:** `ENV_FILE=.env.live bash scripts/deploy.sh`. psql is not installed here, so the scripted grant step
  warns. Database grants for a new app SP were applied with a short psycopg script: the GRANT statements only, for
  that SP, on that database.
- The live app's Postgres role needs `USAGE` and `ALL` on the `app`, `appkit` and `drizzle` schemas. The demo role
  needed the same grants after the migration added tables (applied 2026-10-28).
- `deploy.sh` calls helper scripts through `bash` (the sandbox filesystem blocks running scripts directly).
