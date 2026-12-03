# Knowledge Intelligence Hub — Demo Script

## Overview

This is a ~5-minute walkthrough of the **Knowledge Intelligence Hub**, a Databricks App built for professional services firms. The demo uses a fictional consulting firm ("Meridian Advisory") with fully synthetic data. The narrative arc is: *scattered, sensitive engagement work → governed, reusable knowledge*.

---

## The 5-Minute Demo Script

### Opening (30 seconds) — Set the Scene

**What to show:** The Home screen of the Databricks App.

**What to say:**

> "Every consulting firm has the same problem: brilliant work gets done on an engagement, then it disappears into a DMS or someone's hard drive. The next team reinvents the wheel. Meanwhile, the firm's most sensitive IP — client names, financials, project codenames — is scattered across hundreds of decks with no governance.
>
> What you're looking at is the **Knowledge Intelligence Hub** — a Databricks App that runs the full knowledge lifecycle end to end: Intake → Sanitize → Manage & Measure → Discover. Let me walk you through each stage."

**Value to emphasize:** This is a *lifecycle*, not a search box. Governance is built in from the moment a document enters the system.

---

### Step 1 — Intake (45 seconds)

**What to show:** Navigate to the **Intake** module. Point to the upload dropzone and the Connected Sources panel.

**What to say:**

> "Knowledge enters the system here. A knowledge admin can drop a PDF directly — the app extracts the text in the browser — or it can auto-ingest from connected sources: SharePoint, Box, iManage, your firm's own DMS. Each source has a governance policy attached at ingest: a default confidentiality tier, a sync schedule, and a scope.
>
> Notice the headline tiles: how many documents are synced, how many landed this week but haven't been reviewed yet. That 'New this week' number is the actionable one — it tells the admin there's work in the queue.
>
> Critically: **nothing is discoverable until it has been cleared.** Every document that enters here goes straight into sanitization."

**Value to emphasize:** Databricks as the governed entry point for unstructured content. Unity Catalog volumes hold the raw documents; Lakeflow Connect handles the source connectors.

---

### Step 2 — Sanitize (90 seconds)

**What to show:** Navigate to the **Sanitize** module (the review queue). Open a document in the review drawer. Show the before/after redaction view.

**What to say:**

> "This is where the magic happens — and where Databricks AI does the heavy lifting.
>
> When a document lands, a real-time **Model Serving endpoint** runs a triage classifier — trained on XGBoost with MLflow tracking — and assigns a route: does this need full review, expedited review, or can it be auto-cleared? That confidence score is right here on the card.
>
> Open a document and you see the AI has already done the work: it's detected client names, financial figures, project codenames, personal data — highlighted in the original. On the right, the sanitized version replaces those spans with neutral tokens: '[Client]', '[Figure]', '[Project]'. The reviewer's job is to confirm or override.
>
> Every decision the reviewer makes becomes a labeled training example. The triage model **retrains weekly** — a scheduled Lakeflow job — and only promotes if recall on sensitive entities is at least as good as the previous version. Human-in-the-loop improvement, automated."

**Value to emphasize:** Model Serving for real-time inference; MLflow for experiment tracking and model registry; Lakeflow Jobs for the retraining pipeline; Lakebase for storing reviewer decisions as training labels.

---

### Step 3 — Manage & Measure (60 seconds)

**What to show:** Navigate to **Manage & Measure**. Show the Taxonomy Manager (practice/industry/geography axes, coverage matrix). Then show the knowledge-health KPI strip.

**What to say:**

> "Once assets are cleared, the Knowledge Hub owner manages the taxonomy that makes them findable. This is a live editor — add a practice, rename a sub-industry, toggle which Practice × Industry combinations are active for a given geography. Every change persists to **Lakebase**, Databricks' managed Postgres, and immediately affects how assets are tagged and surfaced.
>
> The owner can also trigger a one-click **AI re-tagging run** — the app calls `ai_classify` via a serverless SQL warehouse and re-classifies the entire corpus against the updated taxonomy. No pipeline to kick off manually.
>
> The KPI strip at the top is backed by a **Metric View** — freshness score, reuse rate, coverage gaps by practice and industry. These are the numbers that tell the owner where the knowledge base is thin."

**Value to emphasize:** Lakebase for mutable app state; AI Functions (`ai_classify`) running on a serverless SQL warehouse; Metric Views for governed analytics.

---

### Step 4 — Discover (60 seconds)

**What to show:** Navigate to **Discover**. Show the scope selector (Narrow / Recommended / Broaden / All). Apply a filter. Run a keyword search. Open a document card.

**What to say:**

> "Now we're in the consultant's world. They land here and immediately see a **personalized scope** — Recommended is pre-set to their home practice, region, and the industries they've worked in. Narrow tightens it; Broaden adds adjacent practices and industries; All opens the entire knowledge base.
>
> Every filter here is driven by the AI taxonomy tags from the pipeline. The facet counts update in real time as you narrow — cross-filtered, so each chart excludes its own dimension.
>
> Search is hybrid: keyword matching over titles, taxonomy labels, engagement names, and author names — plus **Vector Search** for semantic retrieval. Type 'cloud migration for banks' and you get assets whose sub-practice is 'Cloud migration' even if the title doesn't say it.
>
> Retrieval is **entitlement-aware**: the Vector Search index only returns assets the current user is cleared to see. Gated assets show a count but not the content."

**Value to emphasize:** Databricks Vector Search for semantic retrieval; Unity Catalog for entitlement enforcement; the five-facet taxonomy (practice, industry, region, line of service, engagement type) as the discovery backbone.

---

### Step 5 — Ask the Assistant (45 seconds)

**What to show:** Click the floating **Ask the assistant** button (bottom right). Send one of the pre-built suggested questions — for example: *"Where is the firm thin on reusable content by practice and industry?"*. Watch the thinking panel and the streamed answer.

**What to say:**

> "The assistant is available on every page — one click. It's an agent built on **Databricks Model Serving**, with two tools: `ask_genie` runs natural-language SQL against the knowledge-health Metric View via a Genie space; `search_knowledge` does a semantic search over the document corpus via Vector Search.
>
> Watch the reasoning trail — you can see which tool it called, what query it ran, what it got back. Every turn is traced in **MLflow**: click 'View trace' on any answer and you're in the experiment, seeing the full span tree — LLM call, tool call, tool output, latency, token counts.
>
> Thumbs down on an answer? A modal asks what was wrong. That rationale is written as a human-source **MLflow assessment** attached to the trace — feeding your evaluation dataset for the next model iteration."

**Value to emphasize:** Genie for NL analytics over structured data; Vector Search for document retrieval; MLflow tracing for observability; human feedback loop closing back into model improvement.

---

### Close (30 seconds) — The Databricks Story

**What to show:** Return to the Home screen or the architecture diagram.

**What to say:**

> "What you've just seen is the full Databricks Data + AI platform working as one system:
>
> - **Unity Catalog** governs every asset — lineage, entitlements, the registered triage model.
> - **Lakeflow** runs the Bronze → Silver → Gold pipeline and the weekly retraining job.
> - **Model Serving** powers real-time triage and the assistant's LLM calls.
> - **Vector Search** makes the document corpus semantically searchable with entitlement enforcement.
> - **Genie** answers natural-language questions over the knowledge-health metrics.
> - **Lakebase** holds the mutable app state — taxonomy, reviewer decisions, conversation history.
> - **Databricks Apps** hosts the entire experience — no separate infrastructure.
>
> The firm's knowledge goes from scattered and sensitive to governed, findable, and working for the next engagement. That's the Knowledge Intelligence Hub."

---

## Key Talking Points by Audience

| Audience | Emphasis |
|---|---|
| **CIO / CDO** | Unity Catalog governance end-to-end; no shadow IT; one platform |
| **Knowledge Management leader** | Lifecycle automation; AI re-tagging; health KPIs; taxonomy control |
| **Consulting partner / practice lead** | Personalized Discover scope; reuse metrics; expert finder |
| **ML / AI team** | MLflow tracing; human feedback loop; weekly retraining with promotion gate |
| **IT / Security** | Entitlement-aware retrieval; confidentiality tiers; redaction before publish |

---

## Common Questions & Answers

**"Is this real data?"**
No — all data is synthetic. The fictional firm "Meridian Advisory" is used throughout. The demo is safe to run in any workspace.

**"How does the triage model get better over time?"**
Reviewer decisions (approve / override) are written to a labels table in Unity Catalog. A scheduled Lakeflow job retrains the XGBoost classifier weekly and only promotes the new version if recall on sensitive entity types is at least as good as the current production model. The promotion gate is enforced in the training script via MLflow model registry.

**"What's Lakebase used for?"**
Lakebase (Databricks' managed Postgres) stores mutable app state: the taxonomy, reviewer decisions, conversation history, user overrides for Discover scopes, and the activity log. It's accessed via the app's server layer using OAuth — no passwords.

**"Can this connect to our actual DMS?"**
The architecture shows connectors for SharePoint, Box, iManage, and NetDocuments. In this demo those are simulated. In production, Lakeflow Connect handles the ingestion; the governance layer (tiers, schedules, scope) is configured per source in the Intake module.

**"How is retrieval access-controlled?"**
The Vector Search index is queried as the app service principal, which only has access to assets in the `cleared` lifecycle state. Gated assets (higher confidentiality tier than the user's entitlement) appear as a count in Discover but their content is never returned.