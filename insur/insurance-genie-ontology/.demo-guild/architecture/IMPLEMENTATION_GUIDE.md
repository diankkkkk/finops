# Insurance P&C Genie Ontology Demo
### Implementation Guide
A reference for building this solution on the Databricks Data Intelligence Platform.
Accompanies: insurance-genie-ontology demo.

| Overview |  |
|---|---|
| What it is | An interactive, branded demo proving that Databricks' Genie Ontology (governed semantic layer in Unity Catalog) transforms natural-language analytics from a party trick into something a regulated P&C insurer can trust. The centerpiece is a nine-rung Maturity Ladder showing one loss-ratio question answered at escalating ontology maturity levels, climbing from a confidently wrong ~10% to the correct ~52% ultimate basis. A side-by-side Genie A/B comparison shows a governed agent citing a Page definition versus an ungoverned agent guessing from cryptic column names. |
| Intended audience | Teams pursuing Governed AI analytics; Insurance loss ratio analysis, and the data and platform teams who support them. |
| Outcome delivered | _[to draft — from `.demo-meta.yaml` / SA]_ |
| Requirements | A Databricks workspace with Unity Catalog and the platform capabilities below (AI/BI Genie, AI/BI Dashboards, Unity Catalog (Governance), Machine Learning (MLflow), Data Warehousing (Databricks SQL), Delta Lake). |
| Time to deploy | About 2 hours for the demo (including the data build, manual Pages import, and UI-only preview toggles); 6 to 12 weeks to a production deployment. |
| Built with | AI/BI Genie, AI/BI Dashboards, Unity Catalog (Governance), Machine Learning (MLflow), Data Warehousing (Databricks SQL), Delta Lake |

**How to use this guide:** Section 1 makes the case and frames the problem. Architects focus on Sections 3-4. Section 5 documents each module. Section 6 covers building and deploying. Sections 7-8 cover the project plan and Professional Services effort.

## 1. Why Databricks & Business Context
**Why Databricks (the Databricks Technical Advantage):**

Insurance analytics fails when governed structured data, unstructured reference content, and AI reasoning live in separate systems with no shared semantic contract. The Databricks Data Intelligence Platform eliminates that fragmentation. Delta Lake and Databricks SQL provide a single, versioned analytical foundation for policy, loss, and reserve data. Unity Catalog governs every asset — tables, metric views, tags, row filters, and attribute-based access controls — in one place, so the same definitions that constrain a dashboard also constrain an AI agent. AI/BI Genie reads that governed semantic layer directly, turning natural-language questions into auditable SQL rather than confident guesses. AI/BI Dashboards surface the same certified metrics visually. MLflow tracks any scoring models in the same lineage graph. Databricks Apps delivers the experience to end users without leaving the governed perimeter. Nothing is stitched; trust is structural.

**The problem this solves:**

A single actuarial question — "what is our loss ratio for this line?" -- can produce materially different answers depending on silent choices: paid versus incurred versus ultimate losses, gross versus net of reinsurance, accident-year versus calendar-year basis. A raw AI agent picks one interpretation without disclosing which, and on a long-tail line the difference between the naive answer and the correct ultimate-basis answer can exceed a factor of five. That gap is not a model quality problem; it is a missing semantic layer problem. This solution embeds the actuarial definitions, synonyms, certification status, and access rules directly into Unity Catalog as a Genie Ontology, so every AI/BI consumer -- human or agent -- draws from the same governed, auditable source of truth.

### Current State vs. Target State

| Current State | With This Solution |
|---|---|
| Actuarial definitions live in tribal knowledge or disconnected documentation, so AI agents and BI tools interpret the same metric differently and silently. | A Genie Ontology in Unity Catalog encodes metric definitions, synonyms, and certification status once, and every AI/BI Genie query is governed by that shared semantic layer automatically. |
| Attribute-based access controls and row-level filters are enforced inconsistently across tools, creating compliance risk when sensitive loss or reserve data is exposed to AI queries. | Unity Catalog applies masking policies and row filters at the platform layer, so Genie agents and dashboards inherit the same access rules without per-tool configuration. |
| Executives and underwriters cannot self-serve reliable loss ratio or reserve health answers without routing requests through actuarial staff to resolve definitional ambiguity. | An AI/BI Genie space backed by certified metric views lets business users ask natural-language questions and receive answers that cite the governing definition, reducing actuarial review cycles. |

## 2. Solution Components
This solution combines Unity Catalog's semantic governance layer with Genie's natural-language query capability to let insurance analysts ask precise, auditable questions about P&C loss performance without requiring SQL expertise or actuarial translation.

| Capability | Purpose | Databricks Products |
|---|---|---|
| Governed semantic layer | Defines and enforces insurance KPIs, synonyms, and certification status so every consumer resolves metrics consistently | Unity Catalog (metric views, ontology components) |
| Natural-language data access | Lets business users query governed P&C data in plain English and receive answers backed by auditable SQL | Genie |
| Governed vs. ungoverned AI comparison | Demonstrates concretely how ontology governance changes AI answers on the same underlying data | Genie, Unity Catalog |
| Attribute-based access control | Masks sensitive fields and applies row-level filters by user role, enforced at query time | Unity Catalog (ABAC masks, row filters) |
| Data pipeline and validation | Builds synthetic P&C data through bronze-to-gold layers and gates promotion on actuarial-plausibility checks | Lakeflow (notebook-based pipeline) |
| Interactive analytics dashboard | Delivers a live loss ratio and reserve health view for executive and analyst audiences | Databricks AI/BI Dashboard |
| Demo front end | Presents the full ontology narrative, A/B agent comparison, and health scorecard as a guided interactive experience | Databricks Apps |

## 3. Reference Architecture
*(Bound reference architecture: `arch_bi_genie_analytics` — bind @ HIGH.)*

**Figure 1 — Reference Architecture**

![Reference Architecture](./diagram.svg)

### 3.1 Platform Components & Layers
| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog | Grants, RLS/CLS, lineage to tile/answer, certified metrics |
| Store | Delta Lake / UC gold tables | Well-modeled marts / dims+facts |
| Semantics | Genie instructions · metric views · comments | Grounding for trustworthy NL answers |
| Serve | Databricks SQL | Query execution for BI + Genie |
| Experience | AI/BI Dashboards · Genie | Canonical visuals + NL querying |

### 3.2 Data Flow (Medallion)
| Stage | Processing | Example |
|---|---|---|
| Bronze/Silver | (upstream) raw → conformed | (from bound ingestion pattern) |
| Gold | Well-modeled marts with certified metrics + descriptions | sales_mart, kpi_metrics |
| Semantic | Genie grounding + dashboard datasets | genie_room, dashboard_ds |

### 3.3 Governance
All data and AI assets are governed through Unity Catalog (access, masking/row-level security, lineage).

### 3.4 Operational Components
The non-table Databricks products this solution provisions alongside the data:

| Databricks Product | Role |
|---|---|
| genie_space | Natural-language analytics over the solution's gold tables |
| ai_bi_dashboard | Curated dashboards over the gold tables |
| databricks_app | Interactive front end for the solution |
| uc_volume | Governed storage for the solution's files/documents |
| job | Orchestrates the data build and scheduled runs |

## 4. Data Foundation & Data Readiness
### 4.1 Source Systems
| Source | Data Provided | Ingestion Method | Refresh |
|--------|--------------|-----------------|---------|
| Synthetic P&C policy and loss data (demo-only, no real insurer data) | Policy terms, loss events, development factors, and reserve figures across personal and commercial lines, spanning multiple accident years | Generated deterministically by notebooks in the build job using frequency-severity-development first principles; written directly into the governed schema as Delta tables | One-time generation at build time; re-run the build job to regenerate |

### 4.2 Table Reference
Tables use `{{catalog}}.{{schema}}` placeholder notation (substitute your own catalog and schema). The gold/serving tables below are the solution's serving contract.

| Table | Layer | Key Columns | Purpose |
|---|---|---|---|

### 4.4 Data Readiness
What must be true of your data to build this for real.

| Readiness check | What's needed | Notes |
|---|---|---|
| Availability | The source feeds in §4.1 connected for your scope | Demo/public feeds become your production connectors |
| Quality | Clean entity identifiers, point-in-time correctness, stable schemas | Becomes data-quality expectations on the Silver layer |
| History | Enough history to train/backtest and to populate the gold serving tables | Backfill Bronze/Silver before model training |
| Governance | Access roles and masking for sensitive data | Applied in Unity Catalog (see §3.3) |
| Mapping | Map your source schemas to the §4.2 target tables | The key integration step (see §6.2) |


## 5. Modules in Detail
### Module 1 — Semantic Ambiguity Visualization

**Purpose:** Demonstrate concretely why the same natural-language question produces multiple defensible answers from raw data, before any governance is applied. **Primary persona:** Executive sponsor, data leader, or actuary evaluating AI trustworthiness.

**Functionality:** The module presents a single insurance KPI question alongside every numerically distinct answer that can be derived from the same underlying rows by varying actuarial conventions (paid vs. incurred vs. ultimate losses, gross vs. net of reinsurance, accident-year vs. calendar-year basis, and similar choices). The user sees the full answer space and understands why an ungoverned AI will pick one confidently without disclosing which.

**Databricks products:** Unity Catalog (governed tables as the authoritative data source); Databricks Apps (interactive front end rendering the live query results)

---

### Module 2 — Ontology Maturity Ladder

**Purpose:** Show, rung by rung, how layering each ontology component onto raw data progressively resolves ambiguity and moves the reported metric toward the actuarially correct answer. **Primary persona:** Data architect, analytics engineer, or governance lead.

**Functionality:** The user steps through nine maturity rungs, each corresponding to a specific Unity Catalog governance artifact (column comments, primary/foreign keys, metric views, certification, domains, tags, Pages, Genie agents, ABAC controls). For each rung the module displays the live metric value, whether that rung actually moves the number or instead makes the answer reachable, scoped, or provable, and why flat rungs are shown as flat rather than fabricated as progress.

**Databricks products:** Unity Catalog (comments, PK/FK constraints, metric views, certification, tags, ABAC masks and row filters); Databricks Apps (front end)

---

### Module 3 — Governed vs. Ungoverned Genie A/B Comparison

**Purpose:** Prove, with live queries, that a Genie space backed by a complete ontology returns a materially different and more trustworthy answer than one querying an identical but ungoverned copy of the same data. **Primary persona:** Actuary, analytics lead, or AI skeptic.

**Functionality:** The user submits the same natural-language question to both a governed Genie agent and an ungoverned Genie agent; the module displays each agent's answer, the SQL it generated, and the metric value it returned side by side. The ungoverned agent's SQL is readable so the audience can see exactly where it guesses; the governed agent's SQL reflects the metric-view definitions and synonym library.

**Databricks products:** Genie (governed agent over certified metric views; ungoverned agent over raw tables); Unity Catalog (metric views with synonym definitions, certification status); Databricks Apps (front end orchestrating the A/B call and rendering both responses)

---

### Module 4 — Metric View and KPI Governance Layer

**Purpose:** Expose the governed semantic definitions that make Genie answers reproducible and auditable, including synonym coverage, certification status, and the SQL logic behind each KPI. **Primary persona:** Analytics engineer, data steward, or governance auditor.

**Functionality:** The user browses the live set of metric views registered in Unity Catalog, inspects the synonym library attached to each measure, and reviews certification and deprecation status. The module renders the underlying YAML and SQL definitions directly so stakeholders can verify that business logic is written down and version-controlled rather than inferred at query time.

**Databricks products:** Unity Catalog (metric views, synonyms, certification and deprecation labels); Databricks Apps (front end)

---

### Module 5 — Domain and Asset Governance Explorer

**Purpose:** Illustrate how Unity Catalog Domains organize governed data assets by business area and make the ontology navigable for both humans and AI consumers. **Primary persona:** Data steward, governance lead, or platform administrator.

**Functionality:** The user navigates a live domain tree showing a shared parent domain with business-area subdomains, then drills into any domain to see the assets assigned to it along with their tags and ownership. The module reflects the actual state of the workspace so additions or changes appear without a rebuild.

**Databricks products:** Unity Catalog (Domains, subdomains, governed tag policies, asset assignments); Databricks Apps (front end)

---

### Module 6 — Ontology Pages and Glossary

**Purpose:** Surface the plain-language term definitions that Genie cites when answering questions, closing the gap between business vocabulary and physical data assets. **Primary persona:** Business analyst, actuary, or compliance reviewer.

**Functionality:** The user browses the full set of governed Pages published in the workspace, each defining an insurance or platform term in language a non-engineer can read and verify. Because Genie agents are configured to cite these Pages, the module connects each definition back to the queries it influences, making the chain from business intent to SQL traceable.

**Databricks products:** Unity Catalog / Genie Pages (governed term definitions); Genie (agent citation of Pages at query time); Databricks Apps (front end)

---

### Module 7 — Trust, Access Control, and Data Masking Demonstration

**Purpose:** Show how attribute-based access controls, column masks, and row filters interact with Genie to ensure that governed answers respect data-access policy without requiring the analyst to know the rules. **Primary persona:** Security architect, compliance officer, or data governance lead.

**Functionality:** The module demonstrates the same question answered under different access contexts, showing how certified metric views return policy-compliant results while deprecated or ungoverned paths expose unmasked or unfiltered data. The user can inspect the mask and row-filter definitions applied to sensitive columns (for example, claimant identifiers or state-level exposure) and see how Unity Catalog enforces them transparently at query time.

**Databricks products:** Unity Catalog (ABAC column masks, row filters, certification and deprecation labels, account groups); Genie (query execution under forwarded viewer identity); Databricks Apps (front end)

---

### Module 8 — Ontology Health Scorecard

**Purpose:** Give operators and governance leads a single view of ontology completeness, data-validation results, and coverage across all defined ontology components. **Primary persona:** Platform engineer, data steward, or governance program owner.

**Functionality:** The scorecard displays live coverage across the full set of ontology components, mapping each to a falsification test that describes what degrades if the component is removed. Data-validation check results are shown as-is, including any checks that do not pass, so the health view is an honest operational signal rather than a curated highlight reel.

**Databricks products:** Unity Catalog (system tables, lineage, validation results); Databricks Apps (front end rendering live coverage metrics)

---

### Module 9 — Executive Loss Ratio and Reserve Health Dashboard

**Purpose:** Deliver a production-style AI/BI dashboard that consumes the governed semantic layer and gives finance and actuarial leadership a certified, single-version view of loss ratio and reserve health KPIs. **Primary persona:** CFO, Chief Actuary, or finance business partner.

**Functionality:** The dashboard queries certified metric views directly, so every figure on it inherits the ontology's definitions and access controls. It serves as the "downstream consumer" proof point that the same governed layer powering Genie also powers traditional BI, eliminating the need for separate metric definitions in separate tools.

**Databricks products:** AI/BI Dashboards (Lakeview); Unity Catalog (certified metric views as the data source)

---

### Module 10 — Data Pipeline and Synthetic Data Foundation

**Purpose:** Provide a reproducible, actuarially plausible synthetic P&C dataset that underpins every live query in the demo, built and validated through an automated pipeline so no figure is hard-coded. **Primary persona:** Implementation engineer or solutions architect setting up or extending the demo.

**Functionality:** A sequenced set of notebooks moves synthetic policy and loss data from raw generation through bronze, silver, and gold layers, applies a validation gate with actuarial-plausibility checks, and then provisions metric views, domains, tags, ABAC controls, Pages, and Genie agents in dependency order. The pipeline is deployed as a Databricks Asset Bundle job so the entire ontology can be rebuilt from scratch in a new workspace by running a single command.

**Databricks products:** Lakeflow (notebook-based pipeline job orchestrated via Databricks Asset Bundles); Unity Catalog (Delta tables, metric views, volume for staged artifacts); Databricks Apps (consumes pipeline outputs at runtime)

## 6. Build & Deploy
### 6.1 Deploy the demo
**Prerequisites:** Databricks CLI authenticated to the target workspace (pass `--profile <profile>` throughout); a provisioned schema in which you can create tables, views, functions, and a volume; Unity Catalog enabled; a SQL warehouse resolvable at deploy time; Node.js and npm for the frontend build; Python 3 for local pre-flight. Three workspace/account preview features must be enabled by an admin in the UI before the build job runs: *Domains and Discover Page*, *Discover Page*, and *Pages (Beta)*. The parent domain (representing the insurer brand) must exist in the account before notebook 05 runs, and two account groups used by the masking and row-filter demo must be provisioned.

**Compute:** Serverless or the workspace default SQL warehouse (resolved at deploy time via the warehouse-resolution script); notebook jobs use the cluster configuration declared in the bundle.

```bash
# 1. Clone the repository and install Python dependencies
git clone <repo-url>
cd <repo-dir>
python3 -m venv .venv && .venv/bin/pip install -r app/requirements.txt

# 2. Local pre-flight: validate actuarial assumptions (sub-second, no cluster required)
python3 scripts/check_assumptions.py

# 3. Resolve the SQL warehouse and export it as a bundle variable
export BUNDLE_VAR_warehouse_id=$(scripts/resolve_warehouse.sh --profile <profile>)

# 4. Build the React frontend (output is included in the bundle sync)
(cd app/frontend && npm install && npm run build)

# 5. Bind the pre-provisioned app to the bundle (one-time, so bundle destroy manages it)
databricks bundle deployment bind genie_ontology_app <app-name> -t dev --profile <profile>
# If the CLI rejects the bind command for an app resource, use:
# databricks bundle generate app --existing-app-name <app-name> --key genie_ontology_app

# 6. Deploy all bundle resources (build job, AI/BI dashboard, Databricks App)
databricks bundle deploy -t dev --profile <profile>

# 7. Run the build job (notebooks 01-08 in dependency order):
#    synthetic data generation -> bronze -> silver/gold -> validation gate ->
#    metric views -> domains/tags/ABAC -> Pages staging -> Genie Agents -> ungoverned twin
databricks bundle run build_pc_genie_ontology -t dev --profile <profile>

# 8. After the dashboard deploys, copy its ID into app/app.yaml (DASHBOARD_ID),
#    then redeploy and start the app
databricks bundle deploy -t dev --profile <profile>
databricks bundle run genie_ontology_app -t dev --profile <profile>
```

**Validation:** After the build job completes, the data-validation gate (notebook 03) must report all 33 actuarial-plausibility checks passing. The Ontology Health tab of the running app publishes these results live, including any failing checks, so a green scorecard there confirms a good deploy. For a programmatic check, run `python3 scripts/check_assumptions.py` again against the deployed schema; the A/B test script (`scripts/ab_test.py`) can be used to confirm that the governed and ungoverned Genie Agents return the expected divergent answers.

**Components not deployable via Asset Bundles:** The following are created by the build job or require manual action and are not declared as bundle resources:

- **Genie Agents** (one per line of business plus one over the ungoverned twin): created at run time by the notebook that registers them via the Genie REST API, using live Unity Catalog metadata. The agent registry table is the authoritative reference for the app and teardown script.
- **Domains, subdomains, and governed tag policies**: created by the domains/tags notebook via account-level REST APIs. The parent brand domain is human-created and read-only to this demo.
- **Tables, metric views, ABAC masks/row filters, and the Volume**: built entirely within the provisioned schema by the notebook pipeline; the bundle never creates or drops the schema.
- **Pages bulk import (27 governed term definitions)**: no create API exists. Notebook 06 stages the glossary content; a person must then run the Genie Code "Bulk import pages" flow in the UI and publish the pages.
- **Preview feature toggles**: must be enabled by a workspace or account admin in the UI; there is no API.

### 6.2 Build it in your environment (yourself or with a partner)
Connect production data via Lakeflow Connect into the same target tables, apply your governance (RLS/masking), operationalize (CI/CD, observability), and tune for your domain. Production guidance per the Well-Architected Framework: - **Governance** — NL answers and BI share one governed semantic layer and access model.
- **Operational Excellence** — certified metrics prevent metric drift across teams.
- **Cost** — serverless SQL scales to concurrency without a fixed BI cluster.
- **Production gap-fill (for IGs):** curate + certify the full metric set, tune Genie instructions,
  add RLS/masking, and establish a semantic-layer review process.

## 7. Project Plan & Timeline
| Phase | Activities | Outcome | Indicative duration |
|---|---|---|---|
| Foundation | Workspace + UC + access; deploy the demo | Running reference | 1-2 weeks |
| Data integration | Connect sources; map to the target tables; data quality | Production data flowing | 2-4 weeks |
| Hardening | Governance, CI/CD, observability, tuning | Production-ready | 2-3 weeks |
| Go-live | UAT, validation, cutover | Live | 1-2 weeks |

## 8. Professional Services Sizing
| Scenario | Scope | Indicative PS effort |
|---|---|---|
| Small | Supported sources, light governance, single environment | S |
| Medium | Some custom ingestion, multi-environment, standard governance | M |
| Large | Complex/custom integration, strict compliance, multi-region | L |

## 9. Resources & Next Steps
| Resource | Location |
|---|---|
| Source code | demo repository |
| Product documentation | docs.databricks.com |
| Guided build | Engage your Databricks Solutions Architect or a partner |

*Prepared by Databricks Field Engineering. Generated from the demo's `.demo-meta.yaml` + Unity Catalog schema.*
