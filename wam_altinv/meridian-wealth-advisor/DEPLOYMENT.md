# Deployment runbook — AWM Advisor (cloud-neutral)

## Overview

**Capture once, deploy anywhere.** The committed snapshot in
`resources/demo_snapshot/` is the canonical source of truth for replication.
A fresh clone with only a target CLI profile can bring up the full demo — app,
structured data, documents, and AI layer — on **any Databricks workspace
(AWS, Azure, or GCP)** using `bash scripts/deploy.sh --config deploy.config.<cloud>`.

All workspace-specific values live in a single `deploy.config.<cloud>` file.
No values are hardcoded in the scripts. Adding a new cloud target = one new
config file.

> The **Portfolio / Drift / Documents** screens work with just the data layer.
> **Advisor Chat** and **Agent Orchestration** need the Genie space and MAS
> endpoint (deploy steps `genie` and `mas`). The deploy script handles this
> gracefully — both features degrade to a disabled state and can be wired in
> after the interactive UI steps.

---

## 0. Pick or create a target config

Copy the annotated example and fill it in for your target workspace:

```bash
cp deploy.config.example deploy.config.<cloud>   # e.g. deploy.config.aws
```

Key variables (full reference in `deploy.config.example`):

```
CLOUD=aws                         # aws | azure | gcp
DATABRICKS_PROFILE=               # set in step 1
DATABRICKS_HOST=                  # workspace URL — set in step 1
SQL_WAREHOUSE_ID=                 # serverless SQL warehouse id
CATALOG=demo
SCHEMA=awm
BUNDLE_TARGET=dev
# … see deploy.config.example for full list
```

---

## 1. CLI profile walkthrough

If you don't already have a CLI profile for the target workspace, run the
setup helper to get the exact instructions printed for your config file:

```bash
bash scripts/deploy.sh --config deploy.config.<cloud> --setup-profile
```

This prints and exits (nothing is deployed). Follow the printed instructions:

```bash
# 1. Authenticate (browser SSO — host URL form varies by cloud; see Cloud gotchas below)
databricks auth login --host <workspace-url> --profile <name>

# 2. Confirm the profile is valid
databricks current-user me --profile <name>
```

Then open `deploy.config.<cloud>` and fill in:

```
DATABRICKS_PROFILE=<name>
DATABRICKS_HOST=<workspace-url>
CLOUD=<aws|azure|gcp>
```

The deploy script validates these three variables before doing any work.

---

## 2. (Source workspace only) Refresh the snapshot

> **Skip this step** if you are deploying the snapshot that is already committed
> to git. The committed `resources/demo_snapshot/` is sufficient for a clean
> deploy to any cloud.

To refresh the snapshot from the Azure source workspace (e.g. after data
changes or document updates):

```bash
bash scripts/export_demo.sh --config deploy.config.azure
```

This overwrites `resources/demo_snapshot/` in place — DDL, Parquet rows,
Volume documents, and the Lakebase dump. After running, `git diff` shows
exactly what changed. Commit the updated snapshot before deploying.

The snapshot layout:

```
resources/demo_snapshot/
  ddl/<table>.sql            # SHOW CREATE TABLE for all ~43 demo.awm tables
  parquet/<table>/*.parquet  # exact row data
  volume_files/source_docs/  # PDFs, transcripts, notes
  lakebase/app_dump.sql      # pg_dump of the app.* Postgres schema
  manifest.json              # table list, row counts, file checksums, capture metadata
  README.md                  # authority notes and refresh instructions
```

---

## 3. Deploy

Run the full orchestrator against your target config:

```bash
bash scripts/deploy.sh --config deploy.config.<cloud>
```

### What it does (ordered, idempotent steps)

| Step | What happens |
|---|---|
| `preflight` | `databricks current-user me`; confirms the target host matches the config |
| `catalog` | Creates `demo` catalog (with storage-root fallback for Default Storage workspaces) |
| `schema` | Creates `demo.awm` schema + `demo.awm.files` volume |
| `data` | Replays DDL from `resources/demo_snapshot/ddl/`, loads rows via staged Parquet |
| `docs` | Uploads `resources/demo_snapshot/volume_files/` to the target UC Volume |
| `grants` | Grants the app SP `USE_CATALOG` / `USE_SCHEMA` / `SELECT` |
| `app` | `databricks bundle deploy` + `bundle run app` |
| `vska` | Provisions Vector Search endpoint + 4 indexes + Knowledge Assistant |
| `lakebase` | Restores the Lakebase `app.*` schema from the snapshot dump |
| `genie` | Creates (or prompts for) the Genie space; writes `GENIE_SPACE_ID` back to config |
| `mas` | Runs `scripts/provision_mas.sh`; writes endpoint name to config; re-runs `app` to bind Genie + MAS |
| `verify` | Row-count + file-checksum check against `manifest.json` |

### Selective step execution

Run a single step or skip one:

```bash
# run only the data load
bash scripts/deploy.sh --config deploy.config.<cloud> --only data

# run everything except the AI layer
bash scripts/deploy.sh --config deploy.config.<cloud> --skip vska --skip genie --skip mas
```

### Grants chicken-and-egg

The app service principal only exists **after** the first `bundle deploy`.
On a brand-new workspace the `grants` step will warn that no SP was found.
After the first deploy completes, re-run:

```bash
bash scripts/deploy.sh --config deploy.config.<cloud> --only grants
bash scripts/deploy.sh --config deploy.config.<cloud> --only app
```

### Genie and MAS provisioning

The `genie` step will prompt you to paste a `GENIE_SPACE_ID` if one isn't
already set in the config (create the space in the Databricks UI → Genie →
New space, pointed at `demo.awm`, then copy the ID from the URL).

The `mas` step runs `scripts/provision_mas.sh` to provision the Multi-Agent
Supervisor (Agent Bricks) endpoint automatically — no UI steps required. The
script writes the resulting endpoint name to the config and re-runs the `app`
step to bind Genie + MAS.

---

## 4. Verify

The deploy script's final `verify` step runs automatically. You can also
re-run it independently at any time:

```bash
bash scripts/deploy.sh --config deploy.config.<cloud> --only verify
```

This checks row counts and file checksums against `manifest.json`. A passing
verify confirms the structured data and documents landed correctly.

After the automated check, complete the **Browser acceptance gate** below to
confirm the full app stack is working end-to-end.

---

## 5. Teardown

Default teardown drops `demo.awm` schema only (never the shared `demo`
catalog):

```bash
bash scripts/teardown.sh --config deploy.config.<cloud>
```

Flags to remove the heavier / shareable resources:

```bash
# Also remove MAS endpoint + Vector Search indexes/endpoint (Genie + KA: delete in UI)
bash scripts/teardown.sh --config deploy.config.<cloud> --drop-ai

# Also drop the Lakebase app.* schema
bash scripts/teardown.sh --config deploy.config.<cloud> --drop-lakebase

# Also destroy the Databricks App (bundle destroy)
bash scripts/teardown.sh --config deploy.config.<cloud> --destroy-app

# Full teardown: everything
bash scripts/teardown.sh --config deploy.config.<cloud> \
  --drop-ai --drop-lakebase --destroy-app
```

All teardown operations are `IF EXISTS`-safe and idempotent.

---

## Cloud gotchas

The `export → snapshot → deploy → teardown` path is **identical on all three
clouds**. The small set of differences below are isolated to the
`deploy.config.<cloud>` file and a documented preflight check:

| Concern | AWS | Azure | GCP | How the tooling handles it |
|---|---|---|---|---|
| Workspace host URL form | `<dep>.cloud.databricks.com` | `adb-<id>.<n>.azuredatabricks.net` | `<id>.gcp.databricks.com` | Value lives in `DATABRICKS_HOST`; never derived in scripts. |
| Catalog storage root | metastore default; may need explicit root on Default Storage | same | same | Storage-root fallback handles all three automatically. |
| Foundation Model / embedding endpoint availability | `databricks-gte-large-en`, `databricks-claude-sonnet-4-5` available | same names | verify availability per region | Endpoint names are config vars; deploy preflight checks they exist and warns if not. |
| Lakebase availability | GA | GA | verify enabled in target region | Preflight probes `postgres list-branches`; if absent, prints how to provision or skip Lakebase. |
| MAS (Agent Bricks) availability | scripted via `provision_mas.sh` | scripted via `provision_mas.sh` | verify feature enabled | Provisioned automatically; preflight warns if the Agent Bricks feature is unavailable in the target workspace. |

> **GCP note:** GCP is first-class in the design but requires a live smoke-test
> (preflight passes, endpoints resolve, Lakebase reachable) before claiming
> end-to-end support — embedding/FM endpoint and Lakebase regional availability
> are the realistic failure points.

---

## Browser acceptance gate

After `bundle run app`, open the app URL and verify end-to-end:

1. **Advisor picker** — both advisor books load without error.
2. **All 6 pixel-target screens** (in PRD order): SS6 Household Overview,
   SS4 Portfolio Detail, SS3 Holdings & Allocation, SS1 Client Profile,
   SS2 Clause Intelligence, SS5 Agent Orchestration.
3. **3 derived screens**: Insights, Activities, Reports (saved-report gallery
   loads from `gold_app_saved_reports`).
4. **Cascade replay** — household → client → portfolio drill-down works for all
   6 households.
5. **Clause approval** — approve/reject a trust clause; verify the activity log
   updates.
6. **Advisor Chat trust/estate question** — ask a question whose answer is only
   in the trust documents (e.g., "What are the spendthrift and distribution
   provisions in the Miller Irrevocable Trust Agreement?"). The response must
   include a **source citation** (`doc_uri` from `vs_trust_docs`) — this proves
   the KA knowledge source landed correctly.
7. **Screenshot parity** — spot-check the 6 PRD mockups side-by-side with live
   screens to confirm no layout regressions.

---

## Troubleshooting notes (from this deployment)

- **Build fails, `INSUFFICIENT_PERMISSIONS` on demo.awm.\*** → app SP missing
  `SELECT`; do step 4, then `bundle run app`.
- **Build fails, `TS2352` in DocumentsPage** → the committed `appKitTypes.d.ts`
  was stale. `change_pct`/`covenant_value` in `gold_app_company_fundamentals` are
  STRING ('-5.8%', '1.0x'); the BDC table's `covenant_value` is NULL/VOID, so the
  UNION is STRING. Regenerate types: `npx appkit generate-types . client/src/appKitTypes.d.ts a51cce403d44980c --no-cache`.
- **Build fails, `TEMPORARILY_UNAVAILABLE … disposition INLINE`** → transient
  warehouse throttling during typegen; appkit caches successes on the app
  compute, so just re-run `bundle run app` (it converges).
- **App boots then 502, `ConfigurationError: Missing required resources
  genie_space`** → the genie plugin enforces its resource at startup; either
  provide `genie_space_id` or keep `genie()` disabled in `server.ts`.
- **`portfolio-chat upstream error 404 ENDPOINT_NOT_FOUND`** → expected until the
  MAS endpoint (step 7) exists; non-fatal, core app keeps serving.
