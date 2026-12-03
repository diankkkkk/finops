# Buy-Side Office of the CFO — Demo Hub

A **Databricks App** that connects the three buy-side Office-of-the-CFO demos into one launcher:
a customer opens the hub, sees the three use cases, and clicks through to whichever demo they
want. Sub-industry `wam_altinv`.

The three modules:

1. **Fund Operations** — NAV calculation, reconciliation & performance attribution
2. **LP / Investor Reporting** — governed, multi-agent LP investor letters
3. **FP&A** — expense management, unit economics & forecasting

> One platform, one governance layer, no manual assembly. The CFO's job shifts from managing data
> pipelines to making decisions.

## How it connects the demos

The hub is a thin **launcher** — each module card **hyperlinks** to that demo's live Databricks
App (opens in a new tab). It does **not** embed the demos (Databricks Apps block cross-origin
framing) or merge their repos (each demo keeps its own lifecycle). The three apps stay
independent; the hub just points to them.

The cards are driven by a governed **`demo_registry`** Unity Catalog table (title, tagline, live
app URL, status, and the Databricks products each demo showcases) — so adding or retiring a demo
is a row change, not a code change.

## Architecture

- **Frontend:** React 18 + Vite + Tailwind (shared design tokens with the CFO demo suite).
- **Backend:** FastAPI serving the SPA + `/api/demos` (reads the registry) + `/api/workspace-links`.
- **Data:** one governed `demo_registry` table in Unity Catalog.
- **Infra:** Databricks Asset Bundle (`databricks.yml`).

## Build & deploy (one command, idempotent)

```bash
python3 setup/setup.py --profile <profile> --warehouse-id <warehouse_id> \
  --workspace-id <apps-workspace-id> \
  --catalog wam_altinv --schema buy_side_cfo_hub --app-name buy-side-cfo-hub
```

Teardown (no orphans): `python3 setup/teardown.py --profile <profile> --warehouse-id <id> --yes`.
See [`setup/README.md`](setup/README.md).

## Enablement

- **Pitch deck:** [`enablement/PITCH_DECK.md`](enablement/PITCH_DECK.md)
- **Demo script:** [`enablement/DEMO_SCRIPT.md`](enablement/DEMO_SCRIPT.md)
- **Demo video:** see [`enablement/README.md`](enablement/README.md)

## Local dev

```bash
# backend (terminal 1)
.venv/bin/uvicorn app.backend.app:app --reload --port 8000
# frontend (terminal 2)
cd app/frontend && npm install && npm run dev   # proxies /api to :8000
```

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
