# CFO / Controller AI Workbench — Business Value Reference

## Executive Summary

Banks and other regulated lenders are required under Basel III / CRR to hold Common Equity Tier 1 (CET1) capital proportional to their Risk-Weighted Assets (RWA). When the data that drives RWA calculations diverges between the General Ledger (GL) and the Risk system — due to stale FX rates, missing collateral records, wrong exposure classifications, or lapsed counterparty identifiers — the bank is forced to hold *more* capital than the underlying risk actually warrants. That trapped capital cannot be deployed, reducing return on equity and constraining lending capacity.

The **CFO / Controller AI Workbench** is a Databricks App that makes this invisible problem visible, quantifies it in pounds of trapped capital, and drives every break to resolution through a governed, AI-assisted, human-approved workflow — all on a single platform.

---

## The Customer Pain

### Regulatory Capital Trapped by Data Quality Failures

A mid-to-large bank running a Basel III Standardised or IRB approach calculates RWA daily across tens of thousands of positions. The calculation depends on a chain of reference data: FX rates, counterparty master records, risk-weight configuration tables, collateral registers, and facility terms. When any link in that chain diverges between the GL (the finance source of truth) and the Risk engine (the regulatory reporting source), the Risk engine applies a conservative or simply wrong risk weight — and the bank holds excess capital against that position until the break is corrected.

**The specific pain points this demo addresses:**

| Pain | Regulatory Consequence |
|---|---|
| Collateral present in the GL but not attached in the Risk system | Position treated as unsecured; risk weight inflated (e.g. 35% → 100%) |
| Wrong FX rate applied in Risk | GBP notional and therefore RWA misstated |
| Exposure misclassified (e.g. Bank → Corporate, Secured Mortgage → Corporate) | Higher risk weight applied; excess RWA |
| CRM collateral credited but ineligible under CRR Art 194/197/208 | Haircut not applied; RWA understated (regulatory risk) or overstated |
| Stale contractual maturity in Risk | IRB M-factor wrong; RWA diverges |
| Missing or lapsed LEI in Risk | Exposures not aggregated for CRR Art 395 large-exposure limits |

In aggregate, these breaks can trap hundreds of millions of pounds of CET1 capital — capital that is sitting idle rather than being deployed in loans, dividends, or buybacks.

### The Operational Problem

Beyond the capital impact, the *process* of managing these breaks is itself broken at most banks:

- **No single source of truth.** Breaks are discovered in spreadsheets, email threads, or point-to-point system comparisons. There is no governed, auditable record of what was found, who investigated it, what evidence was reviewed, and what was done.
- **Manual, slow investigation.** A controller must manually cross-reference the GL position, the Risk position, the collateral register, the counterparty master, the FX rate table, and payment history to understand why a break exists. This takes hours per break.
- **No close-the-loop mechanism.** Even when a root cause is identified, applying the fix to the source system and confirming that the break has cleared requires coordination across Finance, Risk Technology, and Data Engineering — with no automated verification.
- **Audit exposure.** Regulators (PRA, ECB SSM) expect banks to demonstrate that RWA data quality issues are identified, investigated, and remediated in a timely, documented manner. Spreadsheet-based processes cannot provide this.

---

## Target Persona and Audience

### Primary: CFO Office — Finance Controllers and Lead Controllers

The demo is built around the day-to-day workflow of the **Finance Controller** team within the CFO office. These are the people responsible for the integrity of the bank's regulatory capital numbers. They sit at the intersection of Finance (GL ownership) and Risk (RWA reporting), and they are accountable to the CFO, the CRO, and ultimately the regulator for the accuracy of the capital ratio.

The demo seeds three representative personas:

- **Finance Analyst** — investigates breaks, runs AI-assisted root-cause analysis, proposes resolutions
- **Lead Controller** (two individuals) — reviews proposals, approves or rejects, applies fixes, closes breaks; two leads are required so that maker-checker can always be satisfied (the approver must differ from the analyst who worked the break)

### Secondary: CFO, CRO, and Capital Management

The **Overview** and **Capital Impact** views are designed for senior stakeholders who need a real-time picture of total trapped RWA, trend over time, and the pipeline of breaks being worked. This is the view a CFO or Head of Capital Management would open before a board capital committee or a regulatory dialogue.

### Tertiary: Risk Technology and Data Engineering

The **Uploads** tab and the external-remediation workflow path address the teams who own the upstream data feeds. When a break cannot be corrected by the controller directly (e.g. a stale FX feed that must be fixed at the market-data pipeline level), the workbench routes the break to the appropriate team with a full evidence package, tracks the handoff, and holds capital release until the external team confirms the fix.

### Sub-Industry Fit

This demo sits squarely in **banking / payments** — specifically in the **regulatory capital and finance operations** domain. It is most relevant to:

- Universal banks and investment banks with significant trading and banking book positions
- Banks under Basel III Standardised or IRB approaches (CRR/CRD in Europe, PRA rules in the UK)
- Banks facing PRA, ECB SSM, or equivalent supervisory scrutiny of RWA data quality
- Any institution where the GL and Risk system are separate platforms with independent data feeds (which is the norm, not the exception)

---

## The Demo Narrative

The workbench opens on an **Executive Summary** dashboard showing the current population of reconciliation breaks, their aggregate RWA excess (the capital trapped by data quality failures), and a six-month trend. The numbers are material — the demo illustrates a scenario where breaks across six categories are collectively trapping a significant quantity of CET1 capital.

A controller acting as the Finance Analyst selects a break from the **Breaks** table — for example, a collateral gap where a secured commercial loan is being treated as unsecured in the Risk system because the collateral record was not ingested after a loan restructuring. The break detail panel shows exactly what the GL says, what the Risk system says, and what the RWA excess is.

The analyst clicks **"Ask AI to Investigate"**. The AI agent — powered by a Foundation Model accessed through the Databricks AI Gateway — runs a tool-calling loop over the governed evidence tables in Unity Catalog: it checks the collateral register for the asset, reviews payment history, looks up the counterparty credit status, and searches the resolved-break knowledge base (grounded via Vector Search) for similar breaks that have been resolved before. It returns a structured proposal: root cause, proposed action, expected RWA recovery, regulatory reference, and citations to the specific evidence rows it examined. The proposal is persisted in Lakebase (Databricks' managed Postgres) so it is available to the approver without re-running the model.

The analyst reviews the proposal, accepts it, and the break moves to **Resolution Proposed**. The workflow enforces maker-checker: the approver must be a different user. A Lead Controller switches identity in the header, reviews the AI proposal alongside an **AI Advisor** recommendation (a second model call that independently assesses whether to approve, hold, or reject), and approves.

With approval in hand, the analyst clicks **"Preview Fix"** — the workbench shows exactly which row in which Unity Catalog table will be updated and what the new value will be. The analyst confirms, and the fix is written to the canonical Risk position table in Unity Catalog. The break-detection SQL runs automatically, comparing the now-corrected Risk position against the golden-source config tables, and the break disappears from the open population — **Auto-Resolved (Data Corrected)**. The Capital Impact view updates in real time to show the released RWA.

Every state transition, AI proposal, evidence citation, approval, and data write is persisted in Lakebase with a full audit trail — reconstructable for any regulatory examination.

For breaks that cannot be corrected directly (e.g. a stale FX feed that requires a Data Engineering pipeline fix), the workflow routes the break to **Pending External Remediation**, preserving the capital charge until the external team confirms the fix and the break is formally closed.

---

## Databricks Products Demonstrated

| Product | Role in the Demo |
|---|---|
| **Databricks Apps** | Hosts the entire workbench as a production-grade web application; the React/FastAPI stack runs natively on the platform with OAuth-based service principal authentication |
| **Unity Catalog** | Single source of truth for all immutable financial facts: GL positions, Risk positions, reconciliation breaks, golden-source config tables (FX rates, risk-weight config, counterparty master, collateral register), and evidence tables (payment history, GL entries, facility terms); enforces access control and data lineage |
| **Lakebase (Managed Postgres)** | Stores all mutable workflow state: break lifecycle, state transitions, AI proposals, comments, user roles, permissions, upload provenance, and detection run history; credentials are generated at runtime via the Databricks SDK — no static secrets |
| **Foundation Model APIs / AI Gateway** | Powers the agentic investigation loop (tool-calling over evidence tables) and the approver advisory function; model access is governed through the AI Gateway with no direct API key management |
| **Vector Search** | Indexes the resolved-break knowledge base (a curated playbook plus live resolutions) to ground AI proposals in precedent; uses a Delta Sync index with embedding-based retrieval |
| **SQL Warehouse (Serverless)** | Executes all Unity Catalog reads and writes via the Statement Execution API; the break-detection SQL runs against the warehouse to derive the break population from golden config vs. Risk positions |
| **Databricks Asset Bundles (DABs)** | Provides a declarative, reproducible deployment definition for the application and its resource bindings; supports per-target variable overrides for multi-environment promotion |

---

## Business Value and Concrete Outcomes

### Quantifiable Capital Release

The most direct business outcome is the release of trapped CET1 capital. Each resolved break that corrects a Risk position to align with the golden-source config reduces the RWA excess and frees capital. The demo makes this visible in real time on the Capital Impact tab: as breaks are resolved, the aggregate trapped capital figure falls and the released amount accumulates.

For a bank with a material population of GL-to-Risk breaks, the capital release from systematic remediation can be significant relative to the cost of the platform. Even a modest reduction in excess RWA translates directly to improved return on equity or increased lending capacity.

### Reduction in Controller Time per Break

The AI-assisted investigation compresses what would otherwise be a multi-hour manual process — cross-referencing four or five reference tables, reviewing payment history, searching for precedent — into a sub-minute automated loop. The controller's time shifts from data gathering to decision-making. At scale, this means a small controller team can work a much larger break population within the same SLA window.

### Audit-Ready Documentation

Every action in the workbench is persisted: who investigated, what evidence was reviewed, what the AI proposed, who approved, what was changed, and when the break cleared. This is the documentation a regulator expects to see when examining RWA data quality controls. The current state of any break is reconstructable from the transition log at any point in time.

### Enforced Governance

The maker-checker finite-state machine is not advisory — it is enforced by the backend. An analyst cannot approve their own proposal. A break cannot be closed without a verified resolution. Capital is not released on a handoff to an external team; it is released only when the source data is corrected and the break auto-resolves on the next detection run. These controls are built into the platform, not dependent on process discipline.

### Governed AI, Not Shadow AI

The AI investigation runs against data that is governed in Unity Catalog, grounded in a curated knowledge base via Vector Search, and routed through the Databricks AI Gateway. The model's reasoning and evidence citations are persisted alongside the proposal. The human retains the irreversible decision. This is the pattern regulators and internal audit functions require for AI use in a capital-reporting context.

---

## Where This Fits in the Broader Platform Story

This demo illustrates several themes that are broadly applicable across banking and financial services:

- **Governed data as the foundation for AI.** The AI agent is only as trustworthy as the data it reasons over. By grounding investigation in Unity Catalog golden-source tables and a Vector Search knowledge base, the demo shows that AI quality is a data governance problem first.
- **Agentic workflows with human oversight.** The maker-checker pattern — AI investigates, human decides, system enforces — is the right model for any consequential financial process. The demo makes this concrete and interactive.
- **Operational data products.** The reconciliation break population is itself a data product: derived by detection SQL, enriched with workflow state, and consumed by both the interactive workbench and (in a production extension) downstream capital reporting pipelines.
- **Full-stack on Databricks.** The demo runs the frontend, backend, agentic AI, structured data, vector search, and workflow state entirely within the Databricks platform — demonstrating that Databricks is not only a data and AI platform but a complete application platform for regulated financial workflows.

---

## What the Demo Does Not Cover (Honest Scope)

- The demo uses fully synthetic data. No real bank positions, counterparties, or capital figures are represented.
- The break-detection SQL is illustrative of the reconciliation logic; a production implementation would incorporate additional break types, materiality thresholds, and position-level netting.
- The demo does not include integration with external systems (core banking, risk engines, collateral management systems, or regulatory reporting platforms). Those integrations would be the subject of a production implementation design.
- The Databricks Asset Bundle definition covers the application and its serving-endpoint bindings. The Lakebase instance, Vector Search endpoint and index, Unity Catalog tables, and seed data are provisioned by the setup automation and are not bundle-managed resources in the current CLI version.