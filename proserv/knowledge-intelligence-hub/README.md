# Knowledge Intelligence Hub

**Your firm's knowledge on Databricks: governed, findable, working for you.**

A Databricks App that turns a consulting firm's scattered, sensitive engagement
work into governed, reusable knowledge. AI with a human in the loop runs the
lifecycle — **intake → sanitize → manage & measure → discover** — with an Ask
assistant across all of it. Only cleared, sanitized assets are discoverable,
and retrieval is entitlement-aware. All data is synthetic (a fictional firm,
"Meridian Advisory").

## Enablement

- **Pitch deck:** https://docs.google.com/presentation/d/1huCTHNajdazHxPQ6XryNQ-mFgdDmSTG5/edit
- **Demo script:** [enablement/demo_script.md](enablement/demo_script.md) (15 min)
- **Demo Q&A:** [enablement/demo_qa.md](enablement/demo_qa.md) (5-min version, assistant questions, customer questions)

## Documentation

| Doc | Contents |
|---|---|
| [docs/deploy.md](docs/deploy.md) | Prerequisites and step-by-step deployment |
| [docs/features.md](docs/features.md) | What each module does |
| [docs/reference.md](docs/reference.md) | Stack, workspace values, configuration, tests |
| [architecture.md](architecture.md) | Architecture diagram definition |

## Modules

- **Intake** (knowledge admin) — connected sources and upload; every new
  document is tagged with `ai_classify` and triaged in real time.
- **Sanitize** (knowledge admin) — triage route and confidence from a model on
  Model Serving, AI redaction (before/after), classification, reusable
  framework slides; reviewer decisions retrain the model weekly.
- **Manage & Measure** (Knowledge Hub owner) — Taxonomy Manager with one-click
  AI re-tagging, curation worklist, knowledge-health KPIs, search ontology,
  activity log.
- **Discover** (consultant, auditor) — Narrow / Recommended / Broaden scopes,
  filters on AI tags, keyword + semantic search, experts, Genie One.
- **Ask assistant** — Genie for numbers, Vector Search for documents, traced
  in MLflow.

## Prerequisites

Workspace with Unity Catalog, serverless compute, a serverless SQL warehouse,
Databricks Apps, Lakebase, Vector Search, Model Serving, AI Functions and
Genie. Locally: Databricks CLI v1.0+, Node 20+, Python 3.11+, `psql`.
Details in [docs/deploy.md](docs/deploy.md#prerequisites).

## Install and deploy

Follow the 12 steps in [docs/deploy.md](docs/deploy.md#steps): generate data →
upload previews and the document corpus → create Lakebase → build and
`databricks bundle deploy` → run the `firm_knowledge_setup` job → build the
document tables and index → grant the app → start it.

## Update and teardown

```bash
# Update a running deployment
(cd app && npm run build:source)
databricks bundle deploy -t dev -p <profile>
databricks bundle run firm_knowledge_app -t dev -p <profile>

# Teardown (idempotent; dry run unless --yes)
./teardown.sh -p <profile>          # list what would be deleted
./teardown.sh -p <profile> --yes    # delete app, jobs, pipeline, endpoints,
                                    # Vector Search, Genie space, schema, Lakebase
```

`--keep-data` / `--keep-lakebase` keep the UC schema or app state. Setup and
teardown are both safe to re-run.

## Repository layout

`app/` Databricks App (React client, Express server) · `data_generation/`
synthetic data, previews, Meridian corpus · `pipeline/` bronze → silver → gold ·
`ml/` triage model · `genie/` Genie space · `src/` deploy, governance and
validation scripts · `databricks.yml` bundle · `enablement/` demo assets ·
`docs/` documentation · `teardown.sh`.

Demonstration only: fully synthetic data, not intended to process real client
content as-is.

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
