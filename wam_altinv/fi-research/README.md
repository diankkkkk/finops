# fi-research — Fixed Income Research Intelligence

A full-stack **Databricks App** (`fi-research-intel`) for fixed income quant research teams at large asset managers. It shows how Databricks unifies siloed research workflows — credit spread analysis, SEC filing ingestion, factor model experimentation, portfolio construction, and continuous strategy surveillance — into a single governed, AI-augmented platform.

**Value proposition:** compress the per-issuer research cycle from ~2 weeks of manual filing review and spreadsheet assembly to minutes — and surface alpha the old workflow misses. In the demo, the NLP-augmented factor model (champion Sharpe **0.978** vs. the signal-free baseline) flags Boeing's credit deterioration **~2 quarters before** the IG→HY downgrade, eliminating the manual handoffs, re-work, and institutional knowledge loss that plague quant teams across disconnected tools.

- **Sub-industry:** Wealth & Asset Management / Alternative Investments (`wam_altinv`)
- **Use case:** Fixed Income Research
- **Live app:** [fi-research-intel-7474659550336318.aws.databricksapps.com](https://fi-research-intel-7474659550336318.aws.databricksapps.com)
- **Workspace:** `fevm-state-street-demo`

## Demo narrative

One coherent credit story runs across all four screens — **Boeing (BA)** as the deteriorating credit, **Microsoft (MSFT)** as the stable control:

| Phase | Date | Event |
|---|---|---|
| Door-plug incident | 2024-Q1 | First negative sentiment signal in 8-K filings |
| CreditWatch negative | 2025-Q3 | Spread widening accelerates |
| IG → HY downgrade | 2026-06-03 (`DEMO_AS_OF`) | Boeing crosses the IG boundary; active strategy breaches its IG-only constraint |

## The four screens

| Screen | Route | What it shows |
|---|---|---|
| **Research Accelerator** | `/research` | Agent-driven experiments with persistent, queryable research memory (72-run MLflow sweep, certified champion model) |
| **Strategy Sentinel** | `/sentinel` | Continuous surveillance across strategy types; MAS supervisor diagnoses the Boeing breach and routes a maker-checker escalation |
| **Alternative Signal Engine** | `/altsig` | NLP signal extraction from real SEC EDGAR filings + FOMC minutes; quantified factor-model lift from NLP |
| **Portfolio Construction Agent** | `/construction` | PM defines a construction problem in natural language; agent runs Define → Constrain → Solve → Validate → Explain |

## Architecture

```
External data (FRED · SEC EDGAR · FOMC · synthetic BA docs)
        │  Python fetchers → UC Volumes
        ▼
Unity Catalog (48 Delta tables, fi_demo schema) ── SQL Warehouse ── MLflow ── Model Serving
        │
        ▼
Databricks App (Node/Express + React/TypeScript, AppKit)
   Research · Sentinel · AltSignal · Construction
        │
   Genie Space · Knowledge Assistant · MAS Supervisor · Lakebase (OLTP state)
```

## Repository layout

```
app/          # Databricks App — React/TypeScript frontend + Express backend (AppKit)
data/         # Data pipeline — Python fetchers + ordered SQL generators (D1–D10)
notebooks/    # MLflow AltSig factor sweep (72 runs; registers UC @Champion model)
plans/        # Architecture and build plans (reference)
project/      # Detailed docs (architecture, business value, installation, contacts)
ASSETS.md     # Single source of truth for live asset IDs and links
NEXT_STEPS.md # Handoff / status notes
```

## Quick start

**Prerequisites:** Python 3.9+, Node.js v22+, Databricks CLI (DABs-capable), and a Unity Catalog workspace with a SQL Warehouse, Apps, Genie, Model Serving, and Lakebase access.

```bash
git clone https://github.com/MikeHarrington15/dais-pm-workflow.git
cd dais-pm-workflow
pip install databricks-sdk requests
```

**1. Build the data foundation.** Configure `data/config.py` (or `FI_*` env vars), then fetch external data and run the SQL generators in strict phase order (D1 → D10), verifying each `dN_story_checks.sql` gate:

```bash
python3 data/fetch_fred.py        # credit spreads, Treasury yields
python3 data/fetch_fomc.py        # FOMC minutes
python3 data/fetch_edgar.py       # SEC filings (~30 min)
python3 data/gen_synthetic_ba_docs.py
# ... run data/sql/dN_*.sql in order, then:
bash data/run_all_checks.sh       # must be 105/105 green
```

**2. Deploy the app.**

```bash
cd app && databricks bundle deploy --profile state-street-demo
```

See [`project/INSTALLATION.md`](project/INSTALLATION.md) for the full step-by-step pipeline and [`project/TECHNICAL_OVERVIEW.md`](project/TECHNICAL_OVERVIEW.md) for component detail. Asset IDs live in [`ASSETS.md`](ASSETS.md).

## Status

Data foundation (48 tables, 105/105 checks), agent layer (Genie, Knowledge Assistant, MAS, dashboard), MLflow artifacts, and all four app screens are **complete and deployed live**. DABs packaging of the data pipeline as a Lakeflow job is deferred — see [`project/CONTACT.md`](project/CONTACT.md) §4 for known limitations and migration notes.

## Contact

Michael Harrington · michael.harrington@databricks.com · [@MikeHarrington15](https://github.com/MikeHarrington15)

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
