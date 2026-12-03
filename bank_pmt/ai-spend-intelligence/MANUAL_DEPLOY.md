# Manual deploy — components not covered by the Asset Bundle

Everything deployable lives in the DAB (`databricks.yml` + `resources/*.yml`):
the **app**, the **UC schema**, and the **setup / teardown jobs**. The two
components below cannot be created by a Databricks Asset Bundle and are handled
out of band.

## 1. Genie space — "AI Spend Intelligence"

Genie spaces have no DAB resource type, so the space is provisioned by a script.

**Create / update** (idempotent — finds the space by title and updates in place,
else creates):

```bash
export DATABRICKS_CONFIG_PROFILE=<profile>
export DATABRICKS_WAREHOUSE_ID=<warehouse_id>     # same as ${var.warehouse_id}
export DATABRICKS_CATALOG=finance_hub DATABRICKS_SCHEMA=ai_tokenomics
python app/setup/genie_space.py
# prints: GENIE_SPACE_ID=<id>
```

Copy the printed `GENIE_SPACE_ID` into `app/app.yaml` (env `GENIE_SPACE_ID`) so
the app queries the right space. Requires the seed job to have run first (the
space binds to the `ai_tokenomics` tables).

**Delete** (part of a full teardown):

```bash
python app/setup/teardown.py --genie-space-id=<id>
```

## 2. SQL warehouse

The app, the Genie space and the seed job all run against an **existing, shared**
serverless SQL warehouse. It is not created by the bundle — it is referenced by
`${var.warehouse_id}` (default `19878da49c41243d`, the FEVM Serverless Starter).
Point a different target at another warehouse by overriding that variable.

## 3. The app was first created manually

The live `ai-spend-intelligence` app was created before this bundle existed. The
bundle now defines it (`resources/app.yml`). To bring the existing app under
bundle management, deploy the bundle from the same workspace/owner; DABs will
adopt the app by name (`${var.app_name}`). New environments get the app created
fresh by `databricks bundle deploy`.

---

## Full teardown order

```bash
# 1. data + (optionally) the Genie space
python app/setup/teardown.py --genie-space-id=<id>     # drops tables + views
# 2. bundle-managed infra (app, jobs, schema)
databricks bundle destroy -t dev
```

`bundle destroy` drops the schema, so step 1 does not need `--drop-schema` when
run against a bundle-managed target.
