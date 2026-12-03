# Reference Architecture — Research Intelligence Platform (CURRENT)

> **Version:** `v2026.06` (live, just authored).
> **Earlier versions:** none yet (this is the first version).
> **Maintained by:** TBD.

![Research Intelligence Platform reference architecture](./diagram.png)

A governed quant-research platform that **fuses structured market data and unstructured documents**,
feeds an NLP-augmented factor model, and serves agentic research, surveillance, and portfolio
construction to analysts and PMs. Distinct from a pure research assistant (it has a quantitative
ML/factor spine) and from a risk platform (its imperative is alpha generation / research, not risk
management). See "Common Variations" for the lineage.

## Pattern

Structured market data (spreads, yields, fundamentals) and unstructured documents (filings, central-
bank text) land in one governed lakehouse, are conformed through a medallion, and feed two coupled
loops: a **quant loop** (NLP signal extraction → factor-model experimentation → champion model in
MLflow → Model Serving) and an **agentic loop** (Genie + Knowledge Assistant + a Multi-Agent
Supervisor over the same governed tables). A Databricks App fronts research, surveillance, and
portfolio-construction workflows, with Lakebase holding low-latency application/OLTP state.

The architectural physics: the alpha signal that matters most spans structured and unstructured data,
so keeping both under one Unity Catalog (one governed copy, shared lineage) lets a single factor
model consume NLP features and market data without a vendor data-egress chain. The factor
experimentation is embarrassingly parallel (sweep many specs), MLflow makes the champion reproducible
and certifiable, and the agentic layer reads the same governed gold tables the model and dashboards
do — so research, model, and app never diverge.

## Current Reference Stack

| Layer | Component |
|---|---|
| Source — market data | FRED / vendor feeds — credit spreads (IG/HY OAS), Treasury yields, fundamentals |
| Source — documents | SEC EDGAR filings, central-bank minutes (FOMC), internal/synthetic forward-looking docs |
| Ingest | Lakeflow Connect (managed connectors / CDC) — demos may use Python fetchers into UC Volumes |
| Transform | Lakeflow Declarative Pipelines — medallion conform; NLP feature/sentiment extraction |
| Storage | Delta Lake medallion under Unity Catalog (raw → conformed → gold serving) |
| Quant / ML | MLflow factor-model experimentation + certified champion; Mosaic AI Model Serving |
| Agentic | Agent Bricks — Genie, Knowledge Assistant (RAG over filings), Multi-Agent Supervisor |
| Application / OLTP | Databricks Apps front end; Lakebase for low-latency application state |
| Consumption | Databricks SQL · AI/BI Dashboards (surveillance), Genie (NL queries), the App |
| Governance | Unity Catalog — access per desk/strategy, lineage source→factor→model→tile, data-quality gates |

## When to use

**Outcome Map cells primarily served:**
- Buyside / Drive Growth / Alpha Generation & Research / **Research Automation** (primary)
- Buyside / Drive Growth / Alpha Generation & Research / **Sentiment & News Analytics** (variant)
- Buyside / Drive Growth / Portfolio Construction / **Factor & Risk Models** (when the factor library feeds construction)
- Sellside / Drive Growth / Research / **Research Augmentation** (variant)

**Customer signals indicating fit:**
- Quant research teams whose alpha signals span structured market data **and** unstructured filings/news, working across disconnected tools
- Desire to own and customize the factor model (not a vendor black box) with reproducible, certifiable experiments
- Need for an agentic research/surveillance/construction experience over the same governed data the model uses

## When NOT to use
- Pure document Q&A with no quantitative model → use `arch_multi_agent_research_assistant`.
- Risk computation (VaR/scenario/limits) displacing a vendor risk system → use `arch_portfolio_risk_analytics`.

## Common Variations
This pattern is a **fusion** of two catalog entries; reuse their detail where a deployment leans one way:
- **`arch_multi_agent_research_assistant`** — the document-RAG + Supervisor/Worker agent half. If a customer only needs research-assistant chat over documents, bind there instead.
- **`arch_portfolio_risk_analytics`** — the factor-model + Lakebase + distributed-compute half. If the use case is risk management (Protect the Firm), bind there instead.

## Platform Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog | Access per desk/strategy, lineage, masking across tables, volumes, and the registered model |
| Ingest | Lakeflow Connect (prod) / fetchers + Volumes (demo) | Market data, filings, and central-bank text into the lakehouse |
| Transform | Lakeflow Declarative Pipelines | Medallion conform + NLP sentiment/feature extraction |
| Store | Delta Lake / Unity Catalog tables | Medallion serving tables |
| Quant/ML | MLflow · Model Serving | Factor-model experimentation, certified champion, serving |
| Intelligence | Genie · Knowledge Assistant · Multi-Agent Supervisor | NL queries, RAG over filings, breach diagnosis/escalation |
| Experience | Databricks Apps · Lakebase | Research/surveillance/construction app + low-latency OLTP state |
| Orchestrate | Workflows | Data-build and train/register/evaluate jobs |

## Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Bronze | Market series, central-bank text, fundamentals, documents landed as-is | macro/fomc/fundamentals/documents |
| Silver | Conformed entities + extracted NLP features/sentiment | issuer spreads, extracted sentiment |
| Gold | Factor-model outputs, experiments, surveillance metrics, narrative | factor model, strategy book, alerts |

## Governance
Unity Catalog governs all data and the model: access per desk/strategy (Chinese-wall where needed),
end-to-end lineage from source feed through factor and model to dashboard tile, and data-quality
expectations on the source feeds.

## WAF Alignment
- **Governance** — one governed copy of structured + unstructured data and the model under UC.
- **Performance Efficiency / Cost** — parallel factor sweeps and serverless serving instead of a fixed grid.
- **Reliability** — data-quality gates on each medallion layer; reproducible, versioned models.
- **Production gap-fill (for IGs):** replace synthetic/sample documents with real feeds, expand the issuer universe, add Lakeflow Connect ingestion, RLS/masking by desk, and CI/CD + observability.

## Reference Diagrams

See the diagram at the top of this page (`diagram.png`).

- **Canonical diagram (v2026.06):** FRED · SEC EDGAR · FOMC → Lakeflow/SQL · MLflow factor model · Agent Bricks · Databricks Apps over Unity Catalog + Delta/Lakebase → Research/AltSignal · Strategy Sentinel · Portfolio Construction.
- **Style:** see [`architectures/DIAGRAM_STYLE.md`](../DIAGRAM_STYLE.md). Regenerate via `tool/velocitykit/render/diagram.py`.

## Reference Kits
- (Implementation Guide) FI Research Intelligence Platform — `implementation_guides/guides/fi-research/`

## Version policy
Update this entry when the agentic stack (Agent Bricks), the serving tier, or Lakebase materially
changes; kits and IGs that bind this pattern inherit the refresh by reference.
