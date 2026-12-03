---
gdoc_id: 10tkBiiYBWHNhPM16uLIqg1KWbmHrQVLPz9uSbR2DpY0
gdoc_url: https://docs.google.com/document/d/10tkBiiYBWHNhPM16uLIqg1KWbmHrQVLPz9uSbR2DpY0/edit
---
# Real Estate Finance Intelligence Hub

A finance command center for a single-family rental REIT, built as a **Databricks App** (Plotly Dash). It moves the finance team from descriptive dashboards → predictive scenario planning → **prescriptive mitigation**, where seven AI agents don't just recommend an action — they execute it. Interactive scenario planning, an embedded Claude assistant, a Genie-grounded briefing, and an investor-reporting pipeline, all over a realistic property general-ledger star schema.

> Framed around a **fictional** REIT, *Vantage Residential Trust*. All company names, personas, and data are synthetic — re-skin the whole app for any account by editing the `BRAND_*` env vars in `app.yaml` (no code change). No real customer data is included.

- **Sub-industry:** Wealth & Asset Management / Alternative Investments (`wam_altinv`)
- **Framework:** Plotly Dash, deployed as a Databricks App via Databricks Asset Bundles
- **Portable:** the star-schema seed data ships in-repo — deploys into any UC workspace with no source-workspace dependency

## Architecture

```
Property GL star schema (parquet seeds) ─► setup/01_build_data.py ─► Unity Catalog (Delta)
        │
        ├─ Serverless SQL Warehouse   → real_estate_finance_hub.finance.*  (star schema + ~19 derived tables)
        ├─ Foundation Model serving   → databricks-claude-sonnet-4-6  (chat, NL scenarios, agent narratives)
        ├─ AI/BI Genie                → NL→SQL retrieval, narrated by Claude
        └─ AI/BI (Lakeview) dashboard → embedded governed BI view
        ▼
Dash app (Databricks App, runs as its own service principal)
        └─ 7 agents (agents/) — also scheduled Databricks Jobs (notebooks/)
```

- **Data:** `setup/01_build_data.py` creates the `real_estate_finance_hub` catalog, loads the shipped GL star schema (`ft_gl_detail`, `dim_property`, `dim_geography`, `account_hierarchy`), and derives all app tables (`monthly_financials`, `revenue_transactions`, `expense_transactions`, `property_master`, …) by SQL, then seeds the agent/scenario output tables.
- **LLM:** all AI features call the workspace's hosted Claude endpoint via the OpenAI-compatible serving API — no external key required.
- **Agents:** 7 agents in `agents/` (registry + dispatcher in `agents/__init__.py`), also wired as scheduled Jobs in `databricks.yml` / `notebooks/`.

## Pages

Overview · Expenses · Forecast · **Scenarios** (centerpiece) · Insights · Agent Tools · Run history · Alerts · Properties — plus the persistent AI chat rail.

## Quick start

**Deploy** (see [`.demo-guild/SETUP.md`](.demo-guild/SETUP.md) / [`DEPLOY.md`](DEPLOY.md) for the full 4-step flow, grants, and rebranding):

```bash
databricks bundle deploy -t dev -p <profile> --var warehouse_id=<warehouse-id>
databricks bundle run seed_job    -t dev -p <profile>     # build data + dashboard
databricks bundle run finance_hub -t dev -p <profile>     # start the app
```

**Run locally:**

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # fill in your CLI profile + warehouse id
python app.py                 # http://localhost:8050
```

## Data collection

To measure this app's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).

## Docs

| Doc | What's in it |
|---|---|
| [`DEMO_GUIDE.md`](DEMO_GUIDE.md) | Full presenter guide — storyline, tab-by-tab, questions to ask the AI, gotchas |
| [`DEPLOY.md`](DEPLOY.md) | Complete deploy reference (bundle, seed, grants, rebranding, teardown) |
| [`.demo-guild/`](.demo-guild/) | Guild docs: BUSINESS_VALUE · TECHNICAL_OVERVIEW · SETUP · SCRIPT |

## License

Apache 2.0 — see [`LICENSE`](LICENSE).
