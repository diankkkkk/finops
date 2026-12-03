# Real-Time FSI Credit Decisioning with Lakebase

## Business Context & Customer Pain

Banks and insurers running credit decisioning and underwriting today operate across **three separate systems**: a model training platform, an external feature store for real-time serving, and a model serving layer. Every credit decision crosses system boundaries. The consequences are concrete and costly:

- **Broken lineage**: features used at training time cannot be trivially reconciled with features served at inference time, creating training-serving skew that degrades model performance and complicates validation.
- **Multiple on-call rotations**: three systems mean three operational teams, three observability stacks, and three incident response processes.
- **Regulatory audit scramble**: when a regulator (BACEN, OCC, Basel IV, SUSEP) asks "why was this customer declined?", the answer requires correlating logs from three separate systems — a process that can take weeks and still produce incomplete answers.
- **Batch underwriting latency**: insurance underwriting decisions are often overnight batch runs, meaning competitors with real-time scoring close deals before a callback is made.
- **Calibration gaps**: IFRS 9, CECL, and Basel IV IRB require probability-of-default estimates aligned to observed default frequencies — raw model scores from uncalibrated models cannot be used directly in provisioning calculations.

---

## Target Persona & Audience

This accelerator is designed for **banking and insurance** audiences across two sub-segments, with three distinct personas:

| Persona | Segment | Primary Concern |
|---|---|---|
| **Credit / Underwriting Analyst** (Technical) | Banking & Insurance | Feature consistency, model score vs. cutoff, reason codes, compliance gates |
| **Risk Officer** | Banking & Insurance | Portfolio KPIs, approval rate trends, score distribution, audit readiness |
| **Head of Data Science / Model Risk** | Both | Champion/challenger governance, MRM sign-off, calibration evidence, UC lineage |

The demo is explicitly framed for **Chief Credit Officers, Credit Risk Directors, Heads of Data Science, Chief Underwriting Officers, and Actuarial leads** — the people who own both the model risk and the regulatory relationship.

---

## The Demo Narrative

The demo opens with a **persona selector** on a landing page. The presenter chooses a segment — **Banking** or **Insurance** — and a role. The same Lakebase tables, the same Unity Catalog lineage, and the same MLflow model registry underpin both segments.

### Banking Segment

The **Technical Analyst** view demonstrates a complete credit decision pipeline:

1. A customer ID is entered. Lakebase returns the feature vector in approximately 4ms — the same sub-15ms p95 latency measured in the benchmark notebook at 100 concurrent requests.
2. External enrichment signals are layered in: bureau score, cash flow score (Open Banking income verification), KYC/AML gate, PEP screening, and fraud velocity check.
3. The LightGBM champion model scores the customer. The decision banner shows the raw score against the defined cutoff — not a percentage confidence — alongside the model name, version, and alias.
4. The feature vector is presented in the **5 Cs of Credit** framework (Character, Capacity, Capital, Conditions, Profile) — the vocabulary credit underwriters already use.
5. On an APPROVE decision, a **bancassurance cross-sell panel** immediately surfaces propensity scores for Credit Protection, Auto Insurance, and Life Insurance — computed from the same feature vector already in Lakebase, with no separate batch run.

A second scenario demonstrates a **KYC FAIL**: a customer whose model score clears the cutoff is declined because derogatory marks trigger the compliance gate. The audit trail shows both outcomes — model recommended approve, compliance rule declined — separately and traceably.

The **model selector** allows switching between LightGBM (champion), XGBoost (challenger), and isotonic-calibrated Logistic Regression (challenger) mid-demo. All three scores appear in a comparison panel simultaneously. This is a working implementation of SR 26-2 champion/challenger infrastructure, not a slide.

The **Risk Officer** view shows portfolio KPIs reading live from Lakebase: approval rate trend with anomaly detection, score distribution in FICO bands, a clickable Decision Mix donut that drills into top reason codes, and a live decision feed.

### Insurance Segment

The **Underwriting Analyst** view replaces the 5 Cs with actuarial groupings (Risk Profile, Financial Health, Policyholder). The decision output includes an actuarial score (0–100), a risk class (Preferred / Standard / Substandard), and an Open Insurance panel showing cross-insurer claims history, policy count, and loss ratio — sourced from the equivalent of SUSEP OPIN Circular 635 / CLUE / ISO data. A Substandard risk class triggers a "Rated Up (+20%)" indicator: the policy is issued at a higher premium tier rather than declined.

The calibrated Logistic Regression challenger is highlighted specifically for insurance: when the risk officer asks whether a predicted 5% loss ratio means 5% realized losses, isotonic calibration is the answer — and it is the documented requirement under CNSP 321 and Solvency II ORSA actuarial technical notes.

---

## Databricks Products Demonstrated

| Product | Role in the Demo |
|---|---|
| **Databricks Lakebase** | Real-time OLTP feature store — three PostgreSQL tables (`{catalog}.{schema}` equivalent: `credit_features`, `credit_limits`, `decision_log`) served via a single endpoint with B-tree primary key indexes; sub-15ms p95 point lookups at 100 concurrent requests |
| **Delta Lake / Unity Catalog** | Bronze and Silver feature tables; registered model store; decision log partitioned by outcome; full lineage graph from raw data through features, model, and decision |
| **MLflow (Unity Catalog Model Registry)** | Three models registered with champion/challenger aliases: LightGBM (champion), XGBoost (challenger), isotonic-calibrated Logistic Regression (challenger); AUC, Brier Score, and KS Statistic logged per run |
| **Databricks Apps** | Interactive credit decisioning UI — two segments (Banking / Insurance), three personas (Technical Analyst, Underwriting Analyst, Risk Officer), model selector, cross-sell panel; authenticates via built-in service principal with OAuth credential exchange to Lakebase |
| **Databricks Workflows (Jobs)** | Five-notebook pipeline orchestrated as a multi-task job with serverless compute; dependency chain enforced; credentials injected via Databricks Secrets |
| **Databricks Asset Bundles (DABs)** | `databricks.yml` declares the full deployment — job, app, variables — deployable to `dev` and `prod` targets with a single CLI command |
| **Databricks Secrets** | Secret scope stores the Lakebase endpoint path; SDK `generate_database_credential` exchanges it for short-lived PostgreSQL credentials at runtime — no static passwords anywhere in the pipeline |
| **Serverless Compute** | Notebooks and the pipeline job run on serverless; the App runs on the Databricks Apps serverless runtime |

---

## Architecture: The Unified Platform Collapse

The core architectural argument is the elimination of the three-system stack:

```
Raw Data → Delta (Bronze/Silver) → Lakebase (serving) → MLflow Model → APPROVE/DECLINE → Decision Log
                                         ↑                   ↑                ↓
                                    sub-15ms p95          champion       UC Lineage
                                   (serverless)            (MLflow)     (full audit trail)
```

**One catalog, one lineage graph, one team to operate.**

The pipeline is implemented across six notebooks:

| Notebook | Function |
|---|---|
| Setup & verification | Confirms Lakebase connectivity and creates the UC schema |
| Synthetic data generation | Generates 100K synthetic credit feature records; writes to Delta (training) and Lakebase (serving) simultaneously — demonstrating that the same data lives in both layers without an ETL hop |
| Multi-model training | Trains LightGBM (champion), XGBoost (challenger), and isotonic-calibrated Logistic Regression (challenger); logs AUC, Brier Score, and KS Statistic to MLflow; registers all three in Unity Catalog with `champion` aliases |
| Feature store sync | Runs Silver-layer feature engineering in Spark; syncs enriched features to Lakebase; creates a Unity Catalog Delta table as a governed SQL view over the live Lakebase data |
| Real-time serving benchmark | Measures end-to-end decision latency (feature lookup + limit check + model inference + reason codes) at 1–500 concurrent requests; validates a p99 < 50ms SLA gate |
| Decision log | Simulates decisions; writes the full audit trail — feature snapshot, model version, score, decision, reason codes, latency — to both Delta and Lakebase; demonstrates UC lineage reconstruction |

The authentication utility notebook implements a four-priority credential resolution chain (SDK `generate_database_credential` → notebook context token → Service Principal M2M OAuth → stored PAT), making the same code work across interactive notebooks, serverless jobs, and the Databricks App without modification.

---

## Business Value & Concrete Outcomes

### Quantified Performance
- **Feature lookup latency**: p50 ~4–7ms, p95 ~8–14ms, p99 ~12–22ms at 100 concurrent requests — measured in the benchmark notebook on serverless Lakebase (illustrative example from AWS us-east-1)
- **SLA gate**: p99 < 50ms at 100 concurrent requests — PASS on the reference configuration
- **Throughput**: approximately 1,400 decisions/second at 100 concurrent requests (illustrative example)
- **Full decision loop**: Lakebase feature lookup + limit check + LightGBM inference + reason codes, end-to-end

### Operational Value
- **Eliminated external feature store infrastructure**: Lakebase replaces Redis, Cassandra, or a managed feature store service — one fewer system to provision, monitor, and operate
- **Single audit artifact**: Unity Catalog lineage covers raw data → engineered features → registered model → decision log; a regulator's question is answered with one URL, not a three-system reconstruction
- **Bancassurance cross-sell at zero marginal cost**: propensity scores for insurance products are computed at credit decision time from features already in Lakebase — no separate batch pipeline, no additional data movement

### Regulatory Readiness
The demo surfaces regulatory framing inline — on the decision screen, not in a separate report:

| Regulation | Requirement | Demo Evidence |
|---|---|---|
| SR 26-2 (US Federal Reserve / OCC) | Model inventory, materiality tiers, champion/challenger tracking | Model governance panel + working model selector |
| CMN 4.966 / IFRS 9 (Brazil BACEN) | Point-in-Time PD calibration, auditability | Score vs. cutoff display + calibrated model comparison |
| LGPD Art. 20 / FCRA / GDPR Art. 22 | Right to explanation — reason codes per decision | Feature vector + 5 Cs grouping + RC01–RC08 codes |
| CNSP 321 / Solvency II ORSA | Actuarial technical note — calibration methodology documented | Isotonic calibration panel + model comparison |
| EU AI Act Annex III (effective Aug 2026) | Insurance underwriting = high-risk AI; conformity assessment required | Full per-decision audit trail + model lineage |
| FATF Recommendation 12 | PEP = Enhanced Due Diligence, not auto-decline | PEP CLEAR / FLAGGED chip with correct EDD escalation logic |

---

## Sub-Industry Fit

This accelerator sits at the intersection of three banking and insurance use cases:

1. **Consumer credit decisioning** (banking): real-time automated underwriting for retail credit products, with Open Banking income verification for thin-file resolution
2. **Actuarial underwriting** (insurance): real-time risk class assignment and premium rating, with cross-insurer claims history via Open Insurance data sharing frameworks
3. **Bancassurance cross-sell** (bancassurance): propensity scoring for insurance products triggered at the moment of credit approval — the digital bancassurance model demonstrated by leading fintechs and incumbent banks in Brazil, Southeast Asia, and Europe

The same Lakebase feature store, the same MLflow model registry, and the same Unity Catalog lineage serve all three use cases. The segment selector in the Databricks App is the only layer that changes — the data architecture is identical.

---

## What Is and Is Not in This Accelerator

**Included:**
- End-to-end working pipeline (six notebooks, one Databricks App, one Workflows job)
- Three trained and registered models with champion/challenger infrastructure
- Latency benchmark with SLA gate validation
- Two business segments (Banking, Insurance) with three personas each
- Full authentication utility supporting interactive, job, and App contexts
- Databricks Asset Bundle for repeatable deployment
- Comprehensive documentation: demo talk tracks, metric glossary, segment-specific regulatory framing, authentication guide

**Not included:**
- Live connections to real credit bureaus, KYC providers, or Open Banking APIs (all external enrichment is simulated with realistic latency profiles)
- Production-grade data quality checks or data contracts
- A/B testing or online learning infrastructure
- Lakebase instance provisioning (must be created through the Databricks UI before running the pipeline)