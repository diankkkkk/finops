# ARCHITECTURE.md — cfo-proserv (CFO Operations Platform for Professional Services)

> **Demo:** `cfo-proserv` · **Sub-industry:** proserv
> The solution's reference architecture. Companion to [`IMPLEMENTATION_GUIDE.md`](./IMPLEMENTATION_GUIDE.md).

## Overview

A unified financial-intelligence and AI-cost-observability solution on the Databricks Data Intelligence Platform. Source data (SAP S/4HANA, Salesforce, Workday) plus the platform's own usage telemetry (Databricks system tables) is ingested through Lakeflow into a governed medallion, curated into gold marts, and surfaced through an intelligence layer (AI Gateway, Genie, an insight orchestrator, AI/BI Dashboards) into a persona-keyed Databricks App. Unity Catalog governs data and assets; the AI Gateway governs AI traffic.

## Reference Diagram

![Reference Architecture](./diagram.svg)

Data flows left → right: sources → Lakeflow ingest/ETL → governed medallion (bronze/silver/gold) → intelligence & orchestration → the app. A distinct **AI-cost path** runs alongside: model traffic routes through the AI Gateway, its usage lands in governed system tables, and that spend is attributed back to clients, engagements, and practices in `gold_ai_cost_observability`.

## Platform Layers

| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog + AI Gateway | UC — grants, RLS/CLS, lineage to tile/answer, certified metrics. AI Gateway — AI governance: usage/cost telemetry, budgets, rate limits, guardrails |
| Store | Delta Lake / UC gold tables | Well-modeled marts (dims + facts + AI-cost aggregates) |
| Semantics | Genie instructions · metric views · comments | Grounding for trustworthy NL answers |
| Serve | Databricks SQL; AI Gateway + Foundation Models | Query execution for BI + Genie; model routing + inference for insight narratives |
| Experience | Databricks Apps · AI/BI Dashboards · Genie | Persona-keyed app + canonical visuals + NL querying |

## Data Flow (Medallion)

| Stage | Processing | Example |
|---|---|---|
| Bronze/Silver | Source-shaped ingest → conformed dims and facts | bronze_workday_* / bronze_sfdc_* → silver_dim_clients, silver_dim_projects, silver_dim_employees |
| Gold | Well-modeled marts + AI-cost aggregates with certified metrics | gold_regional_pnl, gold_project_profitability, gold_receivables_wip_aging, gold_ai_cost_observability |
| Semantic | Genie grounding + dashboard datasets + insight cache | genie_config, Lakeview datasets, gold_persona_insights |

## Governance

Governance spans two planes. **Unity Catalog** governs data and assets — grants, row/column-level security, masking, lineage from source to tile/answer, and certified metrics. The **AI Gateway** governs AI traffic — usage/cost attribution, budgets, rate limits, and guardrails. In the demo, all data is synthetic and lives in a single `cfo_proserv` schema; the RLS/masking/lineage model is applied when connecting real sources.

## AI Cost Observability

Model calls (executive-insight generation, natural-language analytics, the mapping workflow) route through the AI Gateway. Their usage and spend are captured in governed Databricks system tables (`system.billing.usage`, `system.ai_gateway.usage`, external model spend, list prices), then joined to organizational dimensions and attributed by client, engagement, practice, and cost center in `gold_ai_cost_observability` (with pre-aggregated cuts in `gold_ai_cost_by_practice` / `_by_engagement` / `_by_cost_center` / `_monthly`). In the demo these run on synthetic look-alikes of the system tables; on a customer deploy the gold views repoint at the real `system.*` tables.

## Well-Architected Alignment

- **Governance** — dashboards and Genie share one governed semantic layer and access model; the AI Gateway governs AI spend, budgets, and guardrails.
- **Operational Excellence** — certified metrics prevent metric drift across teams.
- **Cost** — serverless SQL scales to concurrency without a fixed BI cluster; the AI Gateway attributes and caps model spend.

## Version policy

Update when the medallion, the AI-cost data model, or the intelligence/serving layers materially change.
