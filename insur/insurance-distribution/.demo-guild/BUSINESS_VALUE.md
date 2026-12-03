# Insurance Distribution Optimization — Databricks Demo Business Value

## Executive Summary

Insurance carriers and managing general agents (MGAs) struggle to connect the right customer to the right agent at the right moment — across both captive and non-captive distribution channels. This demo shows how the **Databricks Data Intelligence Platform** unifies distribution data, embeds AI-powered analytics directly into agent and supervisor workflows, and enables natural-language exploration of performance and customer satisfaction data — all within a single, governed platform.

---

## Business Context & Customer Pain

### The Distribution Problem

Insurance distribution is operationally complex. Carriers and MGAs manage two fundamentally different channel types simultaneously:

- **Captive channels** — dedicated agents who represent only the carrier, organized under supervisors, handling quote requests, renewals, and new business across product lines (auto, home, life, commercial, etc.)
- **Non-captive (independent agency) channels** — external brokers and agencies that place business across multiple carriers, where the carrier must compete for the agent's attention and track appetite, conversion probability, and policy issuance trends

In both channels, distribution leaders face the same core pain points:

| Pain Point | Business Impact |
|---|---|
| No unified view of agent performance across products, regions, and request types | Supervisors cannot identify underperforming agents or redistribute workload proactively |
| Manual or rules-based agent-to-customer matching | High-value leads are assigned to agents with mismatched expertise or capacity, reducing conversion rates |
| No real-time visibility into non-captive agency appetite and renewal risk | Carriers miss renewal windows and lose policies to competitors |
| Customer satisfaction (NPS) data siloed from distribution operations | Agents with low NPS scores continue receiving high-value assignments without intervention |
| Agents lack personalized outreach tools | Generic follow-up emails reduce engagement and conversion on assigned leads |
| Data and analytics live in separate systems from the agent's daily workflow | Insights are not actionable at the point of decision |

### Target Personas

This demo is designed to resonate with multiple stakeholders in a single conversation:

| Persona | What They See in the Demo |
|---|---|
| **Chief Distribution Officer / VP of Distribution** | Unified captive and non-captive analytics, NPS trends, conversion rates by product and region |
| **Regional Sales Manager / Supervisor** | Agent-level performance dashboards, matching approval workflow, ability to reassign leads |
| **Captive Agent / Broker** | Personal request queue, AI-drafted outreach emails, life-event personalization signals |
| **Data & Analytics Leader** | Governed Delta Lake tables in Unity Catalog, AI/BI dashboards, Genie natural-language interface, no-code data exploration |
| **IT / Platform Engineering** | Declarative bundle deployment, no hardcoded credentials, serverless compute, reproducible setup/teardown |

---

## Demo Narrative

The demo is framed around a fictional carrier — **Haven Insurance** (an illustrative example) — operating both captive and non-captive distribution channels. The application presents three distinct user experiences, selectable from a sidebar dropdown:

### 1. Insurer Non-Captive View

A distribution manager overseeing independent agencies needs to understand which agencies are writing the most business, which policy types have the highest current appetite, and which customers are approaching renewal windows.

- An **AI/BI Dashboard** (Lakeview) shows agency-level policy issuance trends, breakdown by policy type, and a prioritized lead list ranked by conversion probability — including time elapsed since the lead was received.
- A **Genie Data Space** allows the manager to ask natural-language questions such as *"What policy type has the highest appetite right now across all of my agencies?"* or *"Show the agency with the highest percentage decrease in issuance"* — and receive SQL-backed answers directly from the governed data in Unity Catalog.
- The renewal risk view highlights customers whose policies were issued approximately 9–10 months ago (i.e., approaching annual renewal), color-coded by urgency.

### 2. Insurer Captive View

A regional supervisor managing a team of captive agents needs to monitor open and closed request pipelines, track conversion rates by product and agent, understand geographic distribution of demand, and ensure high-value leads are matched to the right agents.

- An **AI/BI Dashboard** provides a choropleth map of open requests by US region, monthly request volume by product type, and conversion rate KPIs (overall, new business, and renewal).
- An **NPS Dashboard** surfaces company-level Net Promoter Score alongside agent-level and product-level NPS breakdowns — calculated directly from customer ratings on closed, converted requests.
- A **Genie Data Space** enables supervisors to ask questions like *"Which activity type had the lowest conversion rate?"* or *"Show top 5 agents with the highest average NPS"* without writing SQL.
- An **Agent Matching Approval** workflow presents the supervisor with a ranked list of open requests matched to available agents by a scoring algorithm. The supervisor can review agent availability (filtered by expertise and location), override the suggested assignment, approve it, and the action is logged in a review audit trail.

### 3. Agent View

An individual captive agent needs to prioritize their assigned request queue and engage leads effectively.

- A **Request Queue** shows all open requests assigned to the agent, ordered by date, with customer name, product type, location, and amount.
- Clicking any request triggers **LLM-generated outreach email drafting** via a Databricks-hosted model endpoint. The email is personalized to the customer's product type, request type (new business vs. renewal), and — for renewal requests — any relevant life events (e.g., marriage, new business formation) retrieved from a social events table in Unity Catalog.
- The agent can review the AI-drafted email and send it with one click, with the action logged in a recent activity feed.

---

## Databricks Products Demonstrated

| Product | Role in the Demo |
|---|---|
| **Unity Catalog** | Governs all 14 Delta Lake tables ({catalog}.{schema}.*) with fine-grained access control; the app's service principal is granted only SELECT on seeded tables |
| **Delta Lake** | Storage format for all distribution, agent, customer, policy, and NPS data |
| **AI/BI Dashboards (Lakeview)** | Four embedded dashboards (captive, non-captive, agent, NPS) rendered inside the Databricks App via OAuth-secured iframe embedding |
| **Genie (AI/BI Genie Spaces)** | Two Genie spaces (NPS/captive and non-captive) with curated example SQL, join specs, and text instructions; embedded in the app for natural-language data exploration |
| **Databricks Apps** | Hosts the Flask web application; wires warehouse, model endpoint, Genie spaces, and dashboards to the app's service principal automatically via the bundle resource graph |
| **Databricks SQL (Serverless Warehouse)** | Executes all dashboard queries, Genie queries, and direct SQL calls from the app (agent data, request queue, matching data, life events) |
| **Model Serving (Foundation Model APIs)** | Provides the LLM endpoint used for AI-drafted agent outreach email generation; accessed by the app via the `serving_endpoint` app resource |
| **Databricks Asset Bundles (DABs)** | Declarative infrastructure-as-code packaging the entire demo: app, dashboards, Genie spaces, seed job, permissions, and environment variables — deployable to any workspace with a single command |
| **Databricks Workflows (Jobs)** | Seed data job creates the schema, loads 14 Delta tables from CSV, and grants the app service principal read access — runs automatically during setup |

---

## Data Model

The demo is backed by 14 synthetic Delta Lake tables organized into two logical domains:

**Captive Distribution Domain**

| Table | Description |
|---|---|
| `agent` | Agent profiles: expertise, location, supervisor, ratings, request load |
| `agent_activity` | Activity log per request: call, email, message events with timestamps |
| `assignment` | Agent-to-request matching records with matching scores and reassignment history |
| `customer` | Customer profiles with NPS ratings |
| `policy` | Issued policies with premium, coverage, renewal dates, and channel |
| `product` | Product catalog: type and category |
| `region` | Geographic region reference with coordinates |
| `request` | Quote/renewal requests: status, amount, conversion flag, request type |
| `social_event` | Customer life events (e.g., marriage, business formation) for personalization |
| `supervisor` | Supervisor reference table |

**Non-Captive Distribution Domain**

| Table | Description |
|---|---|
| `bi_customers` | Current business insurance leads with conversion probability scores |
| `bi_customers_hist` | Historical business insurance policy issuance by agency |
| `pi_customers` | Current personal insurance leads with conversion probability scores |
| `pi_customers_hist` | Historical personal insurance policy issuance by agency |

All data is fully synthetic. No real customer, agent, or carrier data is used.

---

## Business Value & Concrete Outcomes

### Quantifiable Levers

| Outcome | How the Demo Addresses It |
|---|---|
| **Increased conversion rates** | Intelligent agent matching (by expertise, location, and capacity score) routes high-value leads to the best-fit agent; supervisors can override and approve in a governed workflow |
| **Reduced renewal churn** | Non-captive renewal risk view surfaces customers approaching policy expiration; agents receive AI-personalized renewal outreach emails |
| **Improved agent productivity** | Request queue prioritization and one-click AI email drafting reduce time spent on manual outreach |
| **Higher customer satisfaction (NPS)** | NPS dashboard enables supervisors to identify low-performing agents and product lines before churn accelerates |
| **Faster time-to-insight for distribution leaders** | Genie natural-language interface eliminates the need to write SQL or wait for analyst reports |
| **Reduced IT overhead** | Declarative bundle deployment means the entire demo environment — including permissions, compute, and AI resources — can be stood up or torn down in minutes |

### Platform Differentiation

- **Single platform, no stitching**: Analytics, AI, data governance, and the operational application all run on Databricks — no separate BI tool, no separate LLM API contract, no separate identity system.
- **Governed AI**: The LLM email generation and Genie natural-language queries both operate within Unity Catalog's permission model — the app's service principal can only access the tables it was explicitly granted.
- **Embedded intelligence**: Dashboards and Genie are not links to separate tools — they are embedded directly in the agent and supervisor workflow via OAuth-secured iframes, making AI/BI a native part of the distribution experience.
- **Reproducible, auditable deployment**: The Databricks Asset Bundle is the single source of truth for all infrastructure. No credentials, workspace IDs, or resource IDs are hardcoded anywhere in the application source.

---

## Sub-Industry Fit

This demo is positioned for **P&C and commercial lines carriers, MGAs, and insurance holding companies** that distribute through both captive and independent agency channels. It is particularly relevant for organizations that:

- Are consolidating distribution data from multiple agency management systems (AMS) or CRMs onto a modern data platform
- Want to apply AI/ML to agent matching, lead scoring, or renewal prediction without building a separate ML platform
- Need to give distribution leaders and agents self-service analytics without exposing raw data or requiring SQL expertise
- Are evaluating Databricks as a replacement for a fragmented stack of a data warehouse, a BI tool, and a separate AI/ML environment

---

## Enablement Resources

| Asset | Description |
|---|---|
| Pitch deck | Business problem, value proposition, and architecture for insurance distribution (link in `enablement/README.md`) |
| Demo video | 9-minute end-to-end walkthrough (link in `enablement/README.md`) |
| Demo script | Page-by-page talk track and click path (link in `enablement/README.md`) |
| Setup automation | Single-command idempotent setup and teardown via Databricks Asset Bundles |