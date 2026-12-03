# AFC Suite — Setup, Data Reproducibility & Teardown

The AFC Suite demo is a Databricks Asset Bundle. A fresh workspace rebuilds the
entire demo — all data, grants, and resources — from this repository. Nothing is
copied from another workspace and no dataset is hand-loaded. Every step below is a
**visible bundle job** (`databricks bundle run <job>`); there are no hidden local
scripts in the critical path.

## Prerequisites

- A current Databricks CLI configured with a profile for the target workspace.
- Unity Catalog enabled, plus serverless SQL / jobs compute.
- Write access to the destination catalog + schema (see **Schema layout** and
  **App service-principal access** for exactly what the deploy identity and the app
  service principal each need).

## Schema layout — one provided schema

The workspace **provides** the catalog and the single writable schema; the demo does
**not** create either, and it cannot create more schemas. The suite addresses tables
through one resolver (`agent_framework.schema`) with `schema_mode=single`: every logical
schema folds into that one physical schema, the logical name becoming a table-name
prefix. So `silver.customers` is physically `<demo_schema>.silver_customers`,
`gold.alerts` → `gold_alerts`, `investigations_demo.transactions` → `inv_transactions`,
`agent_ledger.agent_summary` → `agent_ledger_agent_summary`, the Lakebase mirror
`agent_ledger_pg.*` → `pg_*`, and so on.

Target (`demo/databricks.yml`):

| Target | Catalog | Schema | Notes |
|---|---|---|---|
| `fins-demo` | `bank_pmt` | `anti_financial_crime_suite` (`schema_mode=single`, provided) | one writable schema; the app (`anti-financial-crime-suite`) already exists and is bound, not created |

## 1. Deploy the bundle

```bash
databricks bundle deploy -t <target> -p <profile>
```

Deploy builds the wheels and creates the bundle-managed resources — the app, jobs,
serving/transcription endpoints, SQL warehouses, dashboards, and Lakebase instances
— from `demo/resources/*.yml` and `demo/payment_network/resources/*.yml`.

**Binding an existing app (fins-demo).** The FINS workspace already has the app
(`anti-financial-crime-suite`), so it is bound once, not created:

```bash
databricks bundle deployment bind afc_demo_onboarding anti-financial-crime-suite -t fins-demo --auto-approve
```

## 2. Run setup (regenerates all data + grants)

```bash
databricks bundle run afc_demo_setup -t <target> -p <profile>
```

The `afc_demo_setup` job (`demo/resources/onboarding_setup_job.yml`) runs, in order:
catalog check (a no-op — the catalog is provided) → DDL (all governed tables, folded
into the one schema with layer prefixes) → reference-list seed → risk-model register +
serve → `configure_demo` (publishes the framework/KYC/risk wheels to the `gold_artifacts`
Volume and grants the app service principal its object-level access) → `bootstrap_ledger`
(Agent Ledger Lakebase + synced tables + Vector Search + Genie). Safe to re-run.

## 3. Deploy the app

```bash
databricks bundle run afc_demo_onboarding -t <target> -p <profile>
```

Deploy the app **through the bundle** so it receives its `config.env` (catalog,
`SCHEMA_MODE`, `DEMO_SCHEMA`, endpoints, Genie ids). A bare `databricks apps deploy
--source-code-path …` ships the code without that env and the app exits with
`boot: CATALOG env var is required`.

## 4. Seed the scenes + populate analytics

Each is its own job — nothing is a hand-run local script:

```bash
databricks bundle run afc_demo_investigation_seed  -t <target> -p <profile>   # Scenes 7-8 investigation world + enrichment
databricks bundle run afc_demo_reporting_seed       -t <target> -p <profile>   # Scene 9 SAR + examiner share
databricks bundle run afc_demo_ledger_demo_records  -t <target> -p <profile>   # Scenes 11-12 Agent Ledger backlog
databricks bundle run afc_demo_monitoring           -t <target> -p <profile>   # Scenes 5-6 monitoring queue + model
databricks bundle run afc_insights_data_setup       -t <target> -p <profile>   # Scene 13 Insights dashboard data
databricks bundle run afc_demo_link_trace_locations -t <target> -p <profile>   # Live MLflow UC traces (see below)
```

**MLflow UC trace locations (`afc_demo_link_trace_locations`).** MLflow 3 binds an experiment to one UC
trace location, and *creates the trace tables as the caller* — the app SP, which may lack `CREATE TABLE`.
This job performs the link as the **deploy identity** (which owns the tables it creates), then grants the
app SP `SELECT`+`MODIFY` so at runtime the app only appends spans (no `CREATE TABLE`). It is idempotent
(skips an already-linked experiment). Because a UC location can only be linked to an *empty* experiment,
the investigation experiment uses a distinct `…-uc` name; onboarding reuses its already-linked experiment.
Run it before driving live onboarding/investigation traffic. The app's `setup_mlflow_tracing` attaches to a
pre-linked experiment without re-linking, so live traces flow into `audit_demo_kyc_otel_spans` /
`inv_demo_inv_otel_spans`, and `afc_demo_agent_ledger_extract` (auto-triggered when all onboarding lanes
complete) builds the ledger from them.

The seed jobs run their SQL through the SQL warehouse via the Statement Execution API
(`agent_framework.sql.run_query`) — no notebook-cell state, transparent per-statement
failures, and no local Databricks-CLI dependency, so they run identically on your
laptop and inside a job cluster.

**Compute note — Lakebase-sync jobs.** `afc_demo_agent_ledger_setup` (run by `afc_demo_setup`'s
`bootstrap_ledger`) and the monitoring `setup_lakebase_projection` task build UC→Postgres synced
tables and then block for minutes on the initial sync. Run these on a **classic single-node cluster**,
not serverless: the serverless notebook stuck-execution monitor treats the long synchronous wait as an
unresponsive kernel and kills the run. `afc_demo_agent_ledger_setup` already declares such a cluster.

### Scene 4 — Screening (Payment Network)

The screening scene reads a live payment stream from a **separate** Lakebase project
(`afc-screening-rt`, its own Postgres database `afc_demo`), not the Unity Catalog schema. It is set up
in its own order (the bundle creates the Lakebase instance; these notebooks provision the database,
roles and data inside it, then the RTM stream fills it):

```bash
# 1. Create the afc_demo Postgres DB + tables on afc-screening-rt (demo/payment_network/notebooks/).
#    Pass --schema-mode single --demo-schema so the checkpoint lands in the provided schema's volume.
python3 demo/payment_network/notebooks/setup_lakebase.py --profile <profile> \
    --checkpoint-catalog <catalog> --schema-mode single --demo-schema <demo_schema>
# 2. Grant the app SP its Postgres role (pass the real app name)
python3 demo/payment_network/notebooks/lakebase_grant.py --profile <profile> --app-name <app-name>
# 3. Seed subject/reference rows
python3 demo/payment_network/notebooks/seed_subject.py --profile <profile>
# 4. Start the continuous RTM payment stream (writes payments_live)
databricks bundle run afc_demo_payment_network_rtm -t <target> -p <profile>
```

The RTM job's Structured Streaming checkpoint is single-mode-aware (it lands in the physical schema's
`gold_artifacts` Volume when `schema_mode=single`). The three setup notebooks are Postgres-side and
still CLI-driven; converting them to SDK-backed jobs (as the investigation/reporting seeds are) is the
way to make this scene one-command.

## 5. One-time bootstraps (emit an id you wire back)

These create a workspace artifact whose id is then set on the app; they are explicit
setup steps, not data seeds:

- **Genie space** — `python3 demo/investigation/seed/setup_genie.py --profile <profile>
  --catalog <catalog> --warehouse-id <id>` prints an `INV_GENIE_SPACE_ID`; set it as
  `var.investigation_genie_space_id` and redeploy so the "Ask the Ledger" panel lights
  up. (Creating a Genie space is not yet a first-class bundle resource.)
- **Rich evidence artifacts (optional)** — `demo/investigation/seed/generate_evidence_artifacts.py`
  replaces the seeded `.txt` evidence with PDF/image/audio exhibits. It needs
  `reportlab`/`pymupdf`/`pillow` locally; the click-to-source evidence viewer works with
  the seeded text without it.

## Data reproducibility

All demo data is **synthetic and regenerated by jobs in this repo** — never copied
from another workspace.

| Dataset | Regenerated by |
|---|---|
| Catalog + all governed tables, constraints, views | `afc_demo_setup` → `create_catalog.py`, `demo/notebooks/generated/01–03_*.py` |
| Reference / screening lists | `afc_demo_setup` → `data_model/notebooks/seed_reference_tables.py` |
| Narrative customers, KYC UC functions, wheels, grants | `afc_demo_setup` → `demo/notebooks/setup.py` |
| Investigation world (Scene 4), deterministic (`SEED = 20260907`) | `afc_demo_investigation_seed` |
| Reporting / SAR tables + examiner Delta Share (Scene 5) | `afc_demo_reporting_seed` |
| Agent Ledger demo backlog | `afc_demo_ledger_demo_records` |
| Relationship monitoring queue + model (Scenes 5–6) | `afc_demo_monitoring` |
| Insights management snapshot (Scene 13) | `afc_insights_data_setup` |
| MLflow UC trace tables (`*_otel_spans/logs`) + experiment links | `afc_demo_link_trace_locations`, then live app traffic |
| Live Agent Ledger (from onboarding traces) | `afc_demo_agent_ledger_extract` (auto-triggered on lane completion) |
| Payment stream (`payments_live` → `silver.payment_messages`) | `demo/payment_network/pipeline.py` |

Re-runnability: every seed clears before it writes (`CREATE OR REPLACE`, `INSERT
OVERWRITE`, or a scoped `DELETE` of the exact rows it re-inserts), so re-running
replaces rather than duplicates.

## App service-principal access

The app runs as its own service principal (SP) and reaches all data + compute as that
SP — never as the end user. Its access is provisioned redeployably:

- **Declared in the bundle** (`demo/resources/onboarding_app.yml`): `CAN_QUERY` on the
  model + transcription endpoints, `CAN_USE` on the onboarding warehouse,
  `CAN_CONNECT_AND_CREATE` on the Agent Ledger Lakebase.
- **Granted by `afc_demo_setup` → `configure_demo`**: the deploy identity **owns the
  objects it creates but has no `MANAGE` on the provided schema**, so the app SP is
  granted at **object level** (owner-grantable): `SELECT` on every table, `MODIFY` on the
  writable gold + trace + investigation + reporting tables, `EXECUTE` on the UC functions,
  `READ VOLUME` on the volumes.
- **Lakebase Postgres grants** (`afc_demo_agent_ledger_setup` + `afc_demo_link_trace_locations`):
  the app SP gets a Postgres role plus `USAGE`/`SELECT` on the synced `agent_ledger_pg`/`monitoring_pg`
  schemas, `CREATE ON DATABASE databricks_postgres` (the app builds its own `risk_model` read-model
  projection for Risk Engine case search), and `SELECT`+`MODIFY` on the MLflow trace tables it exports to.

### Locked-down-metastore caveats

Three capabilities live above the schema and cannot be granted by an owner who lacks
metastore/schema `MANAGE` (the deploy identity owns what it creates but does not own the
provided schema). The suite issues each best-effort and **fails loud** with the
exact remediation, so setup stays green and every scene that does not depend on the
capability still runs. To enable them, a metastore/schema admin runs the named grant:

| Capability | Symptom if absent | Admin action |
|---|---|---|
| App SP `CREATE TABLE` on the schema | Only needed if the trace tables are *not* pre-linked — the app would then fail to create them and fall back to experiment-only tracing. `afc_demo_link_trace_locations` avoids this by creating+linking the tables as the deploy identity and granting the SP `MODIFY`, so live traces work without this grant. | `GRANT CREATE TABLE ON SCHEMA <catalog>.<schema> TO <app-sp>` (only if not using the link job) |
| Deploy identity `CREATE SHARE` on the metastore | the OCC examiner Delta Share is skipped (SAR filing scene still works) | run `setup_reporting.py --share` as an admin, or grant `CREATE SHARE` |
| Account-admin SP-secret mint | live Agent Ledger extraction can't obtain an M2M token (the seeded ledger backlog does not need it) | an account admin mints an SP OAuth secret into the `agent-ledger` secret scope |

## Application authentication model

- Unity Catalog tables/volumes, the SQL warehouses, the model-serving endpoints, and
  the Genie space are all reached with app-level SP credentials (the grants above). The
  Agent Ledger reads its Lakebase Postgres as the app SP via per-connection OAuth.
- The app does **not** declare `user_api_scopes` and no data access depends on the end
  user's identity. The single on-behalf-of-user path is `/current-user`
  (`X-Forwarded-Access-Token`), used only to show the signed-in name, falling back to
  the app SP.

## Teardown

```bash
# 1. Remove bundle-managed resources (jobs, endpoints, warehouses, dashboards, Lakebase).
#    The app is institution-provided (bound, not created) — unbind rather than destroy it if you
#    want to keep it: databricks bundle deployment unbind afc_demo_onboarding -t <target> -p <profile>
databricks bundle destroy -t <target> -p <profile>

# 2. Drop the data. The catalog and schema are institution-owned and NOT dropped — remove only the
#    objects the suite created in the provided schema (all layer-prefixed), e.g.
#    DROP TABLE <catalog>.<schema>.silver_customers;  (and the gold_/inv_/rep_/pg_/audit_/… objects,
#    the UC functions, and the volumes). Nothing above the schema is the demo's to drop.
```

Re-running deploy + setup after a teardown rebuilds the demo to the same state.
