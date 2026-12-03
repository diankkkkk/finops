# Workspace Recon — `fevm-state-street-demo` (Phase D0)

> Run 2026-06-03 against `state-street-demo` CLI profile (admin). This is **not a greenfield
> workspace** — there is substantial existing work, including a deployed app and a partially-built
> Screen 1. The data plan must become **gap-driven**, not greenfield. See recommendation at bottom.

## Capabilities — all green
| Capability | Status |
|------------|--------|
| Auth | ✅ admin (`michael.harrington@databricks.com`) |
| SQL warehouse | ✅ `747ac11320499d14` "Serverless Starter Warehouse" (Small, serverless, running) |
| FM API / `ai_query` | ✅ huge roster incl. `databricks-claude-opus-4-8`, `-sonnet-4-5`, `-haiku-4-5`, `gpt-5*`, `gemini*`, embeddings `gte-large-en` / `bge-large-en` |
| Agent Bricks (MAS) | ✅ ~10 `mas-*-endpoint` deployed & READY |
| Knowledge Assistant | ✅ `ka-55858e1b-endpoint`, `ka-c671db7e-endpoint` READY |
| Genie | ✅ 6 spaces (below) |
| UC catalogs | ✅ can create; managed catalogs present |

## Existing assets, grouped by demo effort

### 🎯 Effort A — "FI Research Accelerator" (THIS demo's Screen 1, already partly built)
- **App (DEPLOYED & RUNNING):** `fi-quant-workflow` — from `github.com/MikeHarrington15/alternatives-demo`, branch **`reskin/neutral-pro`**, commit `92f18ab`, MEDIUM compute ACTIVE. The 4-panel home + look/feel is **already live in this workspace**.
- **Schema `state_street_demo_catalog.research_accelerator`** (3 tables, 28 issuers each):
  - `gold_research_briefing` — maps almost 1:1 to the Screen 1 PRD: `risk_rank, issuer_name, credit_rating, coverage_sector, covenant_zscore, debt_to_ebitda, max_leverage_covenant, interest_coverage_ratio, tone_delta, spread_move_bps, oas_bps, cross_source_agreement_pct, source_doc_count, requires_review`.
  - `gold_covenant_metrics`, `silver_covenant_terms`.
  - **Boeing is already rank #1** (BBB-, Industrials, covenant_zscore **-2.14**, requires_review=true). ✅ story-aligned at the headline level.
- **Genie:** `01f15c7d0df5199f916b1d774e60f32f` "FI Research Accelerator – Briefing"; `01f14a2a2a76180fbf7e6010b78e5819` "Economic Data Explorer".

### ⚠️ Effort B — "STT - SSIM" (a DIFFERENT State Street demo — leave alone, avoid collisions)
- **SDP medallion pipeline** in `sdp_bronze/silver/gold/ops/config` — about **customers / accounts / trades / securities / market_prices** (`gold_aum_by_segment`, `gold_holdings_by_segment`, `gold_trade_activity_daily`, `gold_security_performance`, DQ + quarantine tables). This is a wealth/asset-servicing data-quality demo, **not our FI credit story**.
- **Genie (4):** STT-SSIM Client Intelligence, Coverage & Activity, Market Intelligence, Product Finder.
- **Dashboards (3):** STT-SSIM Industry Flow Trends, RIA Coverage Heat Map, Churn Risk Executive View.
- Other unrelated: `classic_ml_demo` (churn_classifier served), `sales_attribution*`, `pricestats_marketplace`, `data_extraction_poc` (empty).

### Other catalogs
`stt_demo_rezolake`, `quant_workshop`, `serverless_markospetko_catalog`, Delta-sharing catalogs.

## Story-fidelity gaps already visible in `gold_research_briefing`
The headline (Boeing #1) is right, but the supporting numbers fight the narrative:
- Boeing `spread_move_bps = -5.0` → reads as **tightening**; the PRD needs **widening** (door-plug +42 / fallen-angel +110).
- Boeing `cross_source_agreement_pct = 52` → PRD wants **HIGH** agreement on the flagged name.
- `tone_delta` is coarse (-1.0 / 0.0) across the book.
→ Screen 1 needs **story-tuning**, plus document/citation depth, not a rebuild.

## Implications for the plan
1. **We are reconciling, not regenerating.** Screen 1 largely exists (data + Genie + deployed app). Screens 2–4 appear net-new.
2. **Shared workspace** → namespace carefully; do NOT touch the SSIM/SDP effort. Decide whether to extend the `research_accelerator` schema or stand up a clean FI schema.
3. **The deployed app is `alternatives-demo` (Python/React), not AppKit.** Decision needed (app doc): extend the live app vs. rebuild on AppKit. The look/feel we wanted to mimic is already deployed.
4. **Agents already exist** (MAS + KA) — the agent doc becomes "identify/curate which existing endpoints to use" more than "build from zero."

## Key IDs (for later docs)
| Asset | ID |
|-------|-----|
| Warehouse | `747ac11320499d14` |
| Genie · FI Research Accelerator – Briefing | `01f15c7d0df5199f916b1d774e60f32f` |
| Genie · Economic Data Explorer | `01f14a2a2a76180fbf7e6010b78e5819` |
| App · fi-quant-workflow | `7f1cf8d7-3ad1-466d-9225-3fe74be657ad` |
| KA endpoints | `ka-55858e1b-endpoint`, `ka-c671db7e-endpoint` |
| MAS endpoints | 10× `mas-*-endpoint` (need to identify which is FI) |
