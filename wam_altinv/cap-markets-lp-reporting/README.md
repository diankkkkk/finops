# cap-markets-lp-reporting

LP / Investor Reporting for the buy-side Office of the CFO — one app of three in
the CFO Demo Hub (PRD 2; Fund Operations is PRD 1, FP&A is PRD 3).

Meridian Wealth Partners reports to institutional LPs on Meridian Buyout
Partners V for Q1 2026 under the ILPA Reporting Template v2.0: side-letter terms
honoured automatically, per-LP metrics computed from that LP's own dated cash
flows, multi-agent report assembly, four-eyes CFO approval, and a chain of
custody for every number.

## Quick start
```bash
python scripts/setup.py        # create the UC schema (idempotent)
python scripts/validate.py     # run the whole validation suite (39 checks)
python scripts/benchmark.py    # grade the 20 discovery benchmarks (20/20)
python scripts/deploy_app.py   # stage the app tree + deploy (--build to npm build)
python scripts/teardown.py     # dry run: what would be destroyed
```

Full build-from-zero, deploy, and teardown instructions are in
`.demo-guild/SETUP.md`.

## Configuration
Everything resolves through `config/demo_config.py` (env var → default). No
catalog/schema/resource name is hard-coded anywhere else — `validate.py
--config-lint` enforces it, which is what makes the Demo Guild re-point a
one-value change.

Prerequisites (shared, not provisioned by this demo): a Lakebase instance, a
Vector Search endpoint, a SQL warehouse. See `.demo-guild/SETUP.md`.

## Planning artifacts
Plans, validation strategy, and the data contract live in `../../plans/`.

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
