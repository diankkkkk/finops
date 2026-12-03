# Knowledge Intelligence Hub

## A Databricks Demo for Professional Services Firms

---

## Business Context & Customer Pain

### The Problem: Scattered, Ungoverned Firm Knowledge

Professional services firms — management consultancies, advisory practices, and specialist firms — generate enormous volumes of high-value intellectual property: engagement deliverables, frameworks, proposals, models, playbooks, and thought leadership. This work is the firm's most valuable asset, yet it is almost universally:

- **Scattered across disconnected systems** — document management platforms, team workspaces, ethical-wall DMS environments, and personal drives, with no unified view
- **Ungoverned at the content level** — client names, financial figures, personal data, and project codenames are embedded in raw documents, making them unsafe to share or reuse without manual review
- **Invisible to the people who need it** — a consultant starting a new engagement has no reliable way to find prior work from colleagues in adjacent practices, industries, or geographies; the knowledge exists but is not findable
- **Stale and unmeasured** — no one knows which assets are still relevant, which have been reused, or where the firm has gaps in its reusable content library
- **Siloed by entitlement** — not every consultant should see every engagement; access must be governed, but governance today is either absent or so restrictive it defeats the purpose

The result: consultants re-create work that already exists, senior partners spend time on manual sanitization reviews, and the firm's collective intelligence depreciates rather than compounds.

### The Target Personas

This demo is designed for three distinct audiences within a professional services firm, each with a different relationship to the knowledge lifecycle:

| Persona | Role in the Demo | Primary Pain |
|---|---|---|
| **Knowledge Admin** | Submits documents, reviews sensitive fields, clears assets for reuse | Manual sanitization is slow, error-prone, and unscalable |
| **Knowledge Hub Owner** | Manages the taxonomy, monitors knowledge health, curates the corpus | No visibility into what exists, what is stale, or where the gaps are |
| **Consultant / Auditor** | Discovers prior work relevant to their current engagement | Can't find what they need; search returns too much or too little |

---

## The Demo Narrative: Meridian Advisory

The demo uses a fictional consulting firm, **Meridian Advisory** (all data is fully synthetic), to walk through the complete knowledge lifecycle end to end. The narrative is structured as a 15-minute guided story:

1. A new engagement document arrives — it needs to enter the governed lifecycle
2. The knowledge admin reviews it, the AI flags sensitive entities, and the document is cleared for reuse
3. The knowledge hub owner checks the health of the corpus and re-tags assets against the updated taxonomy
4. A consultant discovers prior work relevant to their current engagement, filtered to their practice and industry scope
5. The assistant answers questions across both structured analytics and unstructured documents

Every step is live and interactive, backed by real Databricks products.

---

## The Solution: A Full Knowledge Lifecycle on Databricks

The Knowledge Intelligence Hub is a **Databricks App** that implements four interconnected modules, each backed by a specific set of Databricks products:

### Module 1 — Intake (Knowledge Admin)

**What it does:** The entry point of the lifecycle. Knowledge admins connect the firm's document repositories (knowledge management portals, document management systems, team workspaces, ethical-wall DMS environments) and upload documents directly. Every document submitted enters sanitization immediately — nothing is discoverable until it has been cleared.

**Databricks products:** Lakeflow Connect (source connectors), Unity Catalog Volumes (document storage), Databricks Apps (the upload and source-browsing UI), Lakebase (tracking submission state)

**Business value:** A single governed intake point replaces ad-hoc uploads to disconnected systems. Source connectors auto-ingest from existing repositories on a schedule, so the corpus grows without manual effort.

---

### Module 2 — Sanitize (Knowledge Admin)

**What it does:** Every submitted document is automatically triaged by a real-time ML classifier (trained on human-confirmed labels) that predicts the sanitization route and confidence. AI Functions (`ai_classify`, `ai_extract`) detect sensitive entities — client names, financial figures, personal data, project codenames — and propose redactions. The reviewer sees a before/after view, confirms or overrides, and the decision is recorded. Reviewer decisions feed a weekly retraining job that improves the classifier over time.

**Databricks products:** Model Serving (real-time triage endpoint), AI Functions (entity detection and classification), MLflow (model registry, experiment tracking, weekly retraining workflow), Lakeflow Jobs (orchestration), Unity Catalog (governed model registration), Lakebase (reviewer decisions, triage labels)

**Business value:** What previously required a senior partner to manually review every document is now a human-in-the-loop workflow where AI does the heavy lifting. The classifier improves weekly as reviewers confirm labels. Redaction is auditable and reproducible. The firm can scale its knowledge intake without scaling its review headcount.

**The continuous improvement loop:** A scheduled job retrains the triage classifier weekly on human-confirmed labels from the app, gates promotion on recall metrics (ensuring the model never becomes less safe), and redeploys the serving endpoint automatically. A separate validation job checks entity detection quality, redaction coverage, and Vector Search index convergence on a daily schedule.

---

### Module 3 — Manage & Measure (Knowledge Hub Owner)

**What it does:** The hub owner manages the firm's three-axis knowledge taxonomy (practices with sub-practices, industries with sub-industries, geographies) through a live Taxonomy Manager. One-click AI re-tagging re-classifies the entire corpus against taxonomy changes. A knowledge health dashboard surfaces KPIs: freshness, reuse rates, coverage gaps, and curation worklists. An activity log provides a full audit trail of every change.

**Databricks products:** AI/BI (Metric Views for knowledge health KPIs), Genie (natural language analytics over the knowledge base), SQL Warehouse (serverless, backing all analytics), Lakebase (taxonomy state, coverage matrix, audit log), Databricks Apps (the management UI)

**Business value:** The hub owner has, for the first time, a quantified view of the firm's knowledge health. They can see which practice-industry combinations are well-covered and which are thin, which assets are stale and need refreshing, and who the most prolific contributors are. The taxonomy is a living artifact, not a static spreadsheet.

---

### Module 4 — Discover (Consultant / Auditor)

**What it does:** The discovery experience is personalized to the consultant's practice, industry, and geography. Three scope presets — **Narrow** (home practice and core industry), **Recommended** (adds adjacent practices and industries based on the consultant's engagement history), and **Broaden** (widens to related practices and all regions) — let the user control how much of the corpus they see. Keyword search runs inside the current scope; semantic search (Vector Search) finds conceptually related documents even when the exact words don't match. AI taxonomy tags (practice, sub-practice, industry, sub-industry, geography) drive faceted filtering. An expert finder surfaces colleagues who have worked on similar engagements.

**Databricks products:** Vector Search (semantic index over document text), Genie (natural language analytics, accessible from the Discover view), SQL Warehouse (keyword and faceted search), Unity Catalog (entitlement-aware retrieval — only cleared assets are discoverable), Databricks Apps (the discovery UI)

**Business value:** A consultant starting a new engagement can find relevant prior work in seconds rather than hours. The scope presets mean they are not overwhelmed by the entire corpus, but they can always broaden if they need to. Entitlement enforcement means they only see what they are cleared to see — the governance is invisible but real.

---

### The Ask Assistant (All Personas)

**What it does:** A persistent AI assistant is available on every page of the application. It uses two tools: **Genie** (for structured questions answered by running SQL against the knowledge base analytics) and **Vector Search** (for document retrieval questions answered by semantic search over document text). Every turn is traced in MLflow — the user can click "View trace" on any assistant message to see the full reasoning chain, tool calls, and tool outputs. Thumbs-up/thumbs-down feedback is recorded both in Lakebase and as MLflow assessments attached to the trace, feeding evaluation workflows.

**Databricks products:** Model Serving (the LLM backing the agent), Genie (SQL analytics tool), Vector Search (document retrieval tool), MLflow (tracing, experiment tracking, human feedback as assessments), Lakebase (conversation history, feedback records), Databricks Apps (the chat UI)

**Business value:** The assistant makes the knowledge base conversational. A consultant can ask "What are the most reused assets in Financial Services?" and get a synthesized answer backed by live data, with a traceable reasoning chain. The feedback loop means the assistant improves over time, and every interaction is auditable.

---

## Architecture: How Databricks Products Work Together

```
Sources (KM Portal, SharePoint, Box, iManage)
    ↓ Lakeflow Connect
Bronze → Silver → Gold  (SDP Pipeline, Delta Lake)
    ↓ AI Functions (ai_classify, ai_extract, ai_parse_document)
    ↓ Model Serving (triage classifier)
    ↓ SQL Warehouse (serverless)
    ↓ Metric Views (knowledge health KPIs)
    ↓ Genie (NL analytics)
    ↓ Vector Search (semantic index)
    ↓ Lakebase (app state, taxonomy, conversations, feedback)
    ↓ Databricks Apps (Knowledge Intelligence Hub)
    ↓ Users (Knowledge Admin · Hub Owner · Consultant · Auditor)

Unity Catalog — governance, entitlements, lineage across all layers
Lakeflow Jobs — orchestration, weekly retraining, daily validation
MLflow — model registry, experiment tracking, tracing, human feedback
```

The pipeline follows a standard medallion architecture: raw documents land in a Bronze layer, are classified and sanitized in Silver, and emerge as cleared, health-scored assets in Gold. The Gold layer feeds the SQL Warehouse, the Metric View, the triage classifier, and the Vector Search index. The Databricks App reads from all of these through a single governed access layer enforced by Unity Catalog.

---

## Concrete Business Outcomes

| Outcome | How the Demo Shows It |
|---|---|
| **Reduce sanitization review time** | AI triage routes documents automatically; reviewers confirm rather than discover; the classifier improves weekly |
| **Make prior work findable** | Semantic + keyword search with entitlement-aware scope presets; a consultant finds relevant assets in seconds |
| **Quantify knowledge health** | Metric Views surface freshness, reuse rates, and coverage gaps; the hub owner can act on data, not intuition |
| **Govern access without friction** | Unity Catalog entitlements are enforced at retrieval; cleared assets are discoverable, ungoverned assets are not |
| **Build a feedback loop** | Every reviewer decision, every assistant rating, every reuse event feeds back into the models and the corpus |
| **Audit everything** | MLflow traces every agent turn; Lakebase records every taxonomy change, every reviewer decision, every feedback signal |

---

## Where This Fits in Professional Services

Knowledge management is a perennial challenge in professional services, but the problem has become acute for three reasons:

1. **Scale:** Firms are generating more documents than ever, across more systems, with more regulatory sensitivity around client data
2. **AI readiness:** Firms want to build AI assistants over their knowledge base, but the knowledge base is ungoverned — the AI is only as good as the corpus it retrieves from
3. **Talent:** Senior practitioners spend time on manual review and search that should be spent on client work

The Knowledge Intelligence Hub positions Databricks as the platform that solves the **data foundation problem** for knowledge AI — not just the inference layer, but the full lifecycle from ingestion through governance through discovery. This is a differentiated message in a market where most AI knowledge tools assume the data is already clean and governed.

The demo is relevant to:
- **Management consulting firms** (the primary persona, illustrated by the fictional Meridian Advisory)
- **Legal and professional services firms** with ethical-wall requirements and document-heavy workflows
- **Financial advisory and investment banking** practices with strict confidentiality tiers
- **Any knowledge-intensive firm** that wants to turn its accumulated IP into a governed, reusable, AI-ready asset

---

## Key Databricks Product Moments in the Demo

| Demo Moment | Product Highlighted |
|---|---|
| Document uploaded → AI entity detection fires in real time | Model Serving, AI Functions |
| Reviewer confirms redaction → label recorded, retraining scheduled | MLflow, Lakeflow Jobs |
| Hub owner re-tags corpus with one click | AI Functions, SQL Warehouse |
| Knowledge health KPIs update live | AI/BI Metric Views |
| Consultant narrows scope to their practice and industry | Unity Catalog (entitlements), Vector Search |
| Consultant asks "find me M&A frameworks in Financial Services" | Vector Search (semantic), SQL Warehouse (keyword) |
| Assistant answers "how many cleared assets are there per practice?" | Genie (NL → SQL), Model Serving |
| User clicks "View trace" on an assistant message | MLflow tracing |
| User gives thumbs down with a rationale | MLflow assessments, Lakebase |
| Admin publishes a taxonomy change → impact preview shown | Lakebase, SQL Warehouse |

---

## Summary

The Knowledge Intelligence Hub demonstrates that Databricks is not just a platform for building AI applications — it is the platform for governing the data those applications depend on. In professional services, where the data is sensitive, the access rules are complex, and the value of the corpus compounds over time, that governance layer is the product. The demo shows a complete, working lifecycle: from raw document to governed, findable, AI-ready knowledge asset, with every step traceable, auditable, and improvable.