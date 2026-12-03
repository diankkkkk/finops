# Business Value: Intelligent Personalization for Life Insurance

## Executive Summary

Life insurers sit on some of the richest customer data in financial services — yet most of it never gets used. Policy records, premium payment histories, agent call transcripts, and policy documents live in separate systems, and the people who need to act on that data — agents, marketing teams, and sales leaders — have no practical way to bring it together. The result is generic outreach, missed cross-sell and upsell windows, and revenue left on the table.

This demo, **Intelligent Personalization for Life Insurance**, shows how the Databricks Data Intelligence Platform unifies those siloed signals into a governed Customer 360, applies machine learning and generative AI to score and segment customers, and surfaces next-best-action recommendations through an interactive activation layer — all without requiring a single line of customer-provided data (the demo is fully synthetic and self-contained).

---

## The Customer Pain

### Siloed Data, Blind Agents

A typical life insurer manages at least three distinct data worlds:

| Data World | What It Contains | Where It Lives |
|---|---|---|
| **Structured / transactional** | Customer demographics, policy types, coverage amounts, premium payment history | Core policy admin systems, CRM |
| **Unstructured / conversational** | Agent call transcripts, policy documents, rider requests | Document stores, call-center platforms |
| **Enrichment / behavioral** | Third-party demographic overlays, investment propensity signals | External data vendors |

Because these worlds are never joined, agents operate on incomplete pictures. They cannot tell which customers are financially ready for a Whole Life or Indexed Universal Life upgrade, which policyholders have recently mentioned investment interest on a call, or which families with dependents are dangerously underinsured. Targeting stays gut-feel and generic, conversion rates stay low, and high-value customers churn before they are ever offered the right product.

### The Cost of Inaction

- **Missed cross-sell / upsell revenue**: Agents cannot prioritize outreach to the customers most likely to convert.
- **Slow, manual segmentation**: Analysts spend weeks building static segments in spreadsheets that are stale by the time they reach the field.
- **No explainability**: Even when a model exists, agents distrust black-box scores they cannot interrogate.
- **Governance gaps**: Combining customer data across systems without a unified catalog creates compliance risk.

---

## Target Persona and Audience

This demo is designed to resonate with multiple stakeholders in a life insurance or diversified financial services organization:

| Persona | What They Care About |
|---|---|
| **Chief Marketing Officer / Head of Distribution** | Increasing conversion rates on cross-sell and upsell campaigns; reducing cost per acquired policy |
| **VP of Analytics / Chief Data Officer** | Unifying data assets under governed infrastructure; accelerating time-to-insight for the data science team |
| **Data Science / ML Engineering Team** | A reproducible, MLflow-tracked pipeline for propensity modeling and clustering; ability to iterate on features without rebuilding infrastructure |
| **Field Agent / Sales Manager** | A simple, explainable view of which customers to call and what to offer — without needing to query a database |
| **IT / Platform Engineering** | A portable, bundle-deployable solution that runs in any workspace with parameterized catalog and schema targets |

---

## The Demo Narrative

### Act 1 — Unify the Data

The demo begins with an exploratory data analysis notebook that examines a baseline customer dataset, establishing the shape of the problem. Three synthetic data generation steps then produce a realistic life-insurance universe:

- **Structured data**: ~1,000 synthetic customers with demographics, income, occupation, and dependents; associated policies (Term, Whole Life, Indexed UL) with coverage amounts and premiums; multi-month transaction histories with on-time, late, and missed payment statuses; and cross-sell outcome labels.
- **Unstructured data**: 1,000 simulated agent call transcripts (customers mentioning investment interest, upgrade intent, dependent changes) and 1,000 policy documents (references to term life, whole life, indexed UL, and riders) — stored as Delta tables in Unity Catalog, mirroring how real parsed documents would land after an ingestion pipeline.
- **Dashboard enrichment data**: A correlated synthetic dataset of 5,000 customers with portfolio values, investment propensity scores, credit scores, and education levels, used to power the AI/BI dashboard visualizations.

All data is written to managed Delta tables in Unity Catalog under a parameterized `{catalog}.{schema}` namespace, so the demo runs in any workspace without modification.

Two ETL notebooks then promote raw data to Silver-quality tables:

- **Structured ETL**: Fuzzy deduplication of customer records (using token-sort name matching and email similarity), filtering of invalid policies, transaction validation against live policy IDs, and column-type normalization.
- **Unstructured ETL**: Keyword signal extraction from call transcripts (investment mentions, upgrade mentions, dependent mentions) and policy documents (product type mentions, rider mentions), aggregated per customer into a unified signals table.

The result is a governed, joined feature set that no downstream system previously had access to.

### Act 2 — Score and Segment

With a unified feature layer in place, two modeling notebooks run in parallel:

**Propensity Modeling (XGBoost + MLflow)**

An XGBoost classifier is trained on the joined structured features — income, age, dependents, number of policies, total coverage, average premium — to predict cross-sell propensity. The model is tracked end-to-end in MLflow: parameters, metrics (accuracy), and the serialized model artifact are all logged. Predictions are written back to Unity Catalog as a scored customer table, and a rule-based high-propensity flag (income > threshold AND existing policy holder) provides an interpretable complement to the ML score.

**Behavioral Clustering with GenAI Persona Labeling (KMeans + HDBSCAN + LLM)**

A second notebook builds a richer segmentation pipeline:

1. **Feature assembly**: Structured customer attributes are joined with unstructured signals (call and document keyword flags) using Spark MLlib's `VectorAssembler` and `StandardScaler`.
2. **KMeans clustering**: Five behavioral clusters are fit and logged to MLflow.
3. **HDBSCAN clustering**: A density-based algorithm identifies tighter, noise-aware clusters; silhouette score is logged to MLflow for comparison.
4. **Noise reassignment**: Customers labeled as noise by HDBSCAN are reassigned to the nearest real cluster centroid using Euclidean distance, ensuring every customer receives a segment.
5. **LLM persona labeling**: Cluster summary statistics (average age, income, coverage, premium, and keyword signal rates) are formatted into structured prompts. An LLM interprets each cluster and returns a concise segment name and a one-to-two sentence persona description. The demo ships with pre-computed personas — for example, *"Affluent Strategists: High-premium, well-insured customers who might value legacy planning options like Whole Life with riders"* — illustrating the output without requiring a live LLM call during every demo run.

The four named personas produced in the demo are illustrative examples of the output format:

| Cluster | Segment Name | Persona Summary |
|---|---|---|
| 0 | Cost-Conscious Policyholders | Basic coverage customers with modest premiums who may benefit from Whole Life or Indexed UL education |
| 1 | Affluent Strategists | High-premium, well-insured customers who might value legacy planning options like Whole Life with riders |
| 2 | Conservative Planners | Older, stable income customers with average coverage; may consider policy add-ons or Indexed ULs |
| −1 (reassigned) | Midlife Wealth Builders | Moderate-to-high income customers with strong coverage; likely open to supplemental riders or Indexed UL |

### Act 3 — Activate

The final notebook assembles an activation layer: it joins ML predictions with customer metadata and applies four business-rule segment flags — High Propensity Lead, High Net Worth, Professional, and Uninsured with Dependents — producing a clean, agent-ready table in Unity Catalog.

Three activation surfaces bring this to life for different audiences:

**AI/BI Dashboard (Lakeview)**

An embedded dashboard provides visual analytics across the full customer base:
- Segment distribution (pie chart)
- Investment propensity by segment (stacked bar)
- Portfolio value vs. income scatter plot by segment
- Gender and demographic breakdowns
- Customer risk profile (High / Medium / Low)
- Lead funnel breakdown (HNW Likely to Buy, Professional Likely to Buy, Other Likely to Buy, Low Propensity)
- Top prospects for sales campaigns with recommended products, opportunity types (Cross-Sell vs. Upsell), and estimated potential commission

**Genie Data Assistant**

A Genie space is configured over the demo's Unity Catalog tables, giving agents and analysts a natural-language interface to the data. An agent can ask questions like "Which high-net-worth customers in the Professional segment have not been contacted this quarter?" without writing SQL. The Genie space is embedded directly in the Streamlit activation app via the Genie Conversations API, with OAuth user-level authorization so every query runs under the signed-in user's permissions.

**Streamlit Activation App (Databricks Apps)**

A Databricks App serves as the unified front end for field agents and sales managers. It provides three navigation views:

1. **Customer Segment Analysis**: The embedded AI/BI dashboard, giving a full visual overview of the customer portfolio.
2. **Customer Analysis and Upsell Opportunities**: A SQL-backed view of the scored and segmented customer table, surfacing ranked prospects with recommended products and opportunity types.
3. **Data Assistant**: The embedded Genie conversational interface, allowing free-form natural-language queries against the underlying data.

The app authenticates via on-behalf-of-user (OBO) OAuth, meaning every data access respects the signed-in user's Unity Catalog permissions — no service principal credentials are embedded in the application.

---

## Databricks Products Demonstrated

| Product | Role in the Demo |
|---|---|
| **Delta Lake / Unity Catalog** | Governed storage for all Bronze, Silver, and Gold tables; parameterized `{catalog}.{schema}` namespace; managed table lifecycle via setup and teardown notebooks |
| **Databricks Notebooks** | End-to-end pipeline from EDA through data generation, ETL, model training, clustering, and activation — all parameterized and idempotent |
| **Databricks Workflows (Jobs)** | Databricks Asset Bundle–deployed pipeline job orchestrating all notebook tasks with explicit dependency ordering |
| **MLflow (Managed)** | Experiment tracking for XGBoost propensity model and KMeans/HDBSCAN clustering runs; parameter, metric, and model artifact logging |
| **Spark MLlib** | Distributed feature assembly (`VectorAssembler`), scaling (`StandardScaler`), and KMeans clustering at scale |
| **Databricks SQL / Serverless SQL Warehouse** | Powers all dashboard queries and the Streamlit app's SQL execution layer |
| **AI/BI Dashboards (Lakeview)** | Visual analytics layer for segment distribution, propensity analysis, portfolio scatter plots, risk profiles, and top prospect tables |
| **Genie (AI/BI Genie Spaces)** | Natural-language data assistant embedded in the activation app; backed by Unity Catalog tables; user-level OAuth authorization |
| **Databricks Apps** | Hosts the Streamlit activation app with OBO user authorization and environment-variable–driven configuration; no credentials stored in code |
| **Databricks Asset Bundles (DAB)** | Infrastructure-as-code deployment of the pipeline job, app, and setup/teardown jobs across dev and prod targets; fully parameterized, no hardcoded workspace values |
| **LLM / Foundation Models** | Used to generate human-readable persona labels from cluster summary statistics (prompt construction demonstrated in clustering notebook) |

---

## Business Value and Concrete Outcomes

### Quantifiable Levers

| Outcome | Mechanism |
|---|---|
| **Higher cross-sell / upsell conversion** | Agents receive a ranked, scored list of customers with specific product recommendations (e.g., Whole Life with riders for Affluent Strategists) rather than undifferentiated lists |
| **Faster segmentation cycles** | What previously required weeks of analyst work in spreadsheets is replaced by a reproducible, automated pipeline that refreshes on demand |
| **Reduced targeting waste** | The lead funnel breakdown separates HNW Likely to Buy, Professional Likely to Buy, and Low Propensity customers, allowing marketing spend to concentrate on the highest-value segments |
| **Agent trust through explainability** | Rule-based segment flags (High Propensity, High Net Worth, Professional, Uninsured with Dependents) complement the ML score with interpretable business logic agents can reason about |
| **Governance and compliance** | All data assets live in Unity Catalog with lineage, access control, and a clean teardown path — reducing the risk of ungoverned data sprawl across systems |
| **Self-service analytics** | The Genie data assistant eliminates the analyst bottleneck for ad-hoc questions, putting data access directly in the hands of agents and sales managers |

### Where This Fits in the Sub-Industry

Life insurance is a relationship business with long policy lifecycles and infrequent natural touchpoints. The window to cross-sell an investment product or upsell a term policyholder to Whole Life is narrow and often signaled by life events (new dependent, income change, approaching retirement) that show up in call transcripts and policy documents long before they appear in structured systems. This demo addresses the core intelligence gap: the inability to act on those signals at scale, in time, with the right product recommendation.

The use case sits at the intersection of **customer intelligence**, **next-best-action marketing**, and **agent enablement** — three of the highest-ROI investment areas for life and annuity carriers modernizing their distribution capabilities. It is directly applicable to:

- **Life and annuity carriers** seeking to grow in-force revenue from existing policyholders
- **Bancassurance and wealth management arms** of banks that cross-sell insurance alongside investment products
- **Independent marketing organizations (IMOs)** and managing general agents (MGAs) that need to prioritize agent outreach across large books of business

---

## Technical Portability and Demo Readiness

The demo is fully self-contained: all data is generated synthetically by the pipeline notebooks, so there are no external data dependencies, no customer PII, and no environment-specific credentials. The entire pipeline is parameterized via notebook widgets (`catalog`, `schema`) and bundle variables, making it deployable to any Databricks workspace by setting two values. A Databricks Asset Bundle definition covers the pipeline job, the Streamlit app, and setup/teardown jobs, with separate `dev` and `prod` targets. The Genie space and AI/BI dashboard require a one-time manual import step (documented in the deployment guide), after which all three activation surfaces — dashboard, Genie assistant, and Streamlit app — are live and connected.