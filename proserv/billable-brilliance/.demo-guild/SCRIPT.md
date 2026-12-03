# Billable Brilliance (ProServ) — Demo Script (5 minutes)

## Demo positioning (what this is / who it’s for)
**Audience persona:** CFO / COO / Head of Delivery at a professional services firm (consulting, staffing, systems integration) where margin is driven by billable people.

**Core story:** Demand is rising, but the firm is leaking margin due to (1) utilization drift, (2) expensive contractor backfills for scarce skills, and (3) unstaffed pipeline. This demo shows how Databricks makes the leak visible and then enables action—staffing and resource swaps—using governed data + AI.

**What’s in the repo (confirmed):**
- A **Databricks App** (Flask) with four main screens: **Home**, **Talent Matching**, **Analytics**, **Resource Management**.
- **Unity Catalog** schema + managed **Volume** for documents.
- A **Workflows Job** that loads a **seed snapshot** (deterministic demo data), creates **Vector Search** indexes, and creates a **Genie Space**.
- An **AI/BI Dashboard** embedded in the app.
- Use of **Foundation Model endpoints** for chat and embeddings (via Databricks-hosted model serving APIs).
- A teardown job to remove job-created resources.

**What is *not* present (say plainly if asked):**
- No Lakehouse Monitoring, DLT pipelines, or MLflow training workflow is defined in this bundle.
- No explicit “agent framework” implementation is provided; the UI labels a “Multi-Agent Supervisor,” but the repo shows a chat drawer powered by an LLM call pattern (not a multi-agent orchestration framework).

---

## Architecture (1 slide / 20 seconds, optional)
**Databricks products used:**
- **Unity Catalog** for governed tables + permissions
- **Databricks SQL Warehouse** for all app queries
- **Vector Search** (delta-sync indexes) for semantic matching (employees + documents)
- **AI/BI Dashboards** embedded for exec analytics
- **Genie** for natural-language Q&A over governed tables
- **Databricks Apps** to deliver the end-user experience

**Value statement:** “One governed platform for BI + AI + action—no data export, no separate vector DB, no separate app hosting.”

---

## 5-minute walkthrough (what to click + what to say)

### 0:00–0:30 — Home: set the stakes
**Show:** App **Home** screen with navigation tiles.

**Say:**
- “This is a CFO/COO command center for a services business—where margin is the product of staffing decisions.”
- “We’ll go from *visibility* (what’s happening) to *action* (who to staff / who to swap) using the same governed data.”

**Emphasize value:**
- Single experience delivered as a **Databricks App**.
- Everything runs against **Unity Catalog** + **SQL Warehouse**.

---

### 0:30–2:00 — Analytics: make the margin leak obvious (AI/BI + Genie)
**Show:** **Analytics** tab with the embedded **AI/BI dashboard**.

**Say (talk track):**
- “First, we quantify the problem: utilization trends, outsourcing/contractor cost trends, and the gap between sold work and open headcount.”
- “Notice the pattern: demand is rising, but we’re paying a premium for scarce skills and leaving revenue unstaffed.”

**Optional interaction (if Genie panel is visible in the embedded dashboard):**
- Ask a natural-language question like:
  - *“What’s driving outsourcing costs?”*
  - *“Which skills have the biggest demand vs supply gap?”*

**What’s happening under the hood (brief):**
- Dashboard queries run on a **SQL Warehouse**.
- Genie answers questions by generating SQL over the same governed tables (enhanced by table/column comments in the dataset).

**Emphasize value:**
- Exec-ready BI + conversational analytics in one place.
- Governance: same permissions, same catalog controls.

---

### 2:00–3:15 — Talent Matching: staff the pipeline with semantic search (Vector Search)
**Show:** **Talent Matching** tab.

**Do:**
1. Select an RFP from the dropdown.
2. Keep defaults (or set an illustrative example budget/duration/margin).
3. Click **Find Matches**.

**Say:**
- “Now we move from insight to staffing action. For an incoming RFP, we match required skills to available talent.”
- “This isn’t keyword search—this is semantic matching powered by **Vector Search** over employee skill embeddings.”

**Point out on results:**
- Ranked candidates with match grades (A+/A/B…).
- Candidate attributes like region, service line, rate/margin fields (as provided by the dataset).

**Emphasize value:**
- **Vector Search** indexes are built directly from Delta tables (delta-sync), governed in UC.
- No separate vector database to manage.

---

### 3:15–4:00 — Review Team: reserve a team + generate an RFP response PDF (operational workflow)
**Show:** Select a few candidates → **Review Team**.

**Do:**
1. Check a few candidates.
2. Click **Review Team**.
3. Click **Reserve Resources**.

**Say:**
- “Once we’ve got a shortlist, we can reserve resources—so staffing decisions become trackable actions, not spreadsheets.”
- “This is where the CFO/COO cares: cost over 12/24 weeks and average margin indicators.”

**If time permits / if exposed in UI flow:**
- Mention export options (CSV/JSON/report text are visible in the Talent Matching export tab).
- The repo also includes a **PDF generation service** for professional documents (RFP response and staffing change summary). If the UI path is available in your build, demonstrate it; if not, state: “PDF generation capability exists in the app backend; the exact UI trigger may vary by version.”

**Emphasize value:**
- Operational workflow on top of governed data.
- Repeatable artifacts (exports / PDFs) for downstream processes.

---

### 4:00–5:00 — Resource Management: fix margin by swapping expensive seats (Vector Search + LLM explanations)
**Show:** **Resource Management** (Resource Command Center).

**Say:**
- “This is the CFO moment: we can see which active projects are below margin target and *why*—often a senior-heavy or contractor-heavy staffing mix.”
- “Then we take action: identify a flagged seat and find swap candidates from the bench.”

**Do (recommended flow):**
1. Open a project that is below target margin.
2. Drill into staffing details (per-seat margins).
3. Use **Find candidates** / swap workflow if available in your UI build.
4. Open the **AI Assistant** chat drawer and ask:
   - *“Why is this project below target margin, and what swap would you recommend?”*
   - *“Who on the bench can cover the AI/SQL gap?”*

**What’s happening under the hood (brief, accurate to repo):**
- Project + staffing metrics come from SQL queries on the warehouse.
- Candidate search uses **Vector Search** (with a SQL fallback if the index is unavailable).
- The chat drawer uses a **Foundation Model endpoint** for explanations and Q&A.

**Emphasize value:**
- Closed loop: **detect → recommend → simulate impact → act**.
- AI is grounded in governed enterprise data (UC + SQL), not copy/paste into external tools.

---

## Key value messages to reinforce (sound bites)
- **“One platform for BI + AI + action.”** Dashboard + Genie + semantic search + operational app in Databricks.
- **“Governed and secure by default.”** Unity Catalog controls tables, volumes, and Vector Search indexes.
- **“No brittle setup.”** Seed snapshot loads deterministically; demo doesn’t depend on LLM generation at install time.
- **“Vector Search is native.”** Delta-sync indexes over Delta tables—no external vector DB.

---

## Suggested Q&A prompts (safe, repeatable)
Use these during Analytics / Resource Management chat:
- “Which skills have the largest demand vs supply gap?”
- “Why are contractor costs projected to rise?”
- “Which projects are most below margin target?”
- “Who is available on the bench with AI and SQL skills?”
- “What swap would improve margin the most on this project?”

---

## Demo readiness checklist (for the SA running it)
Before presenting, confirm:
- The **Databricks App** is running and can access the bound **SQL Warehouse**.
- Demo tables exist in **{catalog}.{schema}** (avoid naming them in the talk track).
- **Vector Search** endpoint and indexes are **ready**.
- The embedded **AI/BI dashboard** renders in the Analytics tab.
- The **Genie Space** exists and the app can discover its ID from configuration stored in a table (or via an override environment variable).

---

## Notes on portability / reusability (why this is a good guild asset)
- Deployed as a **Databricks Asset Bundle** with variables for catalog/schema/warehouse/model endpoints.
- Uses workspace-native **Foundation Model endpoints** (no external API keys required).
- Includes a **teardown workflow** to cleanly remove job-created resources (Genie space, Vector Search indexes, demo tables), enabling repeatable demos across workspaces.