# Setup & Teardown

This folder holds the from-scratch **setup** and full **teardown** for the
FINS-AML demo. The demo spans two Databricks Asset Bundles:

- `fins-aml-data-bundle` — the data-generation Job + executive Dashboard, plus
  the pipeline that provisions the agents (3 Knowledge Assistants, 2 Genie
  spaces, 1 Multi-Agent Supervisor), the You.com MCP connection, and the graph
  Vector Search endpoint + index.
- `fins-aml-app-bundle` — the Databricks App (FastAPI + React).

## Rebuild from zero

```bash
./setup/setup.sh <profile> <catalog> <schema> <warehouse_id> [app_target]
```

This deploys the data bundle, runs the generation pipeline, and deploys the
app bundle. Every step is idempotent and safe to re-run:

- Notebooks `01`–`04` use `CREATE OR REPLACE` / `CREATE ... IF NOT EXISTS`.
- `provision_agents.py` and `provision_graph_index.py` look resources up by
  name and skip anything that already exists.

## Tear down completely

```bash
./setup/teardown.sh <profile> <catalog> <schema> <warehouse_id> [app_target]
```

Teardown runs in dependency order:

1. `fins-aml-data-bundle/teardown.py --apply` removes the resources
   `bundle destroy` **cannot** reach because they are created at run time via
   REST / the Vector Search client, not declared in the bundle. It lives in the
   data bundle next to `provision_*.py` and is wired there as the on-demand
   `aml_teardown` job (`databricks bundle run aml_teardown`). It removes:
   - Multi-Agent Supervisor → Knowledge Assistants → Genie spaces → MCP
     connection (MAS first, since it references the others),
   - the Vector Search index and endpoint (`fins-aml-vs-endpoint`),
   - the UC schema, via `DROP SCHEMA ... CASCADE` (removes every table, view,
     and volume the notebooks created).
2. `databricks bundle destroy` on the **app** bundle removes the App.
3. `databricks bundle destroy` on the **data** bundle removes the Job and the
   Dashboard.

Resource names in `teardown.py` are derived from the same
`fins-aml-data-bundle/agents/*.json` specs that `provision_agents.py` reads,
so setup and teardown can never drift apart.

### Preview before deleting

`teardown.py` is **dry-run by default** — run it without `--apply` to print
exactly what would be removed:

```bash
python3 fins-aml-data-bundle/teardown.py --profile <profile> --catalog <catalog> --schema <schema> --warehouse-id <id>
```

Flags let you scope a partial teardown: `--keep-data`, `--keep-agents`,
`--keep-vector-search`.

## Verification

> **Always verify against a throwaway catalog/schema — never the live demo's
> schema.** `teardown.py --apply` and `teardown.sh` are destructive:
> `DROP SCHEMA ... CASCADE` deletes every table, view, and volume in the target
> schema. Point them at a scratch schema (e.g. `--schema aml_teardown_test`).

Validated locally without touching a workspace:

- `teardown.py` parses and its dry-run enumerates exactly the resources
  provisioning creates — names are read from the same `agents/*.json` specs, so
  the two stay in lock-step.
- `setup.sh` / `teardown.sh` pass `bash -n`.

To validate the full cycle against a **scratch** schema:

1. `setup/setup.sh <profile> <scratch_catalog> aml_teardown_test <warehouse_id>` —
   pipeline succeeds, agents/VS provision, app deploys and serves.
2. `setup/teardown.sh <profile> <scratch_catalog> aml_teardown_test <warehouse_id>` —
   `teardown.py` reports every resource `[delete]`d, both `bundle destroy` calls
   complete, and the schema, agents, VS endpoint/index, Job, Dashboard, and App
   are all gone. A second `teardown.sh` reports every item `[skip]` (already
   gone, no errors) — proving idempotency.
3. `setup/setup.sh` again — rebuilds from zero to the same working state.

A read-only `teardown.py` dry-run (no `--apply`) can be pointed at the live
workspace safely to confirm it locates the real resources — it only lists what
*would* be removed.
