# Databricks FP&A Demo: The "Only-on-Databricks" Differentiation Brief

## The core thesis (one sentence)

Generic BI shows you *what happened*; SaaS FP&A tools let you *plan in a walled silo*. Databricks is the only platform where **governed data, in-SQL ML, natural-language analytics, and autonomous agents that take real actions all run on the same governed copy of the data** — so the same asset that the CFO trusts for the board deck is the one the agent reasons over, forecasts on, and writes back to, with every step in Unity Catalog's audit trail. That single-substrate story is what no point solution can replicate.

---

## Part 1 — Capability → Differentiating Demo Feature Map

| Databricks capability | What it is | Differentiating demo feature | Why BI / SaaS FP&A can't match it |
|---|---|---|---|
| **AI/BI Genie** | NL query over *governed* UC tables + metric views; Deep Research mode decomposes multi-step questions | "Ask the numbers": CFO types *"Why did operating margin drop 180 bps in EMEA last quarter?"* → Genie decomposes, joins actuals + plan + headcount, returns answer **with the SQL and lineage shown**. | BI NL layers query a curated extract/cube; they can't traverse the raw governed model or expose the exact SQL + lineage behind the answer. SaaS FP&A NL is scoped to the planning cube only. |
| **`ai_forecast()`** | In-SQL TVF (v2 uses a time-series foundation model; supports horizon, covariates, holidays, prediction intervals, positive-only) | Driver-based forecast that runs **inside the same query** as the actuals — revenue/opex forecast with upper/lower confidence bands, recomputed live when a driver changes. No model to train, deploy, or host. | BI can't forecast in-query. SaaS FP&A forecasting is a black-box premium module; you can't see or govern the method, and it can't use covariates from your full lakehouse (e.g., pipeline, macro data). |
| **AI Functions (`ai_query`, `ai_gen`, `ai_summarize`)** | LLM calls as SQL functions over row/aggregate data | **Auto-drafted variance narratives**: every KPI tile carries a one-click, plain-English "why" written from the actual numbers — board-ready commentary generated *in the query*, not copy-pasted. | BI tools bolt on a separate GenAI add-on that sees only the chart, not the governed row-level data. SaaS FP&A commentary is manual. |
| **Unity Catalog lineage & governance** | Column-level lineage, tags, row/column masking, audit logs, single permission model across SQL + AI + apps | **"Glass box" panel**: click any number → see upstream tables, the transformation, who can see it, and the audit record. The agent inherits the *same* grants as the analyst. | BI lineage stops at the semantic layer. SaaS FP&A is a governance island — data left your governed estate to get there, breaking the chain of custody. |
| **Mosaic AI / Agent Bricks (+ Agent Framework, MAS)** | Build, evaluate, and serve tool-using agents; multi-agent supervisor orchestration; built-in eval + tracing | **The autonomous finance agent** (see Part 3) — a governed agent that monitors, proposes, and simulates using UC Functions as tools, with MLflow tracing on every decision. | No BI/SaaS FP&A tool ships a governed, evaluable, traceable agent runtime that operates on your own data with your own permissions. |
| **Lakebase (Postgres OLTP)** | Managed Postgres on the lakehouse, synced to Delta; sub-ms reads/writes for apps | **Real human-in-the-loop write-back**: reviewer clicks Approve/Reject in the app → decision + rationale persisted to Lakebase → synced back to Delta as a governed record. Live, transactional, not a nightly export. | BI is read-only. SaaS FP&A write-back is confined to its own cube; the decision never becomes a first-class governed row in your lakehouse. |
| **Delta time-travel / auditability** | `VERSION AS OF` / `TIMESTAMP AS OF`, full transaction log | **"What did we know when we approved this?"**: reproduce the exact dataset state at approval time for SOX audit; diff forecast v12 vs v14. | BI extracts have no version history. SaaS FP&A snapshots are opaque and vendor-controlled. |
| **Lakeflow (real-time ingestion + declarative pipelines)** | Streaming + CDC ingestion, medallion pipelines, Zerobus | **Live actuals**: the moment a transaction lands, forecast + variance + narrative refresh. The board view is never stale. | BI/SaaS FP&A run on batch loads; the "current" number is last night's. |
| **Metric Views (UC)** | Governed, YAML-defined KPI definitions queried consistently across SQL, dashboards, Genie | **One definition of "Gross Margin"** used identically by the dashboard, Genie, and the agent — no metric drift between the analyst deck and the agent's reasoning. | BI defines metrics per-report; SaaS FP&A defines them in its own model. Definitions diverge across tools. |

---

## Part 2 — The Trust Story for SOX-Audited Finance ("Governed + Glass-Box + Human-in-the-Loop")

This is the emotional core of the demo for a CFO/controller audience. Three pillars:

1. **Governed** — There is *one* governed copy. Genie, `ai_forecast`, the agent, and the app all read through Unity Catalog with the same grants, row/column masking, and audit logging. Sensitive comp or unreleased-earnings data is masked *for the agent too*. Nothing is exported to a third-party planning cloud, so the chain of custody never breaks — a direct answer to the auditor's "where did this number come from and who touched it?"

2. **Glass box** — Every AI output is explainable and reproducible:
   - Genie shows the **generated SQL** and **column lineage**.
   - `ai_forecast` returns **confidence intervals**, not a point oracle.
   - AI narratives are generated **from the governed rows** and can be traced back to them.
   - **MLflow tracing** captures every agent step (inputs, tool calls, outputs) for review.
   - **Delta time-travel** reproduces the exact data state behind any past decision.
   This is the antidote to the "black-box AI in finance" objection — nothing the agent does is unauditable.

3. **Human-in-the-loop** — The agent **never acts autonomously on anything material**. It *proposes*; a human *approves*. The approval is a real transactional event (Lakebase → Delta) with reviewer identity, timestamp, and rationale captured as a governed, immutable record. This maps cleanly onto SOX control language: **segregation of duties (agent proposes, human authorizes), documented approval, and a complete audit trail.** Frame it explicitly: *"The agent has an analyst's read access and a proposer's role — it can never approve its own recommendation."*

Demo beat: show the agent proposing a cost action → reviewer rejecting it with a reason → that rejection persisting as an auditable record → and a later query reproducing "what the agent saw when it proposed." That single loop sells the whole trust model.

---

## Part 3 — Concrete, Demoable Autonomous Finance Agent Behaviors

Design the agent (call it e.g. "Dana") as a **Level-5 art-of-the-possible** layer where every behavior is backed by a real, callable UC Function tool — so it's believable, not a scripted mock. Five behaviors, each mapped to the tech that makes it real:

1. **Monitor drift (autonomous, continuous)** — A scheduled job runs `ai_forecast` + variance checks against live actuals (Lakeflow). When actuals breach the forecast confidence band or a KPI drifts > N bps vs. plan, the agent surfaces a flagged alert. *Demoable:* land a synthetic transaction spike → the agent raises "EMEA cloud opex tracking +240 bps above forecast, 82% confidence" within the refresh cycle. *Tech:* `ai_forecast` bands + Lakeflow + Jobs.

2. **Propose cost actions with bps impact (quantified, not vague)** — For each flagged driver, the agent proposes a concrete action ("consolidate 3 idle warehouses," "renegotiate vendor X at renewal") and computes the **basis-point margin impact** by running a UC Function that re-scores the P&L. *Demoable:* card reads *"Action: rightsize non-prod compute → +34 bps to Q3 operating margin, $1.2M annualized."* *Tech:* Agent tool = SQL UC Function over the governed P&L; framed as run-vs-grow / keep-the-lights-on-vs-AI-investment spend.

3. **Auto-simulate scenarios (driver-based, live)** — The agent re-runs the forecast under alternative driver assumptions ("what if headcount freeze + 5% FX headwind?") and returns full P&L trajectories with confidence bands. *Demoable:* three scenario columns (Base / Downside / Action-taken) render side by side, each computed live via `ai_forecast` with covariates. *Tech:* `ai_forecast` v2 covariates + metric views.

4. **Draft board commentary (narrative synthesis)** — The agent assembles the flagged variances, the chosen scenario, and the KPIs into a board-ready written commentary with the actual figures inline. *Demoable:* one click produces a "CFO commentary" paragraph a controller could paste into the board deck. *Tech:* `ai_gen` / `ai_query` over the governed aggregates, grounded so it can't hallucinate numbers.

5. **REAL human review / approve / write-back (the closer)** — Every proposed action lands in a review queue in the app. A human reviewer approves, rejects, or edits; the decision + rationale + identity + timestamp write to Lakebase and sync to Delta as a governed record. Approved actions can trigger downstream (e.g., a Jira ticket / a flagged budget adjustment). *Demoable:* approve one, reject one with a comment, then query the audit table to show both as first-class governed rows. *Tech:* Databricks App + Lakebase write-back + UC audit + Delta.

**Believability guardrails for the demo:** keep every action *proposed* (never auto-executed on real systems); show confidence intervals everywhere (agent expresses uncertainty); show the MLflow trace of the agent's reasoning at least once; and make at least one human rejection part of the script so the human-in-the-loop is visibly load-bearing, not decorative.

---

## Part 4 — The "FP&A Platform of the Future" on a Lakehouse (what no point solution matches)

Position the end-state as a **single governed loop** that collapses four tools into one substrate:

```
Live actuals (Lakeflow)  →  Governed model + metric views (Unity Catalog)
        ↑                                   ↓
  Write-back (Lakebase/Delta)      Forecast + variance (ai_forecast)
        ↑                                   ↓
  Human approve/reject   ←   Agent: monitor → propose → simulate → narrate
                                            ↓
                     Genie NL + AI/BI dashboards (same governed data)
```

Four structural advantages a point solution *architecturally cannot* offer:

1. **No data movement, no reconciliation tax.** The analytics data, the planning/forecast data, the AI reasoning data, and the write-back data are the *same governed Delta tables*. SaaS FP&A tools require an ETL round-trip out of your estate and back — every hop is a reconciliation risk, a latency hit, and a governance gap. On the lakehouse, "actuals," "plan," and "the number the agent reasoned over" are guaranteed identical.

2. **One governance and security model for humans *and* agents.** Grants, masking, lineage, and audit apply uniformly to the analyst, the dashboard, Genie, and the agent. A SaaS tool + a BI tool + a separate GenAI add-on = three overlapping, partial governance models that auditors must reconcile.

3. **ML and AI are native, not premium bolt-ons.** Forecasting (`ai_forecast`), narratives (`ai_query`/`ai_gen`), and agents (Mosaic AI) are first-class primitives on the same data — no separate ML platform, no model-hosting ops, no data export to an LLM vendor. Point solutions gate these behind premium tiers or can't do them at all.

4. **Open and composable, so it extends beyond finance.** The same governed model powers supply-chain, revenue, and workforce analytics — FP&A stops being a silo and becomes one lens on an enterprise-wide governed intelligence layer. A closed SaaS FP&A cube can never become that platform.

**The closing line for the demo:** *"Every FP&A tool can show you a variance. Only Databricks lets an agent explain it, quantify the fix in basis points, simulate the alternative, draft the board note, and route it for a real human signature — all on the one governed copy of your data your auditors already trust. That's not a dashboard. That's the office of the CFO, running itself, with a human in command."*

---

## Notes on sourcing
- `ai_forecast` details (v1 public preview / v2 beta with foundation model, covariates, holidays, prediction intervals, positive-only; Pro/Serverless SQL warehouse requirement) confirmed via Databricks docs through web search.
- Internal Field Engineering prior art corroborates the pattern: real customer outcomes (a $25B F&B CPG cut monthly FP&A cycle 12→5 days replacing Tableau-on-BPC with AI/BI + Genie; a $40B CPG got 30% better forecast accuracy feeding an MLflow lakehouse baseline into Anaplan), plus documented "CFO-agent for commentary" + "scenario-planning app backed by Lakebase for write-back" patterns. Relevant catalog assets: `ai-dev-day-finance-build-a-thon`, `cpg-sa-academy-v4-palmetto-polish-training`, `banking-payments-messaging-framework`, and the "Office of the CFO" outcome-map decks.
- One positioning nuance to keep honest in front of customers: today Databricks most often *complements* dedicated planning engines (Anaplan/OneStream/Adaptive) rather than replacing the planning workflow. The "platform of the future" framing in Part 4 is the aspirational art-of-the-possible — lead with the differentiated analytics/AI/agent loop, and position full planning-engine replacement as directional.