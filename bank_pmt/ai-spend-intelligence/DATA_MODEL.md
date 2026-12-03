# Databricks Finance Hub — AI Tokenomics · Data Model

Derived from the wireframe (`finance-hub-base.html`). Target: real Unity Catalog tables in
`fe-vm-naeem-serverless-demo`, seeded with synthetic-but-realistic data, queried by the app
and by a Genie space. Months = Feb..Jul (6 mo). Currency $M unless noted.

## Proposed UC layout
Catalog/schema (TBD, e.g. `finance_hub.ai_tokenomics`), tables:

| Table | Grain | Columns (from wireframe) | Source struct |
|---|---|---|---|
| `ai_spend_by_entity` | LOB/cost-centre | name, short, kind(lob/cc), spend($K), budget($K), mom(%), frontier_pct, attribution | `TAX` |
| `group_opex` | category × month | category, month, value($M), is_ai_platform | `OPEX.stacks` |
| `group_revenue` | month | month, revenue($M) | `REVENUE` |
| `ai_spend_trend` | month | month, ai_spend($K) | `AI_TREND` |
| `model_provider_mix` | provider | tier(frontier/open), name, short, share, color | `FRONTIER`+`NONFRONTIER` |
| `platform_surface_mix` | surface | surface, share | `SURFACES` — AI Gateway 43%, AI Functions 21%, Vector Search 16%, Genie 12%, Agents/MCP 9% |
| `provider_concentration_risk` | initiative | entity, initiative, provider, concentration_pct, exposure | `RISK` |
| `cost_center_allocation` | cc → LOB | cost_center, basis, shares[5 LOBs] | `ALLOC` |
| `lob_financials` | LOB | lob, revenue, opex, run_share | `LOBFIN` |
| `forecast_scenario` | scalar | it_pct, rev_pct + 3-mo projection | `scenario`/`fc` |

## KPI tiles (Executive Summary)
AI Spend actual vs budget · AI as % of Opex (~1.26%) · AI as % of Revenue (~0.75%) ·
Frontier vs Open-weight (61/39) · Governance Coverage (68%) · Budgets at Risk (4 of 11).

## Sections → data
1. Executive Summary — KPI tiles + Key Insights (narrative from data)
2. AI as % of Opex — `group_opex` (AI Platform highlighted) + `ai_spend_trend` + `group_revenue`
3. Model Providers — `model_provider_mix` + `platform_surface_mix`
4. Genie on the Cockpit — real Genie space over `ai_spend_by_entity` (+ others); seed questions from `GENIE`
5. Spend Controls — budget vs actual, overruns (Retail 111%, Claims 111%, Institutional 106%)
6. Reallocation — `cost_center_allocation` → moves cc spend to LOBs
7. Value Lens — `lob_financials` run-vs-change-the-bank (Proposed)
8. Provider Risk — `provider_concentration_risk` (Proposed)
9. Forecast & Scenario — `forecast_scenario` (Optional)

## Real-data hook (optional, high-value)
The AI spend / provider / surface mix can be grounded in REAL usage from
`system.serving.endpoint_usage` ⋈ `system.serving.served_entities` — the same AI Gateway
telemetry the omniagent-gw-demo already captures in this workspace. Consider wiring the
"AI Spend" surface to live usage as a stretch goal; otherwise seed synthetic.
