# Unity Catalog — Governance + Metric View

Tables defined in `01-lakeflow.md`. Catalog/schema from `resources.json`.

## A. Metric View — `mv_service`

**Skill**: `databricks-metric-views` — read `SKILLS/databricks-metric-views/SKILL.md` before implementing.

Create metric view **`mv_service`** (dimensions: date, client_name, **practice** (=vertical), domain, category, region, priority — see `metric_view/mv_service.sql`) over `gold_incident_daily` (the canonical daily grain). One definition of every service KPI so the dashboard tiles, Genie answers, and the app's briefing all return the same numbers.

**Source**: `gold_incident_daily`.

**Dimensions**: `date`, `client_name`, `domain`, `category`, `region`, `priority`.

**Measures** (define once):
- `incident_count` = `SUM(incident_count)`
- `handoff_total` = `SUM(handoff_sum)`
- `handoffs_per_incident` = `SUM(handoff_sum) / NULLIF(SUM(incident_count),0)` — the hero metric; cohort norm 1.6
- `fcr_rate` = `SUM(fcr_count) / NULLIF(SUM(resolved_count),0)` — target vs 68.4% cohort median
- `avg_mttr_hours` = `SUM(mttr_hours_sum) / NULLIF(SUM(resolved_count),0)`
- `open_backlog` = `SUM(open_backlog)`
- `sla_breaches` = `SUM(breach_count)`
- `credits_usd` = `SUM(credits_usd)` — service credits exposed
- `mistriage_rate` = `SUM(mistriaged_count) / NULLIF(SUM(incident_count),0)`

**Why**: the dashboard KPI tiles (SLA attainment, open backlog, FCR, cost-to-serve) and Genie's headline answers (*"what's our FCR vs cohort?"*, *"how many credits are exposed?"*) all read `MEASURE(...)` here — numbers match everywhere.

## B. Governance (talking track — ensure, don't over-build)

- Catalog/schema already created in `01-lakeflow.md`. The story's governance pitch — **7 client catalogs + 1 shared portfolio schema, tenant-scoped reads, benchmark-only cross-client comparison** — is narrated live; for the demo we model all 7 clients inside the one shared demo schema (`client_name` is the tenant dimension). No per-client catalog provisioning required.
- Ensure the Genie spaces and the app all read through the same catalog.schema and `mv_service` so UC lineage (data → metric view → Genie/app) is intact and demoable.
- No ABAC/classification resources to build — Unity Catalog is talking-track here.
