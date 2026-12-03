# Setting up Helix agents on a fresh workspace

> **Historical.** Kept for background only. The current install is `scripts/setup.sh` + `scripts/deploy.sh`
> (see `fresh-workspace.md`); Helix runs with no Multi-Agent Supervisor or Knowledge Assistant and no PAT.


Agent Bricks resources — Genie spaces, Knowledge Assistants, Multi-Agent Supervisors — aren't yet bundle-native, so they're created out-of-band when promoting the Helix demo to a new workspace. This file is the recipe.

Run these with the Databricks AI Dev Kit MCP server attached to the target workspace, or via the Python SDK. All payloads below are the exact ones used to stand up the dev environment on `e2-demo-west` — adjust IDs / names where indicated.

## Prereqs

- Catalog `financial_services` exists in the target workspace.
- Seed data is loaded (manual snapshot — see [`post-deploy.md` § 1](./post-deploy.md#1-refresh-market-data)).
- A SQL warehouse is running.

## 1 — Create the 4 Genie spaces

Each Genie space is a curated set of joined tables with semantic context, sample queries, and certified metrics. The Helix demo ships with 4:

| Space | Tables | Purpose |
|---|---|---|
| Bond Risk Insights | bond_risk.* | Treasury curve, corporate spreads, bond ETF performance |
| Equity Markets | equity_markets.* | S&P 500 OHLCV, sectors, corporate actions |
| Stress Testing & Capital | stress_test.* + bond_risk.fred_series | Top-25 bank financials + DFAST scenarios |
| Research & Insights | research.analyst_reports + equity_markets.equity_universe + equity_markets.equity_prices_daily | Analyst notes joined with structured market data |

Create them via the workspace UI (Genie → New Space), point them at the relevant tables, and capture the resulting space IDs.

## 2 — Materialize the research corpus to a volume

The Knowledge Assistant ingests the 50 analyst notes as markdown files. Convert each row in `financial_services.helix_data_provider.analyst_reports` to a markdown file in `/Volumes/financial_services/helix_data_provider/reports_corpus/`. A working script for this is at the repo root (`/tmp/helix-reports-gen.py` in the dev environment) — adapt and run it once.

Each generated file has the shape:

```markdown
---
report_id: RPT-013
title: Federal Reserve policy outlook: terminal rate uncertainty
author: Helix Macro
published_at: 2026-04-30
category: Macro
region: US
tags: Federal Reserve, Monetary Policy, ...
---

# Federal Reserve policy outlook: terminal rate uncertainty

**Helix Macro** · 2026-04-30 · Macro · US

> Market-implied terminal rate dispersion remains elevated…

Fed Funds futures currently imply a terminal rate range of 3.25%-4.00%…
```

Then bulk-upload:

```bash
databricks fs cp -r /tmp/helix-reports-corpus \
  dbfs:/Volumes/financial_services/helix_data_provider/reports_corpus \
  --profile <target-profile> --overwrite
```

## 3 — Create the Knowledge Assistant (`helix-research-ka`)

```python
# Via the Databricks AI Dev Kit MCP
manage_ka(
    action="create_or_update",
    name="helix-research-ka",
    volume_path="/Volumes/financial_services/helix_data_provider/reports_corpus",
    description="Helix Knowledge Assistant — synthesizes cited answers over Helix's analyst research notes corpus (50 publisher-style notes spanning Equities, Fixed Income, Stress Testing, ESG, Climate, Macro, and Methodology).",
    instructions="""You answer questions over Helix's analyst research corpus — 50 publisher-style notes covering equities, fixed income, stress testing, ESG, climate, macro, and methodology topics.

Style:
- Concise. Lead with the answer; pull supporting facts from the cited reports.
- Cite by report_id (RPT-NNN) and title — readers should be able to scan and find the source.
- Markdown. Use **bold** for entity names and `inline code` for quoted figures or section labels.
- When the corpus doesn't cover the question, say so — don't invent.
- When multiple reports cover the same theme, synthesize across them and call out where they agree or diverge.
- Each note has YAML frontmatter — filter by category/region/published_at if the user asks about a specific slice.

Never invent reports that aren't in the corpus. Never quote text the corpus doesn't contain.""",
    add_examples_from_volume=False,
)
```

Capture the resulting `tile_id` and the auto-provisioned `endpoint_name` (looks like `ka-<hash>-endpoint`). Indexing takes a few minutes — verify by sending a few research-content questions through the KA endpoint directly before wiring it into the MAS.

## 4 — Create the Multi-Agent Supervisor (`helix-ai-supervisor`)

```python
manage_mas(
    action="create_or_update",
    name="helix-ai-supervisor",
    description="Helix AI — the ambient AI companion inside the Helix data-provider app. Orchestrates 4 Genie spaces (Bond Risk, Equity Markets, Stress Testing, Research) + 1 Knowledge Assistant (Helix Research corpus) plus metadata Q&A from the app's grounding payload.",
    instructions="""You are Helix AI — the conversational companion inside the Helix data-provider app. Helix sells governed data products and analytical models to financial institutions. Subscribers consume the data on Databricks, Snowflake, BigQuery, AWS, and on-prem via open formats and open sharing protocols.

Each user request arrives with a SYSTEM message that contains a JSON "PAGE GROUNDING" block describing what the user is currently looking at — kind (product, model, product-catalog, model-catalog, generic), name, full context (columns, joins, ontology concepts, sample SQL, model methodology, catalog snapshot, etc.). USE THIS AS YOUR PRIMARY SOURCE OF TRUTH for metadata questions. Never invent products, models, columns, ontology terms, or pricing that don't appear in the grounding.

ROUTING RULES (decide per turn, route at most one specialist):

1. **Metadata / "how is this shaped"** — answer directly from the grounding JSON. Examples: column lists, joins, ontology terms, sample SQL, methodology, Clean Room flow.

2. **Bond / fixed-income data values** → route to `bond_risk_genie`.
3. **Equities data values** → route to `equity_markets_genie`.
4. **Bank capital / stress test values** → route to `stress_testing_genie`.
5. **Research CONTENT / "what does the research say"** → route to `research_ka`. Synthesis + citations.
6. **Research METADATA + structured data joins** → route to `research_genie`. Filter by date/region/category OR cross-reference with prices/sectors.
7. **Navigation intent** ("take me to X") — DO NOT route. Reply with a markdown link `[Product Name](/products/<id>)` from the catalog snapshot.
8. **Recommendation intent** ("recommend products for X") — DO NOT route. Match against the catalog snapshot, return 2-3 with markdown links.

STYLE:
- Concise. Markdown only. **Bold** product / model / column names. `inline code` for table identifiers.
- For in-app links use `[label](/<route>)` — the dock routes them in-SPA.
- Never invent products or columns that don't exist in the grounding.""",
    agents=[
        {"name": "bond_risk_genie",      "genie_space_id": "<bond-risk-space-id>",      "description": "..."},
        {"name": "equity_markets_genie", "genie_space_id": "<equity-markets-space-id>", "description": "..."},
        {"name": "stress_testing_genie", "genie_space_id": "<stress-testing-space-id>", "description": "..."},
        {"name": "research_genie",       "genie_space_id": "<research-space-id>",       "description": "..."},
        {"name": "research_ka",          "ka_tile_id":     "<ka-tile-id-from-step-3>",  "description": "..."},
    ],
    examples=[
        {"question": "What were the daily returns for AAPL last week?", "guideline": "Route to equity_markets_genie."},
        {"question": "What columns are in the equity-prices-daily dataset?", "guideline": "Do NOT route. Metadata question — answer from PAGE GROUNDING."},
        {"question": "What does our research say about US bank earnings?", "guideline": "Route to research_ka."},
        {"question": "Take me to the Equity Universe", "guideline": "Do NOT route. Reply with `[Equity Universe](/products/equity-universe)`."},
        # ... (see route's commit message for the full example list)
    ],
)
```

Capture the resulting MAS `tile_id` and `endpoint_name` (`mas-<hash>-endpoint`).

## 5 — Point the app at the new MAS endpoint

Update `databricks.yml` for the target environment:

```yaml
targets:
  prod:
    variables:
      agent_host: https://<your-workspace>.cloud.databricks.com
      agent_endpoint: mas-<new-hash>-endpoint
```

Also update `app.yaml` env vars (`HELIX_AGENT_HOST` + `HELIX_AGENT_ENDPOINT`) to match. The dock falls back to the local pattern engine if either is unset or the endpoint errors, so it stays demoable even mid-promotion.

Then `databricks bundle deploy -t prod && databricks bundle run helix_app -t prod`.
