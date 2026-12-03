# Insurance Distribution Optimization — Demo Script

## Overview

This is a ~5-minute walkthrough of the **Insurance Distribution Optimization** Databricks App, built for a fictional insurer ("Haven Insurance" — all data is synthetic). The demo surfaces how Databricks unifies analytics, AI-powered natural language querying, intelligent agent matching, and LLM-generated outreach into a single, governed platform — deployed as a **Databricks App** backed by **Unity Catalog**, **AI/BI Dashboards**, **Genie**, and a **Model Serving** endpoint.

---

## Demo Script / Talk Track

### 0 — Setup & Context (Before the Call)

**What to do:** Deploy the app to your workspace using the automated setup script, verify all views load, and open the app URL in a browser tab. Keep the Databricks workspace open in a second tab for architecture callouts.

**What to say (framing):**

> "Insurance distribution is one of the most operationally complex parts of the business — you have captive agents, independent agencies, renewal pipelines, and customer satisfaction all moving at once, across different systems. Today I want to show you how Databricks brings all of that together in a single, governed platform — from dashboards your ops team uses every day, to a natural language data assistant, to AI-generated agent outreach — all without stitching together separate tools."

---

### 1 — The App: Three Personas, One Platform (0:00–0:45)

**What to show:** The app's sidebar. Point out the persona selector — **Insurer Non-Captive**, **Insurer Captive**, and **Agents** — and the navigation items that change per persona.

**What to say:**

> "The app is organized around three distribution personas. A distribution manager overseeing independent agencies sees different views than a captive insurer managing their own agent force — and an individual agent sees their own queue. All three personas are served from the same governed data in Unity Catalog. Let's start with the non-captive insurer view."

**Value to emphasize:** Single platform, role-appropriate views, no data duplication.

---

### 2 — Non-Captive Analytics: Agency Distribution Dashboard (0:45–1:30)

**What to show:** Navigate to **Analytics** under the Non-Captive persona. An embedded **AI/BI Lakeview Dashboard** loads inside the app. Point out:
- Policy issuance breakdown by agency (bar chart)
- Policy type distribution (pie chart)
- Renewal pipeline table with color-coded "days since policy issued" (red = approaching renewal, yellow = time remaining)
- Agency filter at the top

**What to say:**

> "This is a live AI/BI Dashboard embedded directly in the app — no separate BI tool, no copy of the data. The renewal pipeline table is particularly useful: color coding tells the agency manager at a glance which customers are approaching their renewal window. That's computed directly from the policy issued date in Unity Catalog — no manual refresh, no spreadsheet."

> "The agency filter at the top is cross-dataset — it filters both the historical pipeline and the current leads view simultaneously."

**Value to emphasize:** AI/BI Dashboards embedded via OAuth — no separate login, governed by Unity Catalog, always fresh.

---

### 3 — Non-Captive Genie: Natural Language Data Assistant (1:30–2:15)

**What to show:** Navigate to **Data Assistant** under the Non-Captive persona. A Genie-powered chat interface appears. Use one of the pre-built sample questions — for example:

> *"What policy type has the highest appetite right now across all of my agencies?"*

Watch Genie generate a SQL query against the Unity Catalog tables and return a formatted result table.

Then ask a follow-up:

> *"Show me the agency with the highest percentage decrease in issuance."*

**What to say:**

> "This is Databricks Genie — a natural language interface directly over the governed data in Unity Catalog. The distribution manager doesn't need to know SQL. They ask a business question, Genie translates it to SQL, runs it against the live tables, and returns the answer. Notice the conversation is stateful — I can ask follow-up questions and Genie maintains context."

> "The Genie space is pre-configured with business context: it knows that 'appetite' means recent policy issuance volume, it knows the product types, and it has example SQL queries curated for this domain — so answers are accurate out of the box."

**Value to emphasize:** Genie democratizes data access for non-technical users; domain-specific tuning via example SQL and text instructions; governed by Unity Catalog permissions.

---

### 4 — Captive Insurer: NPS Dashboard (2:15–2:45)

**What to show:** Switch the persona selector to **Insurer Captive**. Navigate to **NPS**. An embedded AI/BI Dashboard shows:
- Company-level NPS score (counter widget)
- Promoter / Passive / Detractor counts
- NPS by product type (bar chart)
- NPS by supervisor and by region (bar charts)
- Agent-level NPS table with filters for agent, supervisor, and region

**What to say:**

> "For the captive insurer, customer satisfaction is a first-class metric. This NPS dashboard is computed directly from customer ratings on closed, converted requests — no manual survey aggregation. A distribution manager can immediately see which product lines or regions are dragging down NPS, and drill to the individual agent level."

**Value to emphasize:** Complex metric (NPS = promoters% − detractors%) computed in SQL at query time, always current, embedded in the same governed app.

---

### 5 — Agent Matching & Approval Workflow (2:45–3:30)

**What to show:** Navigate to **Agent Matching** under the Captive persona. Two tables load asynchronously:
1. **Agent Matching table** — open requests with customer, product, amount, assigned agent, and a matching score
2. **Agent Availability table** — agents with expertise, location, ratings, and current request load; filterable by agent name, expertise, and location

Point out the **Change Agent** dropdown on each matching row and the **Approve** button.

**What to say:**

> "This is where the distribution manager closes the loop. The matching score is computed from the data — it surfaces which agent is the best fit for each open request based on expertise, location, and capacity. The manager can override the suggested agent using the dropdown, then approve. Every approval is logged in the review log below with a timestamp and the user who acted."

> "This is a human-in-the-loop workflow — the AI surfaces the recommendation, the manager retains control. That's the right model for regulated industries."

**Value to emphasize:** AI-assisted decisioning with human oversight; audit trail; data-driven agent matching from Unity Catalog.

---

### 6 — Agent View: Request Queue & LLM-Generated Outreach (3:30–4:30)

**What to show:** Switch to the **Agents** persona. Navigate to **Broker/Agent**. Two sections appear:
1. **Request Queue** — the agent's assigned open requests (customer, product type, amount, location, request date), loaded live from Unity Catalog
2. **Leads Engagement** — click any row in the queue; the app calls the **Model Serving** endpoint and generates a personalized outreach email in real time

Point out:
- The email subject and body populate automatically after selecting a row
- For renewal requests, a **Personalization Event** field appears (sourced from the social events table in Unity Catalog)
- The **Send** button marks the email as sent and logs it in the Recent Activity table

**What to say:**

> "Now we're in the agent's view. Their request queue is pulled live from Unity Catalog — only their assigned, open requests. When they click a row, the app calls a Databricks-hosted LLM endpoint and generates a personalized email draft in seconds. For renewals, it even pulls in life events — a job change, a new business — to make the outreach contextually relevant."

> "The agent reviews the draft, hits Send, and it's logged. No copy-paste from a separate tool, no manual lookup. The LLM is governed through Databricks Model Serving — the same access controls, the same audit trail."

**Value to emphasize:** LLM-powered personalization grounded in governed data; Model Serving integration; agent productivity without replacing human judgment.

---

### 7 — Architecture Callout & Close (4:30–5:00)

**What to say:**

> "Let me step back and show you what's powering all of this. Everything you just saw runs on a single Databricks platform:
>
> - **Unity Catalog** governs 14 tables — agents, customers, policies, requests, assignments, NPS ratings, social events — with fine-grained access control. The app's service principal has exactly the permissions it needs, nothing more.
> - **AI/BI Dashboards** are embedded via OAuth — no separate BI license, no data copy.
> - **Genie** provides natural language querying over those same governed tables, with domain-specific tuning.
> - **Model Serving** powers the LLM email generation — a hosted endpoint, no external API keys.
> - **Databricks Apps** hosts the entire front end — the Flask application, the routing, the OAuth flows — all deployed and managed through the Databricks bundle, with zero infrastructure to manage.
>
> The entire demo deploys from a single command. Teardown is equally clean. That's the value of the Data Intelligence Platform — not five tools stitched together, but one."

**Value to emphasize:** Platform consolidation; governance by default; reproducible deployment via Databricks Asset Bundles; production-ready, not a prototype.

---

## Key Talking Points Summary

| Capability | Databricks Product | Business Value |
|---|---|---|
| Embedded analytics (captive, non-captive, agent, NPS views) | AI/BI Lakeview Dashboards | Always-current, governed, no separate BI tool |
| Natural language data querying | Genie | Self-service analytics for non-technical users |
| AI-assisted agent matching with human approval | Databricks App + Unity Catalog | Human-in-the-loop decisioning, audit trail |
| LLM-generated personalized outreach | Model Serving | Agent productivity, contextually relevant emails |
| Governed data foundation | Unity Catalog | Fine-grained access, single source of truth |
| Zero-infrastructure deployment | Databricks Apps + Asset Bundles | Reproducible, production-ready, no DevOps overhead |

---

## Common Objections & Responses

**"We already have a BI tool."**
> "The dashboards here are embedded — your existing BI investments don't go away. What Databricks adds is the governed data layer underneath, and the ability to go from dashboard to natural language query to AI-generated action in the same platform, without moving data."

**"How is the LLM grounded in our data?"**
> "The email generation calls a Databricks-hosted model endpoint with context pulled directly from Unity Catalog — the customer's product type, location, amount, and life events. The model doesn't hallucinate product details because the details come from your governed tables, not from the model's training data."

**"Who manages the agent matching score?"**
> "The matching score is computed from your data — agent expertise, location, ratings, and current load. It's a SQL query over Unity Catalog tables, fully auditable and adjustable. The manager always has the final say."

---

*All data in this demo is synthetic. "Haven Insurance" is a fictional brand.*