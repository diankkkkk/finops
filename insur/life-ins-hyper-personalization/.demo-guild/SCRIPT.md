# Intelligent Personalization for Insurance — Demo Script

## Overview

This document is a ~5-minute SA talk track for the **Intelligent Personalization for Insurance** demo. It is written as a general, reusable reference for the FINS Demo Guild. All catalog, schema, endpoint, and workspace-specific values should be substituted at delivery time using `{catalog}.{schema}` placeholder notation or described generically.

---

## The Business Problem (Set the Stage — ~45 seconds)

**What to show:** Open with a blank slide or the app landing page before navigating anywhere.

**What to say:**

> "Life insurers sit on incredibly rich customer data — policy records, transaction histories, agent call transcripts, policy documents — but it almost never lives in one place. Structured data is in one system, unstructured call and document data is in another, and third-party demographic enrichment is somewhere else entirely.
>
> Because those signals never come together, agents are left guessing which customers are ready for a cross-sell or upsell. Marketing stays generic. Targeting is gut-feel. The result is missed conversions and wasted outreach.
>
> What we've built here is an end-to-end solution on the Databricks Data Intelligence Platform that unifies all of those signals, applies ML and GenAI, and puts a ranked, explainable next-best-action view directly in the hands of agents and marketers."

**Value to emphasize:** The pain is real and universal across life insurers. Databricks solves it by being the single platform for data engineering, ML, and GenAI — no stitching together separate tools.

---

## Step 1 — The Data Foundation: Unity Catalog & Delta Lake (~45 seconds)

**What to show:** Navigate to the Unity Catalog browser or briefly show the notebook pipeline DAG in Databricks Workflows. Point out that the pipeline runs end-to-end — data generation, ETL, modeling — as a single orchestrated job.

**What to say:**

> "The first thing we did was bring all the data together under Unity Catalog governance. We have three categories of data:
>
> - **Structured data** — customer demographics, policy records, and transaction histories, all stored as governed Delta tables in `{catalog}.{schema}`.
> - **Unstructured data** — simulated agent call transcripts and policy documents, processed with keyword extraction and aggregated into customer-level signals.
> - **Synthetic enrichment** — correlated demographic and financial attributes that model the kind of third-party data a real insurer would license.
>
> All of this is generated synthetically, so the demo is fully reproducible in any workspace with no customer data dependencies. The entire pipeline — from raw data generation through ETL, modeling, and activation — runs as a single Databricks Workflow job, parameterized by catalog and schema so it deploys anywhere."

**Value to emphasize:** Unity Catalog provides a single governed layer across structured and unstructured data. Delta Lake ensures reliability and auditability. The pipeline is portable — no hardcoded workspace values.

---

## Step 2 — ML: Propensity Scoring & Behavioral Segmentation (~75 seconds)

**What to show:** Open the AI/BI dashboard embedded in the app, or navigate directly to the **Customer Segment Analysis** tab. Point to the scatter plot of portfolio value vs. income by segment, the investment propensity distribution chart, and the segment distribution summary.

**What to say:**

> "Once the data is unified, we run two complementary ML workloads — both tracked in MLflow.
>
> First, we train an **XGBoost propensity model** to predict which customers are likely to cross-sell or upsell. Features include income, age, number of policies, coverage amounts, and the unstructured signals we extracted from call transcripts and policy documents — things like whether a customer mentioned 'investment' or 'upgrade' in a recent call. The model is logged to MLflow with full experiment tracking, and predictions are written back to a governed Delta table.
>
> Second, we run **behavioral segmentation** using both K-Means and HDBSCAN clustering. K-Means gives us clean, interpretable segments. HDBSCAN finds density-based clusters and explicitly identifies noise points — customers who don't fit neatly into any group. We then use a nearest-centroid approach to reassign those noise points intelligently.
>
> The result is four named behavioral personas — things like 'Affluent Strategists,' 'Cost-Conscious Policyholders,' 'Conservative Planners,' and 'Midlife Wealth Builders.' And here's where GenAI comes in: we feed each cluster's aggregate statistics into an LLM prompt, and the model writes a human-readable persona description and product recommendation rationale for each segment. Agents don't need to interpret cluster IDs — they get plain-language descriptions."

**Value to emphasize:** Databricks runs the full ML lifecycle — feature engineering, distributed training, experiment tracking with MLflow, and model-informed activation — on the same platform as the data. GenAI augments ML outputs to make them actionable for non-technical users.

---

## Step 3 — The AI/BI Dashboard: Segment Intelligence at a Glance (~45 seconds)

**What to show:** Navigate to the **Customer Segment Analysis** tab in the Streamlit app, which embeds the AI/BI (Lakeview) dashboard. Walk through two or three charts: the segment distribution pie, the portfolio value vs. income scatter plot colored by segment, and the top prospects table.

**What to say:**

> "This is the AI/BI dashboard, embedded directly in the activation app. It's built on top of the governed Delta tables we just created — no data movement, no export.
>
> You can see the segment distribution across the customer base, how portfolio value and income separate the clusters visually, investment propensity by segment, customer risk profiles, and — critically — a ranked list of top prospects for a sales campaign, with recommended product, opportunity type (cross-sell vs. upsell), and estimated potential commission.
>
> This is the view a sales manager or marketing leader would use to prioritize outreach. It refreshes automatically as the pipeline runs."

**Value to emphasize:** AI/BI dashboards are zero-copy, governed, and live on the same platform. No BI tool integration required. The ranked prospect table directly operationalizes the ML output.

---

## Step 4 — The Activation App: Agent-Facing Next-Best-Action (~45 seconds)

**What to show:** Navigate to the **Customer Analysis and Upsell Opportunities** tab in the Streamlit app. Show the segmented customer table with propensity flags, segment labels, and recommended products. If time permits, briefly show the sidebar navigation.

**What to say:**

> "The Streamlit app — deployed as a Databricks App with on-behalf-of-user authorization — is the agent-facing activation layer. Every user sees data through their own permissions; there's no shared service account with over-privileged access.
>
> An agent can see their book of business segmented by behavioral persona, with propensity scores, segment flags — high net worth, high propensity lead, professional, uninsured with dependents — and a specific product recommendation for each customer. This turns the ML output into a concrete next-best-action: 'Call this customer about Whole Life with riders' rather than 'Cluster 2 has high propensity.'"

**Value to emphasize:** Databricks Apps make it trivial to deploy governed, user-authenticated activation surfaces. The same Unity Catalog permissions that govern the data govern the app.

---

## Step 5 — The Data Assistant: Conversational Analytics with Genie (~45 seconds)

**What to show:** Navigate to the **Data Assistant** tab in the Streamlit app. Type a natural-language question such as: *"How many high-propensity customers have more than one policy?"* or *"Which occupation has the highest average income among high net worth customers?"* Show the response, which may include a data table returned by Genie.

**What to say:**

> "Finally, the app embeds a Genie data assistant — Databricks' natural language interface to your governed data. An agent or analyst can ask questions in plain English without writing SQL. Genie translates the question into a query against the same Unity Catalog tables, executes it on a SQL Warehouse, and returns the result — including tabular data when appropriate.
>
> This is not a generic chatbot. Genie is grounded in your actual data schema and governed by Unity Catalog, so it only surfaces data the user is authorized to see. It's the difference between a demo toy and something you can actually put in front of an agent."

**Value to emphasize:** Genie democratizes data access without sacrificing governance. It's embedded in the same app as the dashboard and propensity views — one surface, one platform.

---

## Closing: The Databricks Advantage (~30 seconds)

**What to say:**

> "What makes this compelling isn't any single capability — it's that everything we just walked through lives on one platform. The data engineering, the ML training and tracking, the GenAI persona labeling, the AI/BI dashboard, the agent app, and the conversational assistant all run on Databricks, governed by Unity Catalog, with no data copies and no stitched-together point solutions.
>
> For a life insurer, that means faster time to insight, lower integration cost, and — critically — the ability to actually trust the outputs because the lineage and governance are built in from the start."

---

## Demo Flow Summary

| Step | What You Show | Key Product(s) | Value Emphasized |
|------|--------------|----------------|-----------------|
| 1 | Pipeline DAG / Unity Catalog browser | Delta Lake, Unity Catalog, Workflows | Unified, governed data foundation |
| 2 | ML experiment results / cluster persona descriptions | MLflow, Spark ML, LLM-assisted labeling | End-to-end ML + GenAI on one platform |
| 3 | AI/BI dashboard (segment analysis, top prospects) | AI/BI Dashboards (Lakeview) | Zero-copy, governed BI from Delta tables |
| 4 | Activation app — customer upsell view | Databricks Apps, Unity Catalog | Governed, user-authenticated activation |
| 5 | Data Assistant — natural language query | Genie | Democratized, governed conversational analytics |

---

## Preparation Checklist

- [ ] Pipeline job has been run successfully; all tables exist in `{catalog}.{schema}`
- [ ] Genie space has been created over the demo tables and its ID is set in the app configuration
- [ ] AI/BI dashboard has been imported and bound to a SQL Warehouse; dashboard ID is set in the app configuration
- [ ] Databricks App is deployed with all required environment variables set (warehouse ID, Genie space ID, dashboard ID, workspace ID)
- [ ] You are logged into the workspace as a user with access to the demo schema (app uses on-behalf-of-user authorization)
- [ ] Have 2–3 natural-language questions ready for the Genie demo that are answerable from the demo tables

---

## Suggested Genie Demo Questions

The following are illustrative examples grounded in the data model:

- *"How many customers are flagged as high propensity leads?"*
- *"What is the average income of customers in the Affluent Strategists segment?"*
- *"Which occupation has the most customers with uninsured dependents?"*
- *"Show me the top 10 customers by potential commission."*