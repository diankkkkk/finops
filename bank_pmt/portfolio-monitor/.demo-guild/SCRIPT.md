# Portfolio Monitor (Banking & Payments) — Databricks Demo Script

## What this demo is
A **portfolio monitoring platform** built on Databricks that unifies:
- **Structured market + operations data** (positions, pricing, orders, compliance, fund accounting, CRM-style deal metadata)
- **Unstructured quarterly reporting packages** (PDFs: financial statements, covenant certificates, management letters, credit agreements, investment memos)
- **Governed analytics + proactive monitoring** (medallion lakehouse, SQL alerts, lineage, column masking)
- **ML early warning** (credit-risk deterioration probability)
- **AI-assisted analysis** (Genie NL→SQL + a supervisor agent that can combine structured analytics with document search)

> Repo reality check (important for SAs):  
> - The **Databricks App** is the primary demo surface and is wired to live APIs for most analytics tabs.  
> - The **Document Intelligence tab is wired to backend APIs** that list documents, serve PDFs from Unity Catalog Volumes, and fetch extraction rows.  
> - The **Agent Orchestration tab shows illustrative traces** (static examples), while the **AI Agent Chat tab is live**.  
> - A standalone **Knowledge Assistant** and **Vector Search endpoint/index are not present** in the current workspace inventory; document Q&A is folded into the supervisor agent’s document-search tool.  
> - An **AI/BI (Lakeview) dashboard is not present** in the verified workspace inventory; the app link intentionally points to the dashboards list page until rebuilt.

---

## Narrative (use this framing)
### Pain
Portfolio monitoring teams in banking/payments (and adjacent credit/asset management functions) struggle with:
- **Late detection of covenant stress** because KPIs are manually re-keyed from PDFs and reviewed only at quarter-end.
- **Inconsistent positions/pricing across systems** (OMS/IBOR vs reference pricing vs master data), creating constant reconciliation work.
- **Legacy warehouse lock-in** that blocks “single query” answers across historical and current data.
- **AI pilots that aren’t governed** (no lineage, no access controls, no reproducibility).

### Outcome (what you promise and then show)
- **Minutes, not days** to extract and structure quarterly-package KPIs and covenant tests (with confidence scoring).
- **Continuous covenant monitoring** with **SQL alerts** for breaches, low headroom, and low-confidence extractions.
- **Early warning ML** that flags deterioration risk **before** a breach.
- **One governed platform**: Unity Catalog permissions + masking + lineage across pipelines, models, and the app.
- **A single front door** for business users: a Databricks App that brings analytics, documents, ML, and AI assistance together.

---

## Solution overview in Databricks products (what’s actually in the repo)

### Lakehouse foundation (Lakeflow Declarative Pipelines + Delta + Unity Catalog)
- **Lakeflow Declarative Pipelines** implement a **Bronze → Silver → Gold** medallion architecture.
- **Bronze**: streaming ingestion via **Auto Loader** from a landing Volume for structured feeds; document metadata + extracted outputs also land here.
- **Silver**: curated/enriched tables including **SCD Type 2** history for the securities master; cross-source joins (e.g., positions enriched with master + pricing).
- **Gold**: consumption-ready views for scorecards, covenant compliance, fund performance, position intelligence, and document ingestion status.
- **Unity Catalog** provides governance, discovery, and lineage across these assets.

### Document intelligence (Mosaic AI functions in SQL/Spark)
- The pipeline demonstrates **AI functions** such as `ai_parse_document`, `ai_classify`, and `ai_extract` on PDFs stored in **Unity Catalog Volumes**.
- Extracted outputs include **financial KPIs**, **covenant tests**, and **management commentary themes**, each with **confidence** and traceability back to source documents.

### ML early warning (MLflow + Model Serving + batch scoring job)
- A **credit-risk early warning model** is trained and registered (MLflow + Unity Catalog model registry).
- **Model Serving** provides real-time inference (the app calls it for “live scoring”).
- A **batch scoring workflow** writes predictions to a governed table for downstream analytics and alerts.

### AI assistant (Genie + Supervisor agent on Model Serving)
- A **Genie space** is created via scripted API calls (not a DAB-native resource type).
- A **supervisor agent** is served via **Model Serving** and uses tools to:
  - Query governed portfolio analytics via **Genie (NL→SQL)**
  - Perform **document search** over the quarterly packages (implemented as an agent tool; no standalone KA endpoint in the verified inventory)

### App (Databricks Apps: React + FastAPI)
- A **Databricks App** provides the “single front door” UI.
- Backend uses:
  - **Databricks SQL Warehouse** for governed queries
  - **Jobs API** to trigger batch scoring and quant analytics
  - **Model Serving** for real-time scoring and agent chat
  - **Volumes access** to serve PDFs

### Legacy bridge (Lakebase + Lakehouse Federation pattern)
- A scripted rebuild creates a managed PostgreSQL instance (Lakebase) and loads “legacy DW” tables.
- The app demonstrates querying legacy-style tables alongside lakehouse gold data (federation-style story).  
  *Note: the repo uses a managed database + UC tables to represent the legacy bridge; describe it as a migration bridge pattern rather than claiming a specific external vendor system.*

### Governance (column masking + app permissions)
- Declarative **column masking** functions are created and applied to sensitive columns in a managed Delta table.
- The app includes a **mask toggle** that executes `SET MASK` / `UNSET MASK` to show masked vs unmasked behavior live.
- App access is handled via a **service principal** with scripted verification/repair of required permissions.

---

## 5-minute demo script / talk track (what to show + what to say)

### Pre-demo checklist (do this before you start)
- Warm up **Model Serving** (first call can cold-start).
- Ensure the **SQL warehouse** is running (auto-resume is fine, but verify).
- Confirm the latest quarter has data (the app header shows “Gold tables: latest quarter”).

---

## Minute 0:00–0:45 — Open the App: “one front door”
**Show:** The Databricks App landing on the main portfolio dashboard (sidebar visible).

**Say:**
- “This is a portfolio monitoring hub built as a Databricks App. Business users don’t need to jump between tools—analytics, documents, ML scoring, and AI assistance are all here.”
- “Everything you see is governed by Unity Catalog—same permissions, same lineage, same auditability.”

**Value to emphasize:** Databricks Apps as a secure, governed business UI on top of the lakehouse.

---

## Minute 0:45–1:45 — Portfolio health: gold layer analytics
**Show:** The **Portfolio Companies / Dashboard** view:
- KPI cards (watch/action required/on track)
- Scorecard table with expandable trend charts (EBITDA, leverage, margin)
- Management commentary themes table

**Say:**
- “This is the gold layer: a single, consistent scorecard across the portfolio.”
- “Click into a company row—trend charts are generated from governed tables, not spreadsheets.”
- “The commentary themes are AI-enriched summaries generated inside the platform (AI functions in SQL), tied to the same KPIs.”

**Value to emphasize:** governed “single source of truth” + AI enrichment embedded in pipelines.

---

## Minute 1:45–2:45 — Covenant monitoring: proactive risk detection
**Show:** The **Covenant Modeling** view:
- Breach/watch/pass summary cards
- Covenant table with threshold vs actual vs headroom
- Extraction confidence and source document reference
- Expand a row to show covenant history trend

**Say:**
- “This is where teams usually lose weeks—covenant breaches are discovered late because the data is trapped in PDFs.”
- “Here, covenant tests are structured, confidence-scored, and linked back to the source document.”
- “The key is continuous monitoring: once data lands, alerts can fire immediately for breaches or low headroom.”

**Value to emphasize:** continuous covenant monitoring + traceability to source documents.

> Note you can mention SQL alerts exist in the bundle (configured as resources), but avoid naming specific alert objects.

---

## Minute 2:45–3:45 — ML early warning: score now, score in batch
**Show:** The **Systematic Credit Risk** view:
- Live model scoring (select a company + score)
- Run batch scoring job (button triggers workflow)
- Probability chart + predictions table

**Say:**
- “This is an early-warning model served through Databricks Model Serving.”
- “Live scoring is real-time inference; batch scoring is a governed workflow that writes predictions back to the lakehouse for reporting and alerting.”
- “This is how you move from reactive covenant review to proactive risk management.”

**Value to emphasize:** MLflow + Model Serving + Workflows integrated with governed data.

---

## Minute 3:45–4:30 — Document Intelligence: show the PDF + extracted fields
**Show:** The **Document Intelligence** view:
- Left “volume browser” grouped by document type
- Select a document; show PDF in the center
- Right panel shows extracted KPIs/covenants/commentary rows with confidence and page references

**Say:**
- “Quarterly packages land in Unity Catalog Volumes. The pipeline parses and extracts structured fields using AI functions.”
- “Analysts can validate the extracted numbers side-by-side with the source PDF, with confidence scoring and page-level traceability.”

**Value to emphasize:** unstructured-to-structured automation with governance and human-in-the-loop review.

---

## Minute 4:30–5:00 — AI Agent Chat: ask a portfolio question in English
**Show:** The **AI Agent Chat** view:
- Use a prompt like:  
  *“Which companies are trending toward covenant breach and what does management say about it?”* (illustrative example)

**Say:**
- “This is a supervisor agent served on Model Serving. It can combine governed analytics (via Genie NL→SQL) with document search to produce an answer grounded in your data.”
- “The point isn’t a chatbot—it’s a governed assistant that respects permissions and cites sources.”

**Value to emphasize:** governed AI that bridges structured analytics + documents.

> If asked about orchestration observability: the “Agent Orchestration” screen shows illustrative traces; the live proof is the Agent Chat responses.

---

## Optional pivots (if you have 1–2 extra minutes)

### Pivot A — Pricing Feed / reconciliation (cross-source trust)
**Show:** The **Pricing Feed** view (position intelligence):
- Data quality score distribution
- Price mismatch / stale price / no master match indicators

**Say:**  
“Here’s the operational pain point: multiple systems disagree. The silver layer enriches and reconciles positions with master + pricing, and flags anomalies automatically.”

### Pivot B — Governance: column masking live toggle
**Show:** Platform/Federation area where client accounts are displayed, then toggle masking.

**Say:**  
“This is declarative masking in Unity Catalog. Same table, different view depending on group membership—no app-side hacks.”

---

## What not to claim (repo-grounded guardrails)
- Do **not** claim a live Lakeview/AI/BI dashboard exists; the verified inventory says it is **not present**.
- Do **not** claim a standalone Knowledge Assistant or Vector Search endpoint/index exists; the verified inventory says **not present**.
- Do **not** reference specific workspace paths, endpoint names, or catalog/schema/table names in the live talk track; use placeholders like `{catalog}.{schema}` when needed.

---

## Suggested “closing line” (10 seconds)
“Databricks gives you one governed platform to ingest structured feeds and PDFs, continuously monitor covenants, predict deterioration risk, and deliver it all through a secure app—so teams act on risk in hours, not weeks.”