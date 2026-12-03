# Meridian Wealth Advisor Intelligence (Meridian Partners) — Demo Script

> **Sub-industry:** Wealth & Asset Management — Alternative Investments (`wam_altinv`)  
> **Runtime:** ~5 minutes  
> **Primary persona:** Wealth Advisor (with a brief switch to Leadership at the end)  
> **Core message:** Databricks unifies *structured household/portfolio analytics* and *unstructured trust & estate documents* into a single **governed** advisor workspace, then uses **agentic AI** to surface opportunities and draft outreach—grounded in evidence and auditable.

---

## Narrative (use this framing up front)

### Pain (what’s broken today)
- Advisors and trust teams start the day **context-switching** across CRM notes, portfolio systems, document repositories, and reporting tools.
- Trust & estate work is **document-heavy** and **high-risk**: key clauses and beneficiary structures are buried in long legal documents.
- AI tools often feel like **black boxes**—hard to trust without citations, governance, and an audit trail.

### Outcome (what this demo shows)
- A single **Databricks App** that brings together:
  - **360° household view** (KPIs + relationship insights)
  - **Trust & estate complexity** (beneficiary map, trust inventory, complex assets)
  - **Clause-level document intelligence** with citations
  - **Agent orchestration** that drafts client outreach with human approval
  - **Leadership roll-up** across advisors
  - **Natural-language analytics** via **AI/BI Genie**
- All governed through **Unity Catalog** and powered by **Databricks SQL**, **Model Serving**, **Vector Search**, and **Lakebase** for operational state.

> **Important demo note (say once):** All households, beneficiaries, documents, and figures are synthetic and fabricated for illustration—no real client data or PII.

---

## What to demo (5-minute talk track)

### 0) Set the stage (0:00–0:30)
**Show:** App landing in the advisor persona, with a single household selected.

**Say:**
- “This is a wealth advisor’s morning in one governed workspace—household KPIs, relationship insights, trust & estate complexity, and document intelligence—without jumping between systems.”
- “Everything you’ll see is backed by governed data and documents, and the AI outputs are grounded with evidence.”

**Value to emphasize:** One application experience, built on Databricks, replacing fragmented workflows.

**Databricks products to name:** **Databricks Apps**, **Unity Catalog** (governance)

---

### 1) Home / Advisor Cockpit — “What should I care about today?” (0:30–1:20)
**Show:** The household 360 view:
- KPI row (managed assets, held-away estimate, wallet share, trust entities, attrition risk)
- “Top Insight” cards (AI-surfaced)

**Say:**
- “Up top are the core relationship KPIs—managed assets, held-away estimates, wallet share, trust complexity, and risk.”
- “The key is the AI-surfaced insights: they’re not generic nudges. Each insight is tied to household context and comes with evidence—so it’s not a black box.”

**Do:** Click into the **growth/opportunity** insight (the one that leads to an opportunity detail).

**Value to emphasize:** AI prioritization + evidence-backed insights for action.

**Databricks products to name:** **Databricks SQL (SQL Warehouse)** for analytics; **Unity Catalog** for governed tables.

---

### 2) Opportunity Detail — “Why is this an opportunity?” (1:20–2:00)
**Show:** Opportunity detail view:
- Estimated value, conversion probability, wallet share
- Recommended next steps
- Source evidence (advisor notes + financial data)

**Say:**
- “This is an opportunity tied to a specific trust/estate situation—not just ‘call the client.’”
- “Notice the grounding: the system shows the evidence behind the recommendation, including relationship context and structured household data.”

**Do:** Click **Draft outreach** (or equivalent CTA that moves into the agent workflow).

**Value to emphasize:** From insight → explainability → next best action.

**Databricks products to name:** **Mosaic AI / GenAI** (agentic reasoning), **Unity Catalog** (governed evidence sources)

---

### 3) Agent Orchestration — “From insight to drafted outreach, with human control” (2:00–2:50)
**Show:** Agent cascade / orchestration screen:
- Multi-step cascade (analysis → trust clause review → recommendation)
- Draft outreach email
- Human-in-the-loop controls (edit/approve)

**Say:**
- “Here’s the agent cascade—multiple steps that assemble the recommendation and produce a draft outreach email.”
- “This is where AI becomes a workflow participant: it drafts, but the advisor stays in control—review, edit, approve.”

**Optional (if asked):**
- “Drafts are persisted operationally so the experience is reliable and repeatable.”

**Value to emphasize:** Agentic workflow + human approval + operational reliability.

**Databricks products to name:** **Model Serving** (LLM-backed drafting), **Lakebase** (operational persistence), **Mosaic AI** (agent orchestration)

> **What is *not* shown in this repo as a live security boundary:** Persona switching is a demo affordance (in-app state), not enforced row-level security in the UI. Governance/RBAC should be described verbally as a platform capability.

---

### 4) Trust & Estate Services — “Make complexity legible” (2:50–3:50)
**Show:** Trust & estate screen:
- Trust inventory with “review needed”
- Family & beneficiary map
- Complex assets overview
- Document inventory (open PDFs inline if desired)

**Say:**
- “This is where trust complexity becomes navigable: trust inventory, beneficiary relationships, and complex assets in one place.”
- “The beneficiary map helps explain *why* a restructure is needed—who benefits, who controls, and where conflicts can arise.”
- “And the document inventory is directly connected—these are the underlying documents the AI is analyzing.”

**Do:** Navigate to **Clause Intelligence** (from the trust document flagged for analysis, or via the left nav).

**Value to emphasize:** Trust/estate workflows require both structured data and unstructured documents—Databricks supports both under one governance model.

**Databricks products to name:** **Unity Catalog Volumes / Files** (document storage & serving), **Databricks Apps**

---

### 5) Clause Intelligence — “Clause-level review with citations” (3:50–4:30)
**Show:** Clause intelligence view:
- Detected clauses
- Plain-English interpretation + next steps
- Risk/suitability indicator
- Citations (article/page/line) and “view original document” option

**Say:**
- “This is clause-level document intelligence: the system identifies key clauses, explains them in plain English, and—most importantly—provides citations back to the source.”
- “That’s what makes this usable in regulated environments: you can audit the reasoning and go straight to the evidence.”

**Value to emphasize:** Grounded AI + citations for compliance and trust.

**Databricks products to name:** **Vector Search** + **Knowledge Assistant** (RAG over documents), **Unity Catalog** (governance)

> **If asked about document processing:** The repo provisions Vector Search and a Knowledge Assistant via automation scripts; the app itself presents the outputs and citations. The detailed chunking/indexing pipeline UI is not demonstrated directly in the app.

---

### 6) Leadership Dashboard (brief) — “Firm-wide visibility with drill-in evidence” (4:30–4:50)
**Show:** Switch persona to leader; open leadership dashboard KPI cards and evidence popouts.

**Say:**
- “Now zooming out: leadership sees aggregated KPIs across advisors, with AI insights and evidence behind each metric.”
- “The point isn’t these exact KPIs—it’s that leadership can move from a headline metric to supporting signals quickly.”

**Value to emphasize:** Executive visibility + evidence-backed insights.

**Databricks products to name:** **Databricks SQL**, **Unity Catalog**

---

### 7) Close with Genie — “Ask questions in plain English” (4:50–5:00)
**Show:** Embedded **AI/BI Genie** page (or open the assistant surface if already visible).

**Say:**
- “To close: advisors and leaders can ask natural-language questions over governed data using Genie—no SQL required.”
- “This is governed by Unity Catalog, so access and auditability are consistent with the rest of the platform.”

**Value to emphasize:** Self-serve analytics + governance.

**Databricks products to name:** **AI/BI Genie**, **Unity Catalog**

---

## Suggested questions (safe, demo-friendly)
Use one question that’s clearly structured-data oriented:
- “Which households have the highest wallet share expansion potential?”

And one that implies multi-step reasoning across the experience:
- “What are the top next actions for this household, and what evidence supports them?”

---

## What this demo does *not* claim (be explicit if asked)
- **Persona switching is not a security boundary** in the app; it’s a demo affordance. Real enforcement would be done with platform governance (e.g., Unity Catalog permissions and row/column controls), but that is not implemented as an in-app security control here.
- The app shows **embedded Genie** and **agent-driven chat**, but it does not expose a full “agent builder UI” inside the app itself—provisioning is automated externally.

---

## Databricks products & where they show up (quick mapping)
- **Databricks Apps**: the full UI experience (advisor + trust + leadership workflows)
- **Unity Catalog**: governance for structured tables and document storage
- **Databricks SQL (SQL Warehouse)**: all dashboard/query-driven widgets
- **AI/BI Genie**: natural-language analytics embedded in the app
- **Mosaic AI / Model Serving**: agentic drafting and chat-style experiences
- **Vector Search + Knowledge Assistant**: retrieval over unstructured documents with citations
- **Lakebase**: operational persistence for app state (e.g., cached/durable outputs and CRUD-style interactions)

---

## Closing line (memorize)
“Databricks turns a fragmented advisor morning into one governed workflow—insights, evidence, document intelligence, and drafted outreach—so teams spend less time searching and more time advising.”