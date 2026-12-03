# FI demo — data pipeline

All tables live in **one schema**: `state_street_demo_catalog.fi_demo` (configurable).
Generators are idempotent (`CREATE OR REPLACE` / `IF NOT EXISTS`) and re-runnable.

## Config — the single source of truth
`data/config.py` holds catalog / schema / warehouse / profile / `DEMO_AS_OF` / `START_DATE`.
Every script reads it; override via env vars (`FI_CATALOG`, `FI_SCHEMA`, `FI_WAREHOUSE_ID`,
`FI_PROFILE`, `FI_DEMO_AS_OF`, `FI_START_DATE`). SQL files use placeholders
(`{{ns}}`, `{{vol}}`, `{{demo_as_of}}`, `{{start_date}}`) that `run_sql.py` substitutes
from config before execution.

## Running
```bash
python3 data/run_sql.py data/sql/d1_dim_issuer.sql      # run a generator
python3 data/run_sql.py -e "SELECT * FROM {{ns}}.dim_issuer LIMIT 5"
```
External-data fetchers (write to volumes, then load via SQL):
`fetch_fred.py` (D2 macro), `fetch_fomc.py` (D2 FOMC), `fetch_edgar.py` (D4 filings,
~30 min — uses curl + declared User-Agent), `gen_synthetic_ba_docs.py` (D4 forward docs).

## Build order
D1 dimensions → D2 macro/FOMC → D3 pricing/risk/arcs → D4 filings → D5 NLP signals →
D6 factor/watchlist → D7 MLflow → D8 strategy/breach → D9 optimizer → D10 narrative →
D11 story-assertion gate. Each `dN_story_checks.sql` must be green before the next phase.

## Migrating to a new workspace (today)
1. Set `FI_CATALOG` / `FI_WAREHOUSE_ID` / `FI_PROFILE` (env or edit `config.py`).
2. Re-run the fetchers (or copy the `filings` volume) + all `data/sql/d*.sql` in order.

> **Post-D11:** this gets wrapped in a `databricks.yml` bundle (schema + volumes + a
> Lakeflow job running the generators as ordered tasks, catalog supplied per `target`)
> so migration becomes `databricks bundle deploy -t <workspace>`. Config keys above map
> 1:1 to bundle variables. Not yet done — schema is still being built through D11.
>
> **Known re-anchoring limit:** `DEMO_AS_OF` is parameterized, but the historical event
> windows (door-plug 2024-Q1, fallen-angel 2025-Q3) are fixed literals tied to real
> history. Moving `DEMO_AS_OF` shifts "today" + the fresh-escalation, not the historical
> arcs. Full relative re-anchoring is a post-D11 enhancement.
