# Manual deploy — components not covered by the Asset Bundle

The [`databricks.yml`](databricks.yml) Asset Bundle deploys the one deployable
*application* component — the custom **Databricks App** — reproducibly per
target (`databricks bundle deploy -t dev`), with all per-workspace values driven
by bundle variables.

The components below **cannot be expressed as bundle resources** in the pinned
Databricks CLI (`v0.255.0`) — either the resource type is absent from the bundle
schema, or the component is data/procedural rather than declarative. They are
all provisioned by **[`setup/deploy_all.py`](setup/deploy_all.py)** (one command)
or its data-only building block [`setup/setup.py`](setup/setup.py). This file
lists them so nothing is silently uncovered.

> **Fastest path:** `setup/deploy_all.py` does *everything below* **and** the app
> deploy in a single run. Use the bundle when you specifically want a DAB-managed
> app deployment; use the sections here to understand / reproduce the rest.

| Component | Why not in the bundle | How it's deployed |
|-----------|-----------------------|-------------------|
| **Lakebase instance** (`rwa-recon-lakebase`) | No `database_instances` resource type in this CLI's bundle schema | `setup/setup.py` → `ensure_lakebase()` (create + wait for `AVAILABLE`) |
| **App → Lakebase `database` binding** (`CAN_CONNECT_AND_CREATE`) | The bundle app-resource supports `sql_warehouse`, `serving_endpoint`, `secret`, `job`, `uc_securable` — **not** `database` | Post-deploy REST patch, see below (**required** — the app 500s without it) |
| **Vector Search** endpoint (`rwa-recon-vs`) + `DELTA_SYNC` index (`resolved_break_kb_idx`) | Vector Search is not a bundle resource type | `setup/setup.py` → `setup_vector_search()` |
| **Unity Catalog schema + 17 tables + seed data** | Bundle can declare a `schemas` resource but not table DDL **with data**; the load is procedural (~3,400 rows from `setup/data/*.json`) | `setup/setup.py` → `create_tables()` + `load_table()` |
| **Foundation Model endpoints** (`databricks-claude-sonnet-4-5`, `databricks-gte-large-en`) | Shared, workspace-provided Foundation Model APIs — a **prerequisite**, not something this demo deploys | Verified by `setup/setup.py` → `verify_serving()`; served through the Databricks AI Gateway |

## Required post-deploy step: bind the Lakebase `database` resource to the app

The app connects to Lakebase Postgres **as its own service principal**
(`PGUSER = DATABRICKS_CLIENT_ID`). That Postgres role is only provisioned when
the app has a `database` resource binding with `CAN_CONNECT_AND_CREATE`. A
Unity-Catalog-level grant on the instance is **not** sufficient — without this
binding the app returns `500 Internal Server Error` / an empty UI.

`setup/deploy_all.py` applies this automatically (its `phase_resources`). To do
it by hand after a `databricks bundle deploy`:

```bash
databricks api patch /api/2.0/apps/<app-name> -p <profile> --json '{
  "resources": [
    {"name": "sql-warehouse", "description": "SQL warehouse",
     "sql_warehouse": {"id": "<warehouse-id>", "permission": "CAN_USE"}},
    {"name": "lakebase", "description": "Lakebase",
     "database": {"database_name": "databricks_postgres",
                  "instance_name": "rwa-recon-lakebase",
                  "permission": "CAN_CONNECT_AND_CREATE"}}
  ]
}'
```

(Raw REST because the pinned CLI rejects the `database` app-resource type.) Then
redeploy the app so the binding takes effect.

## Unity Catalog grants for the app's service principal

The app's service principal needs `USE CATALOG` + `USE SCHEMA` / `SELECT` /
`MODIFY` on the reconciliation schema (`setup/deploy_all.py` → `phase_grants`):

```sql
GRANT USE CATALOG ON CATALOG <catalog> TO `<sp-client-id>`;
GRANT USE SCHEMA, SELECT, MODIFY ON SCHEMA <catalog>.<schema> TO `<sp-client-id>`;
```

## One command that does all of the above + the app

```bash
python setup/deploy_all.py \
  --profile <profile> --warehouse <sql-warehouse-id> \
  --catalog <catalog> --schema <schema> --app <app-name>
```

## Teardown

`setup/teardown.py` removes everything the setup path created — the app (+ its
deployed workspace folder), the Vector Search index/endpoint, the Lakebase
instance, and the Unity Catalog schema (`DROP SCHEMA … CASCADE`) — idempotently
and in dependency-safe order. It leaves the catalog and shared model endpoints
in place (setup never creates those). Default is a dry run; pass `--yes` to
delete:

```bash
python setup/teardown.py \
  --profile <profile> --warehouse <sql-warehouse-id> \
  --catalog <catalog> --schema <schema> \
  --app <app-name> --lakebase <instance-name> --yes
```

## Security / data posture

- **Secrets:** none stored in the repo or `app.yaml`. The app authenticates as
  its Databricks App service principal (OAuth), and generates short-lived
  Lakebase credentials at runtime — nothing to place in a secret scope. If a
  static secret is ever introduced, put it in a Databricks **secret scope** and
  bind it via the bundle app-resource `secret` type.
- **Data:** all facts live in **Unity Catalog**; mutable workflow state lives in
  Lakebase (Postgres). All demo data is fully synthetic.
- **Model calls:** routed through Databricks **Foundation Model / AI Gateway**
  serving endpoints (`databricks-claude-sonnet-4-5`, `databricks-gte-large-en`).
