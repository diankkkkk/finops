# 09_teardown — Tear down the Global Risk Cockpit demo

Removes **everything** the demo provisions. Every script is **dry-run by default**
and changes nothing until you pass `--confirm`. All targets come from
env-overridable defaults — no hardcoded IDs.

> ⚠️ **Destructive & irreversible.** Never point these at a shared or production
> workspace. Double-check `CATALOG` / `SCHEMA` / `DATABRICKS_PROFILE` first.

## One-shot: full cleanup
```bash
./teardown_all.sh            # preview every step (dry run)
./teardown_all.sh --confirm  # actually tear the whole environment down
```

## Or run individually (same order)
| Step | Script | Removes |
|---|---|---|
| 1 | `./teardown_bundle.sh [--confirm]` | **Code**: DAB app, ETF pipeline, ETF daily job, data-gen job (`bundle destroy`); optional synced workspace folder |
| 2 | `python teardown_models.py [--confirm]` | UC registered models (`monte_carlo_risk_model`, `ccar_projection_model`, `risk_engine`) + Vector Search index (`op_loss_events_idx`) |
| 3 | `python teardown_endpoints.py [--confirm]` | Serving endpoints (`global-risk-cockpit-mc`, `global-risk-cockpit-risk-engine`) + Vector Search endpoint (`grc-vs-endpoint`) |
| 4 | `python teardown_genie.py [--confirm]` | Genie spaces (IDs from `genie_spaces.json`) — best-effort |
| 5 | `python teardown_data.py [--confirm]` | **Data**: all Delta tables/MVs **and** UC volumes via `DROP SCHEMA … CASCADE` |

## Config (env-overridable defaults)
| Var | Default | Used by |
|---|---|---|
| `CATALOG` | `serverless_stable_suresh_catalog` | data, models |
| `SCHEMA` | `global_risk_cockpit` | teardown_data + teardown_models |
| `DATABRICKS_WAREHOUSE_ID` | `cf2f0bfeff1b2c61` | teardown_data |
| `DATABRICKS_PROFILE` | `fevm-serverless` | all |
| `TARGET` | `dev` | teardown_bundle |
| `SYNCED_WORKSPACE_PATH` | *(unset → skipped)* | teardown_bundle (e.g. `/Workspace/Users/<you>/cro-demo`) |

> Note: both data and models use a single `SCHEMA` (default `global_risk_cockpit`).
> If you seeded into a different schema, set `SCHEMA` to match before running.

## NOT covered (delete manually if you own them)
- The **Lakebase instance** (`risk-cockpit-db`) and its `risk_ops_store` database — shared infra, not created by this demo's scripts.
- Anything you deployed outside the bundle / these scripts.
