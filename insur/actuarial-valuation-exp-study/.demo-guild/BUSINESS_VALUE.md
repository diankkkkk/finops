# Business Value: Actuarial Valuation & Experience Study

## Executive Summary

This demo shows how a life and annuity insurer can move its entire principle-based reserving and experience-study workflow — from raw projection output to a reviewed, approved reserve — onto Databricks, replacing a fragmented spreadsheet-and-email process with a governed, AI-augmented platform. It covers two product lines in parallel: a **Variable Annuity (VA) valuation** block and a **Long-Term Care (LTC) incidence experience study**, demonstrating that the same Databricks pattern applies across actuarial disciplines.

---

## The Customer Pain

### 1. Month-end close is slow and manual

A principle-based VA reserve under stochastic / real-world scenario methods is not a single number. It is the present value of guaranteed-benefit rider payoffs (GMDB, GMIB, GMMB, GMWB) projected **policy by policy, scenario by scenario, month by month**. For the block in this demo that means roughly **9,550 in-force contracts × 1,000 real-world economic scenarios × 361 monthly time steps ≈ 3.4 billion projected payoff cells (~17 GB of raw output)** per valuation cycle.

At most carriers, a vendor projection engine writes flat files, and the valuation team stitches them together in spreadsheets and desktop tools. Someone has to notice the files arrived, load them, rerun the aggregation, and rebuild the reserve exhibits — every month, and again at year-end with a different exhibit set. There is no automation, no lineage, and no single source of truth.

### 2. Actuarial questions queue behind the valuation team

"Which product drove the reserve change?" or "What is the worst scenario for our GMWB block?" requires knowing where the files are, how they are structured, and how to query them. That knowledge lives with a small number of senior actuaries. Everyone else waits.

### 3. Management adjustments and assumption changes live in email

Top-side adjustments to modeled payoffs, and changes to LTC incidence assumptions (base rates, selection factors, morbidity improvement, marital-status adjustments), are agreed in meetings and email threads. The audit trail is reconstructed after the fact, not captured in real time.

---

## Target Persona and Audience

| Role | What they care about |
|---|---|
| **Chief Actuary / Appointed Actuary** | Defensible, auditable reserves; faster close; regulatory compliance (C-3 Phase II / AG 43) |
| **Valuation & Financial Reporting Actuaries** | Eliminating manual file-handling; reliable month-end and year-end exhibits; ability to answer ad-hoc questions without rebuilding the model |
| **Actuarial Modernization Leads** | Replacing legacy desktop tools and spreadsheet pipelines with a governed, scalable platform; demonstrating ROI to the CFO and CTO |
| **LTC Pricing / Experience Study Actuaries** | Credible, reproducible assumption-setting with a full change log; ability to interrogate experience data in natural language |

---

## The Demo Narrative

The demo walks through three acts that map directly to the three pains above.

### Act 1 — Automated Valuation Pipeline (Databricks Workflows + Unity Catalog)

A **Databricks Workflow** (the VA Valuation job) is triggered automatically when new projection files land in a Unity Catalog volume — no manual hand-off required. The job runs on serverless compute and executes a sequence of notebooks that:

1. Load the in-force contract file (9,550 policies across 10 product types) and fund-to-asset-class mapping into governed Delta tables in Unity Catalog.
2. Load 1,000 real-world economic scenarios (five asset classes, 361 monthly time steps each) into a scenarios table.
3. Load seriatim rider payoff files (10 files, ~17 GB) and discount factors.
4. Compute present values of payoffs per contract per scenario, producing a seriatim PV table.
5. Branch on a `month` parameter: if `month = 12`, run the **annual reserve exhibits** task; otherwise run the **monthly reserve report** task.

The result is a complete set of governed, queryable reserve tables in Unity Catalog — produced automatically, with full lineage, every valuation cycle. A claim report task also runs in parallel, demonstrating concurrent workstreams in the same job.

**Databricks products in play:** Databricks Workflows (serverless jobs, file-arrival trigger, conditional branching), Unity Catalog (Delta tables, volumes, data lineage), Databricks Asset Bundles (one-command deploy and teardown).

### Act 2 — Natural-Language Interrogation (Genie + AI/BI Dashboards + Augmented Actuary / Multi-Agent Supervisor)

Once the tables are built, the demo surfaces three ways to interrogate the results — all embedded in a **Databricks App** (a Flask web application running as its own service principal):

**Analytics tab** — Two **AI/BI dashboards** (one for VA, one for LTC) are embedded directly in the app. The VA dashboard shows in-force metrics (total fund value, policy count, guaranteed benefit amounts, asset-class breakdown, issue-age distribution, scenario fan charts, CTE-75/90/95 reserve estimates by product). The LTC dashboard shows base incidence rates by age and gender, actual-to-expected ratios by calendar year, and dynamic A/E splits across policy factors (policy year, region, benefit period, elimination period, etc.). Viewers query with their own credentials; no table grants are needed because the dashboards are published with embedded credentials.

**Data Assistant tab** — A **Genie** space is pre-configured over the VA tables (in-force, scenarios, payoffs, present values, products) and a separate Genie space over the LTC incidence and termination tables. Actuaries can ask questions in plain English — "What are the similarities among the worst scenarios for GMWB policies?" or "What is the incidence rate by elimination period?" — and Genie generates and executes the SQL, returning results and a natural-language summary. The Genie spaces include curated sample questions, text instructions (e.g., how to define base incidence rate, how to handle unknown age buckets), and example question-SQL pairs to guide the model.

**Augmented Actuary Experience tab** — A **multi-agent supervisor** (one for VA, one for LTC) combines each Genie space with a **Knowledge Assistant** that has indexed actuarial guideline PDFs (C-3 Phase II / AG 43 practice notes, industry VA and LTC research reports). The supervisor routes each question to the appropriate tool — structured data queries go to Genie, questions about methodology or regulatory context go to the Knowledge Assistant — and synthesizes the answer. Example questions shown in the demo: "How many economic scenarios are used to calculate rider payoff and is that sufficient for VA valuation?" and "Using standard industry definition, is my incidence data credible by age and gender?" The app also links directly to the **Databricks Playground** so a live-demo presenter can show the full agent reasoning trace.

**Databricks products in play:** Genie (AI/BI natural-language data assistant), AI/BI Dashboards (Lakeview), Databricks Apps, Model Serving (foundation model endpoint for answer summarization), Knowledge Assistants (document-grounded RAG over Unity Catalog volumes), multi-agent supervisors (Mosaic AI Agent Framework).

### Act 3 — Governed Approval Workflow (Databricks App)

The **Approval pages** in the app address the audit-trail problem directly.

- **VA Approval:** The reviewer sees the modeled payoff for each of the 10 product types. They can enter a per-product top-side adjustment and a comment, then select Approve or Reject. Every submission is appended to a **review log** (date, user, action, comments) that is visible to all subsequent reviewers. The final payoff table shows modeled, adjustment, and total columns side by side.

- **LTC Approval:** The reviewer sees the existing base incidence assumption table (by gender and age band), the actual experience rates derived from the data, and an editable "new assumptions" table. The same pattern applies to selection factors (by policy duration), morbidity improvement rate, and marital-status adjustment factors. Each assumption category has its own action (keep current / use new) and comment field. All changes are captured in a **change log** (category, user, action, comments) that scrolls into view after submission.

Both approval workflows run inside the Databricks App, authenticated via the workspace identity provider, so the reviewer's name is captured automatically from their login — no separate identity management required.

**Databricks products in play:** Databricks Apps (hosted web application, service principal authentication, workspace SSO).

---

## Concrete Business Outcomes

| Pain | Before | After (on Databricks) |
|---|---|---|
| **Close cycle time** | Days of manual file handling, aggregation, and exhibit rebuilding | Automated end-to-end pipeline triggered on file arrival; month-end and year-end branches run without human intervention |
| **Ad-hoc question turnaround** | Hours to days (request to valuation team, who know where the files are) | Seconds to minutes via Genie or the Augmented Actuary agent, available to any authorized user |
| **Audit trail for adjustments** | Reconstructed from email after the fact | Captured in real time in the app's review/change log, tied to the authenticated user |
| **Assumption-setting cycle** | Manual comparison of current vs. actual in spreadsheets; changes communicated by email | Side-by-side comparison in the app; new assumptions submitted and logged in one step |
| **Data governance** | Flat files on shared drives; no lineage | All tables in Unity Catalog with full lineage; access controlled by service principal grants; no per-user table grants needed for dashboard viewers |
| **Scalability** | Desktop tools struggle with 17 GB of payoff data | Serverless Spark processes 3.4 billion projected payoff cells; compute scales automatically |

---

## Where This Fits in the Sub-Industry

This demo sits at the intersection of two of the most data-intensive actuarial disciplines in **life and annuity insurance**:

- **Principle-based reserving (PBR) / stochastic valuation** — the regulatory shift from formula-based to model-based reserves (C-3 Phase II, AG 43, VM-21) has dramatically increased the volume of projection output that valuation teams must process every close cycle. Carriers that modernize this pipeline gain a structural close-cycle advantage and reduce model risk.

- **LTC experience studies and assumption setting** — LTC is one of the most financially volatile lines in the industry, with carriers having materially mispriced morbidity risk in prior decades. Rigorous, reproducible experience studies with governed assumption-change workflows are a regulatory expectation and a board-level priority.

Both use cases are relevant to any carrier writing variable annuities or long-term care, and the Databricks pattern — governed data pipeline → AI/BI analytics → natural-language interrogation → governed approval workflow — generalizes to other actuarial workstreams (life mortality studies, disability income, group benefits) with the same architecture.

---

## Key Differentiators vs. the Status Quo

1. **One platform, end to end.** Raw projection files → governed Delta tables → AI/BI dashboards → natural-language agents → approval workflow, all in Databricks. No data movement between systems, no reconciliation between the "model system" and the "reporting system."

2. **AI that knows the data *and* the guidelines.** The multi-agent supervisor combines a Genie space (structured data) with a Knowledge Assistant (actuarial PDFs). An actuary can ask "Is my scenario count sufficient for VA valuation?" and get an answer that cites both the actual scenario table and the relevant practice note — something a pure SQL tool or a pure RAG tool cannot do alone.

3. **Governance without friction.** Unity Catalog lineage, service-principal-based access, embedded-credential dashboards, and the app's built-in review log mean that governance is a byproduct of the architecture, not a separate compliance exercise.

4. **Deployed as a bundle.** The entire demo — jobs, dashboards, Genie spaces, Knowledge Assistants, multi-agent supervisors, and the web app — is defined in a Databricks Asset Bundle and can be deployed or torn down with a single command. This makes it straightforward to replicate in a customer's own workspace for a proof of concept.

---

## Data Note

All data in this demo is synthetic. The VA block uses the publicly available synthetic dataset from Gan & Valdez (2017), which is widely cited in the actuarial literature on stochastic VA valuation. The LTC experience data is also synthetic. No real policyholder data is used.