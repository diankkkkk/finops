# AI Spend Intelligence — Build Spec

**Goal:** Turn the "Databricks Finance Hub — AI Tokenomics" wireframe into a deployed,
data-backed Databricks App on the FEVM serverless workspace, using the treasury_relaunch
stack for a slick React UI and the proserve patterns for wiring internal assets.

- **App name:** `ai-spend-intelligence`  ·  **Display:** "AI Spend Intelligence"
- **Tagline / subheading:** "Optimize AI investment. Maximize business value."
- **Workspace:** `fe-vm-naeem-serverless-demo` (profile `fe-vm-naeem-serverless-demo`)
- **SQL Warehouse:** `19878da49c41243d` (Serverless Starter, Small)
- **Catalog/schema:** `finance_hub.ai_tokenomics` (already created)
- **Wireframe reference (visual source of truth):** `~/projects/tokenomics/finance-hub-base.html`
- **Data model:** `~/projects/tokenomics/DATA_MODEL.md`

## Stack to mirror — treasury_relaunch (`~/projects/cfo_treasury_relaunch`)
- Backend: **Flask** + `databricks-sdk` (Statement Execution API vs warehouse) + `genie_service.py`.
  Single `/api/dashboard` returns all sections from a `dashboard_sections` JSON table.
- Frontend: **React 18 + Vite + TypeScript + Tailwind + Recharts + lucide-react + SWR**.
  Custom design tokens, fade/slide animations, skeleton loaders, live ticker. No component lib.
- `build_frontend.sh`: `npm run build` → copy `dist` into `templates/dashboard.html` + `static/assets/`.
- `app.yaml`: command `python app.py`; env for WAREHOUSE_ID, CATALOG, SCHEMA, GENIE_SPACE_ID.
- Deploy: build frontend → `databricks sync . <ws_path>` → `databricks apps deploy ai-spend-intelligence --source-code-path <ws_path>`.
- Mirror key files: `app.py`, `config.py`, `backend_real.py`, `genie_service.py`, `frontend/src/*`,
  `setup/*` (seed_medallion, seed_typed_tables, genie_space, setup.py), `build_frontend.sh`.

## Internal-asset wiring — proserve (`databricks-field-eng/fins-demo` → `proserv/cfo-proserv`)
- Genie: idempotent space provision by title; trusted queries YAML; instructions markdown; schema rewriting.
- Claude via workspace AI Gateway: `${workspace.host}/ai-gateway/mlflow/v1` (two-tier Opus/Haiku optional).
- Synthetic medallion with plausibility envelope + seeded RNG; live system-table tab for AI cost/governance.

## DATA STRATEGY — hybrid (live mix + synthetic totals), with synthetic fallback
Real external-model spend in this workspace is tiny ($1.21 all-time) and has NO banking-LOB
attribution, so absolute $ and the banking narrative are SYNTHETIC; provider/surface **mix**
and a telemetry panel are LIVE (proportions applied to synthetic totals).

### LIVE (validated queries — build as views `v_*` in the schema)
- **Provider mix** — `system.ai_gateway.external_model_spend`:
  `SELECT usage_metadata.provider, sum(usage_quantity) FROM system.ai_gateway.external_model_spend GROUP BY 1`
  (real: openai, anthropic, amazon-bedrock, azure-openai, microsoft-foundry, google-cloud-vertex-ai)
- **Model roster** — same table, `usage_metadata.model` (real: gpt-5.6-sol, claude-sonnet-5, gpt-5.4, gpt-4o, claude-opus-5, …)
- **Platform-surface mix** — `system.billing.usage` last 30d by `billing_origin_product`
  (MODEL_SERVING ~14.1M DBUs, VECTOR_SEARCH ~14.2M DBUs, AI_GATEWAY; map to surfaces).
- **Telemetry panel** — `system.serving.endpoint_usage` (millions of rows/day): recent request counts.
- **Fallback:** if any live query returns < N rows, use the synthetic mix from the wireframe.

### SYNTHETIC (seed to tables from wireframe values; months = Feb..Jul)
- `ai_spend_by_entity` (TAX): Retail Banking spend 980/budget 880/mom 12/frontier 64; Commercial 620/690/4/58;
  Institutional 745/700/9/71; Payments 560/… (see wireframe `TAX`), kind lob/cc, attribution.
- `group_opex` (OPEX.stacks $M/mo): Cost of Operations [218,221,224,228,231,234]; Corporate Functions
  [58,59,59,60,61,62]; Marketing&Distribution [26,26,27,27,28,28]; Technology(non-AI) [62,63,64,65,66,67];
  AI Platform = AI_TREND/1000; Other.
- `ai_spend_trend` (AI_TREND $K/mo): [4180,4390,4610,4870,5080, GROUP_SPEND≈5270].
- `group_revenue` ($M/mo): [650,661,669,681,690,701]; IT_BUDGET_MO=92.
- `model_provider_mix` (FRONTIER: Anthropic .56, OpenAI .29, Google .15; NONFRONTIER: open-weight .69, fine-tuned .31).
- `platform_surface_mix` (SURFACES: AI Gateway .4324, AI Functions .2067, Vector Search .1555, Genie/AI-BI .1176, Agents&MCP .0878).
- `provider_concentration_risk` (RISK): Retail/Fraud Detection Copilot/Claude/91/"$4.2B deposits"; Claims/Triage/Claude/88; Payments/AML/GPT/84; Institutional/Research Copilot/Claude/77; Technology/…
- `cost_center_allocation` (ALLOC): Claims/Claim volume/[0,0,0,0,1]; Finance/Revenue share/[.32,.22,.24,.14,.08]; Operations/Txn volume/[.38,.16,.12,.26,.08]; Technology; HR; Others.
- `lob_financials` (LOBFIN): Retail rev248/opex158/run.72; Commercial 143/79/.64; Institutional 133/78/.55; Payments 96/48/.61; P&C/Life 81/54/.81.
- `forecast_scenario` (scenario itPct 7.0, revPct 0.80) + 3-mo projection.
- KPI tiles: AI Spend actual vs budget; AI as % opex ~1.26%; AI as % rev ~0.75%; Frontier/Open 61/39; Governance 68%; Budgets at risk 4/11.
- `dashboard_sections`: one JSON row per section assembling the above (treasury payload pattern).

## Sections (9) — port from wireframe render functions
Executive Summary (KPI tiles + Key Insights) · AI as % of Opex · Model Providers · Genie on the
Cockpit (real Genie) · Spend Controls · Reallocation · Value Lens (Run vs Change) · Provider Risk ·
Forecast & Scenario. Charts via Recharts (replace hand-rolled SVG). Keep the exact color palette/feel.

## Genie space
Provision "AI Spend Intelligence" Genie space over the synthetic + live tables; trusted queries from
wireframe `GENIE`: "Which cost centres drive the most AI spend before reallocation?", "Where are we
spending on frontier models that open-weight could cover?", "Which LOBs and cost centres are about to
overrun their AI budget?". Backend `genie_service.py` (app service-principal identity).

## Deploy + verify
build frontend → sync → `databricks apps deploy ai-spend-intelligence`. Verify every section renders
and data looks good (web-devloop-tester / Chrome). Fallback to synthetic mix if live is sparse.
