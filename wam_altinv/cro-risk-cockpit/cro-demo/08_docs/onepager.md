# Global Risk Cockpit — One-Pager

**Live:** https://global-risk-cockpit-7474655815024512.aws.databricksapps.com
**Stack:** Databricks App (FastAPI + React) · Unity Catalog · Lakeflow · MLflow · Mosaic AI · Genie

> **One-line punch:** A BarraOne-class risk cockpit that unifies market, liquidity, IRRBB, capital, op-risk, and CCAR into a single closed-loop AI workflow — built on the Databricks Intelligence Platform in weeks, not a multi-year vendor rip-and-replace.

---

## What it is

A single pane of glass for the full risk org. Replaces the morning ritual of stitching together BarraOne (market), QRM (ALM), SAS OpRisk, Moody's RiskFrontier, and a half-dozen Excel exhibits — every page is live Delta data, every number traces back to UC lineage, every "what now?" gets an AI-generated remediation that can be back-tested in < 1 second.

---

## The pain it removes

| Pain today | Cost |
|---|---|
| 4–6 siloed risk vendors, manual reconciliation each morning | T+1 latency, 2 FTEs of stitching |
| BarraOne factor model — black-box, can't customize, $1.5M+/yr | No lineage, no governance, no AI |
| Regulatory reports (FR 2052a, CCAR, ICAAP) hand-built in Excel | 6-week prep cycle per submission |
| "Why did this signal fire?" → 4 hours of model-validator email | SR 11-7 audit risk, slow remediation |
| Risk Quants ship Jupyter → eng re-platforms → 3-month lag | Idea-to-prod is geological |

---

## How Databricks solves it — platform pillars on display

| Pillar | Where it shows in the app | What the customer sees |
|---|---|---|
| **Unity Catalog (lineage + governance)** | `/lineage`, Risk Genie | Click any signal → full column-level lineage from raw market data to dashboard. One RBAC across data + models + dashboards. |
| **Lakeflow Declarative Pipelines** | `/liquidity` (Bronze→Silver→Gold) | Daily LCR / NSFR / HQLA bands rebuilt in < 5 min; `@dlt.expect` data quality gates visible in the pipeline UI. |
| **MLflow + UC Model Registry** | `/risk-overview`, `/ccar` "Re-run CCAR" button | Every VaR/CCAR projection logged with params + metrics + artifacts. SR 11-7 validator replays any past run in 2 lines from a notebook. |
| **Mosaic AI — Agent Framework** | `/cro` AI recommendations | Llama 3.3 70B agent with 4 tool-calls (VaR delta, hedge basket, capital headroom, liquidity impact). Every step traced in MLflow. |
| **Mosaic AI — AI Functions + Vector Search** | `/op-risk` | `ai_classify` triages new loss events into Basel 7 categories in real time; vector-search finds the 5 nearest historical incidents with ¢-level cost match. |
| **Databricks Genie (NL → SQL)** | Risk Genie chat (every page) | "Show me the 5 funds with the largest drawdown in last week" — Genie writes the SQL, executes against the curated semantic layer, charts the answer. |
| **FR 2052a XML export** | `/regulatory` "Download FR 2052a XML" | Schema-valid Fed submission generated in one click from the same Lakeflow gold tables. No Excel side-load. |
| **Databricks Apps (full-stack hosting)** | Whole app | FastAPI + React + Lakebase Postgres, deployed in a single command. M2M OAuth, user OAuth, RBAC — all platform-native, zero infra. |

---

## Demo track by persona (15 min total)

| Min | Persona | Page | What you show | The "wow" |
|---|---|---|---|---|
| 0–2 | **CRO** | `/cro` | Cross-risk pulse → click any signal → 2-3 AI recommendations with confidence + estimated impact recovery | "Closed-loop: signal → recommendation → What-If sim → ready trade — in one screen" |
| 2–4 | **Portfolio Manager** | `/whatif` | Click "Send to What-If →" on a CRO recommendation → trade basket pre-loads → click Analyze | "Pre-trade risk check in < 1 second instead of overnight" |
| 4–6 | **Risk Quant / Model Validator** | `/ccar` | Click "Re-run CCAR (MLflow-tracked)" → trough CET1 lands → "View MLflow run →" | "Every CCAR re-run gets the same SR 11-7 audit trail — replay any past projection in 2 lines from a notebook" |
| 6–8 | **Treasurer / ALM** | `/liquidity` | Show live LCR/NSFR cards → open Lakeflow pipeline UI in another tab → show DQ expectations + lineage | "Bronze→Silver→Gold rebuilds daily, governance baked in, no SAS license" |
| 8–10 | **Op Risk Officer** | `/op-risk` | Submit a new loss event → `ai_classify` tags it Basel 7 category instantly → Vector Search finds 5 nearest historical incidents | "AI Functions + Vector Search — built-in SQL, no model serving to manage" |
| 10–12 | **Reg Reporting** | `/regulatory` | Click "Download FR 2052a XML" → open in browser → show Fed-schema-valid output | "Same Delta tables that drive the dashboard generate the submission — zero divergence" |
| 12–14 | **CIO / IC** | `/cio` | Cross-fund concentration heatmap → click into a fund → drill to positions | "One Genie space answers every NL question across all funds — no analyst in the loop" |
| 14–15 | **Wrap** | UC Explorer | Open `serverless_stable_suresh_catalog.global_risk_cockpit` → show tables, models, lineage graph | "Everything you just saw is governed by Unity Catalog — single RBAC, single audit log" |

---

## Why this matters for the customer

1. **Speed to insight**: T+1 → real-time. Risk decisions catch up to the trading floor's clock.
2. **Speed to remediation**: AI doesn't just flag — it proposes, scores, and lets you back-test the fix in seconds.
3. **Speed to production**: Risk Quants ship models directly to UC; the cockpit picks them up via the registry. No re-platforming.
4. **Speed to regulator**: FR 2052a, CCAR, ICAAP outputs are byproducts of the same governed pipelines, not bespoke artifacts.
5. **Speed to audit**: Every model invocation, every signal, every chat answer is traced. SR 11-7 becomes a query, not a project.

---

## Reproducibility

Every component is rebuildable from this repo:

```bash
# 1. Seed Delta tables (multi-risk)
python scripts/seed_lakehouse.py

# 2. Op Risk AI (Vector Search index + AI Functions wiring)
python setup_op_risk_ai.py

# 3. Liquidity Lakeflow pipeline (Bronze → Silver → Gold)
python setup_liquidity_pipeline.py

# 4. Genie space (text_instructions + sample queries)
python setup_genie_space.py

# 5. CCAR pyfunc model → UC Model Registry
databricks jobs submit --json @register_ccar_model.json --profile fevm-suresh

# 6. Deploy the app
databricks apps deploy global-risk-cockpit \
  --source-code-path /Workspace/Users/<you>/global-risk-cockpit \
  --profile fevm-suresh
```

---

**Built by:** Suresh Sethuramaswamy (Databricks Field Engineering)
**Source:** github.com/suresh-sethuramaswamy_data/global-risk-cockpit
