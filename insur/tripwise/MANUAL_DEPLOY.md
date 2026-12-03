# Manual deploy steps

Most of the Insurance TripWise demo ships as a Databricks Asset Bundle (see `databricks.yml`):
the app, the setup/teardown jobs, and the Lakeview dashboard all deploy with
`databricks bundle deploy`. A few components **cannot** be expressed in the bundle and must be
created once per workspace, then referenced through bundle variables. They are listed here.

> Order: do steps 1–3 **before** `databricks bundle deploy`, and step 4 (grants) **after** the
> setup job has run (it creates the serving endpoint the app queries).

---

## 1. Genie space  → sets `genie_space_id`

Genie spaces are not a bundle resource. Create one manually against the demo catalog/schema:

1. In the workspace, **Genie → New space**, backed by a SQL warehouse.
2. Add the tables `dim_drivers`, `policies`, `trips`, `fact_offers`, `fact_conversions`,
   `agg_driver_conversions`, `agg_location` from `${catalog}.${schema}` (default
   `financial_services.insurance_trip_wise`).
3. Copy the space id from the URL (`/genie/rooms/<space_id>`).
4. Put it in `databricks.yml` under `targets.dev.variables.genie_space_id` (or pass
   `--var genie_space_id=<id>` at deploy).

## 2. Autoscaling Lakebase instance  → sets the `lakebase_*` variables

The app and `register_devices_streaming` read the device-registration stream from an
**autoscaling** Lakebase (Postgres) instance. Create/confirm the instance, then set the target
variables in `databricks.yml`:

| Variable | Example (dev target) |
|----------|----------------------|
| `lakebase_host` | `ep-ancient-lab-d2y25aly.database.us-east-1.cloud.databricks.com` |
| `lakebase_instance_name` | `tripwise` |
| `lakebase_endpoint` | `projects/tripwise/branches/production/endpoints/primary` |
| `lakebase_user` | the app service principal's application id |
| `lakebase_schema` | `tripwise_demo` |

The `tripwise_demo` schema must contain a `devices` table with columns
`device_id, driver_name, registered_at, last_active, timestamp, registration_latitude,
registration_longitude`. Populate it by running the `register_devices_streaming` notebook
against the instance.

### Service-principal role federation (autoscaling)

For an **autoscaling** instance the app authenticates by minting a token from the postgres
credentials API for `lakebase_endpoint` (see `tripwise/app.py::get_lakebase_connection`). The app
service principal must exist as a Postgres role on the instance. Federate it with the CLI — **do
not** use raw `CREATE ROLE` or the app `database` bundle resource for autoscaling:

```bash
databricks postgres create-role \
  --instance-name tripwise \
  --principal <app-service-principal-application-id>
```

Grant that role `USAGE`/`SELECT`/`INSERT` on the `tripwise_demo` schema as the demo needs.

## 3. `zerobus` secret scope  (only for the optional streaming ingest)

`notebooks/ingest_telemetry_zerobus.py` reads its connection from a Databricks secret scope named
`zerobus`. This notebook is an **optional** live-ingest showcase; the core demo does not need it
(`load_sample_data_v4` already lands the telemetry history table). To use it:

```bash
databricks secrets create-scope zerobus
databricks secrets put-secret zerobus ingest_url
databricks secrets put-secret zerobus workspace_url
databricks secrets put-secret zerobus client_id
databricks secrets put-secret zerobus client_secret
```

---

## 4. Post-deploy: grant the app service principal

The app runs as its own service principal (Databricks Apps default identity). The bundle does not
auto-grant its access (that is a separate hardening step), so after the first deploy + setup run,
grant the app SP:

- `CAN_USE` on the SQL warehouse (`warehouse_id`)
- `CAN_QUERY` on the serving endpoint (`${var.serving_endpoint_name}`, default
  `premium_forecast_tripwise`) — created by the `tripwise_setup` job
- `SELECT` on `${catalog}.${schema}` tables
- `CAN_USE`/query on the Genie space from step 1
- the Lakebase Postgres role from step 2

Once these are in place a fresh deployer can run the demo end to end with only
`databricks bundle deploy` + `databricks bundle run tripwise_setup`.
