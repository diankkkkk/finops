# Claims Call Centre (Insurance) — Technical Overview

This demo implements an **agentic next-best-action (NBA) operator console** for a home-insurance claims call centre, built on Databricks. It demonstrates **one governed platform serving two latencies**:

- **In-call assistance**: per-utterance enrichment + cited NBA cards for the handler
- **Seconds-later analytics**: the same events land in Delta for **Genie** Q&A and **Lakeview** dashboards

All data is **synthetic** and the insurer is fictional.

---

## 1) Solution summary (what it is)

**Primary user experience:** a web-based operator console that replays a scripted call and, as each customer utterance arrives, shows:

- **Customer 360** (profile, policies, claims)
- **Cross-channel interaction timeline**
- **Live transcript** with sentiment and risk flags (vulnerability / fraud)
- **Next-best-action cards** (resolution, product, risk prompts) with:
  - confidence score
  - **policy/playbook clause citation**
  - a **reasoning trace** (“Why?”)
  - operator feedback (accept/dismiss)

**Secondary experiences:**

- **Lakeview dashboards** for supervisor / compliance / manager personas
- **Genie space** for natural-language questions over the Gold analytics layer
- Optional **Lakebase** serving layer for OLTP-style reads (with fallback to Delta)

---

## 2) Databricks products used (as implemented)

### Core Lakehouse & Governance
- **Delta Lake on Unity Catalog** for Bronze/Silver/Gold/RAG layers
- **Unity Catalog** for governed access and lineage across tables and views  
  *Note:* The repo uses UC schemas and tables; it does not include a separate governance policy pack beyond table/view creation and grants handled by deployment scripts.

### AI & Retrieval
- **Foundation Model APIs via Model Serving endpoints**  
  Used for:
  - fast per-utterance classification/enrichment (intent, sentiment, risk)
  - “smart” generation for coverage answers and operator Q&A
- **Vector Search**
  - Delta-sync indexes over:
    - clause-level policy/playbook corpus
    - product catalog text
  - Embeddings via an embeddings model endpoint

### BI & Natural Language Analytics
- **Lakeview dashboards** built programmatically via API
- **AI/BI Genie** space created over Gold views/tables

### Application Layer
- **Databricks Apps**
  - FastAPI backend + static JS/HTML/CSS frontend
  - Queries UC tables through a **SQL Warehouse** using the app identity

### Optional Serving (OLTP)
- **Lakebase (managed Postgres)** (optional)
  - Used to serve Customer 360 and interaction timeline with low-latency reads
  - The app **falls back to Delta** if Lakebase is not configured or unreachable

### Streaming (Variant)
- A **Structured Streaming** variant exists (readStream → foreachBatch → Delta) designed for serverless execution using `availableNow`/`once` triggers.
- **Spark Real-Time Mode is not used** in this repo (and is explicitly called out as not reachable in the referenced environment).

### Not present / not implemented in this repo
- **Lakeflow Pipelines / Delta Live Tables**: not used; pipelines are orchestrated by Python scripts.
- **MLflow tracking / model registry workflows**: not implemented as an end-to-end training lifecycle (the demo logs decision traces to Delta; it does not implement automated retraining).
- **Feature Store**: referenced conceptually in narrative/spec material, but not implemented as a Databricks Feature Store asset in the deployment scripts.

---

## 3) Architecture (components)

### Logical components
1. **Synthetic call data foundation**
   - Scripted transcripts + synthetic C360/policies/claims/history
2. **RAG corpus**
   - Policy wordings + internal playbooks chunked **by clause**
3. **Vector Search retrieval**
   - Clause retrieval for grounded answers and citations
4. **Specialist agents (per utterance)**
   - Intent + question detection
   - Sentiment / escalation risk
   - Risk detection (fraud + vulnerability)
   - Coverage & entitlement (LLM + retrieval)
   - Propensity / eligibility (rules + precomputed matrix)
5. **NBA decision engine**
   - Rules-based ranking + **guardrails**
   - Emits:
     - surfaced recommendation card(s)
     - reasoning trace
     - guardrail audit events
6. **Serving & consumption**
   - Operator console (Databricks App)
   - Lakeview dashboards
   - Genie space
   - Optional Lakebase read-model

---

## 4) Data model & medallion flow (Bronze → Silver → Gold)

The repo uses a **medallion-style layout** in Unity Catalog schemas. Use placeholders below:

- `{catalog}.{schema_prefix}bronze`
- `{catalog}.{schema_prefix}silver`
- `{catalog}.{schema_prefix}gold`
- `{catalog}.{schema_prefix}rag`

### Bronze (raw capture)
- **Raw utterances**: one row per utterance with timestamps, speaker, text, scenario metadata

### Silver (enrichment)
- **Enriched utterances**: per-utterance outputs from specialist agents, including:
  - sentiment label + score
  - intent taxonomy + question flag
  - extracted entities (serialized)
  - vulnerability/fraud signals + reasons

### Gold (business-ready + audit)
Gold contains both **read models** and **auditability artifacts**:

- **Customer 360 profile** (serialized policy/open-claim arrays)
- **Interaction history** (cross-channel timeline)
- **Claims and policies** reference tables
- **Recommendation queue** (the cards the console renders)
- **NBA decision trace** (candidates, guardrails fired, reasoning, latency)
- **Guardrail audit** (guardrail firings + operator action for warned items)
- **Suggestion feedback** (accept/dismiss + optional rating)
- **Operator queries** (ask-the-assistant Q&A with citations)
- **Outcome capture** (dataset scaffold for learning loop)

### RAG schema
- **Policy/playbook clause table** (clause-level chunks)
- **Product catalog table** (for retrieval and citations)
- **Eligibility/propensity matrix** (precomputed per customer/product)

---

## 5) End-to-end data flow

### Batch/replay pipeline (primary demo mode)
The main pipeline is a **deterministic replay loop** that reads the scripted transcript and processes utterances sequentially.

1. **Ingest**: scripted utterances are loaded into Bronze
2. **Per-utterance enrichment**: specialist agents produce Silver fields
3. **Retrieval**: coverage agent retrieves clauses via Vector Search (with a SQL keyword fallback in the app)
4. **NBA orchestration**:
   - ranks candidate actions
   - applies guardrails
   - writes surfaced cards + trace + audit to Gold
5. **Consumption**:
   - App polls Gold/Silver to render transcript, flags, cards, and traces
   - Lakeview/Genie query Gold views/tables

### Optional OLTP serving path (Lakebase)
- Gold C360/timeline can be **materialized into Lakebase** (optional)
- The app attempts Lakebase first for C360/timeline; if unavailable, it reads from Delta

### Structured Streaming variant (optional)
A separate streaming implementation exists that:
- reads queued utterances from Delta as a stream
- enriches in `foreachBatch`
- writes enriched outputs to Delta sink tables

This is **not** the default path the console reads from (the console reads the batch tables unless re-pointed).

---

## 6) Guardrails & explainability (what is logged)

The NBA engine is **rules-based and deterministic** and produces an inspectable trace. Guardrails are applied before surfacing cards.

Guardrail concepts implemented and logged include (as described in repo docs):
- confidence thresholding (volume control)
- compliance controls
- vulnerability “show-with-warning” advisory (operator decides; decision logged)
- context suppression (e.g., avoid pitching during service failure / fraud referral)
- fatigue / cooldown controls
- channel-fit controls

**Explainability artifacts:**
- **Decision trace**: candidates, scores/verdicts, guardrails fired, selected recommendation, reasoning text, latency
- **Guardrail audit**: guardrail name, reason, and operator action where applicable
- **Citations**: every surfaced card is designed to include a source clause/document

---

## 7) Application architecture (Databricks App)

### Backend (FastAPI)
- Serves static UI and exposes APIs for:
  - call list and call state
  - transcript slices up to a sequence number
  - cards + reasoning traces
  - accept/dismiss feedback writes
  - ask-the-assistant Q&A with citations
  - wrap-up summary generation and outcome capture

### Data access patterns
- Uses **Databricks SQL connector** to query UC tables via a **SQL Warehouse**
- Uses **Databricks REST APIs** (via SDK) for:
  - Vector Search queries
  - Model Serving invocations

### Lakebase fallback behavior
- If Lakebase connection details are provided and reachable, C360/timeline are served from Lakebase
- Otherwise, the app reads the same data from Delta Gold

---

## 8) ASCII architecture diagram

```text
                 (synthetic scripted calls)
                           |
                           v
                Bronze Delta (raw utterances)
                           |
                           v
     +--------------------------------------------------+
     | Specialist agents (Foundation Model APIs)         |
     |  - intent + question detection                    |
     |  - sentiment / escalation risk                    |
     |  - vulnerability + fraud signals                  |
     |  - coverage & entitlement (LLM + Vector Search)   |
     |  - propensity (rules + eligibility matrix)        |
     +---------------------------+----------------------+
                                 |
                                 v
                     Silver Delta (enriched utterances)
                                 |
                                 v
     +--------------------------------------------------+
     | NBA decision engine (rules + guardrails)          |
     |  - ranks candidates                               |
     |  - applies guardrails                             |
     |  - emits reasoning trace + audit                  |
     +---------------------------+----------------------+
                                 |
                                 v
        Gold Delta (recommendations, traces, audits, C360)
                 |                         |
                 |                         +--> Lakeview dashboards
                 |                         +--> Genie space
                 |
                 +--> (optional) Lakebase read-model (C360/timeline)
                                 |
                                 v
                         Databricks App (operator console)
```

---

## 9) Deployment & orchestration approach

### Databricks Asset Bundle (DAB)
- The repo includes a **Databricks Asset Bundle** that deploys the Databricks App and configures access to a SQL Warehouse.
- Workspace-specific values are passed as **bundle variables** (catalog, warehouse id, etc.).

### Idempotent setup scripts
The solution is deployed via a sequence of idempotent Python entrypoints that:
- create schemas/tables
- load synthetic data
- build Vector Search indexes
- run the enrichment + NBA pipeline
- create Gold analytics views
- create/publish Lakeview dashboards
- create a Genie space
- optionally provision/populate Lakebase

*Note:* Orchestration is script-driven; **Lakeflow Pipelines are not used**.

---

## 10) Prerequisites (workspace + permissions)

### Required
- A Databricks workspace with:
  - **Unity Catalog** enabled and a writable `{catalog}`
  - A **SQL Warehouse** (serverless is acceptable)
  - **Vector Search** enabled
  - **Foundation Model APIs** enabled for:
    - a “fast” chat model endpoint (per-utterance agents)
    - a “smart” chat model endpoint (coverage + Q&A)
    - an embeddings model endpoint (Vector Search)
- Permissions to:
  - create schemas/tables/views in `{catalog}`
  - create Vector Search endpoints/indexes (or use an existing endpoint if permitted)
  - create Lakeview dashboards and (optionally) publish them
  - create a Genie space (API availability can vary; the script attempts supported endpoints)

### Optional
- **Lakebase** instance reachable from the App identity (host + database/schema configuration)
- **`ai_transcribe` SQL function** enablement (Beta / preview feature) if demonstrating audio-to-transcript; the repo supports running without real audio by falling back to a representative example (clearly labeled in the demo narrative).

---

## 11) Operational notes & known constraints (as documented)

- The default demo mode is **replay-driven**, not live microphone capture.
- The batch pipeline processes utterances in a loop; **agents are not parallelized end-to-end**, and measured decision latency can be several seconds on turns that require coverage + retrieval.
- A Structured Streaming variant exists, but:
  - serverless streaming constraints apply (no continuous triggers; `availableNow`/`once` patterns)
  - the console is not wired to read the streaming sink tables by default
- Lakebase is optional and may be unavailable depending on workspace permissions; the app includes a Delta fallback path.

---

## 12) Typical use cases to position (insurance call centre)

- **Real-time agent assist**: reduce handle time and after-call work with cited guidance
- **Compliance & Consumer Duty evidence**: vulnerability advisories + operator decision logging
- **Fraud signal triage**: internal-only indicators and referral guidance without tipping off customers
- **Supervisor analytics**: near-real-time visibility into sentiment, intents, guardrails, and outcomes
- **Promptable BI**: ask Genie questions over the same Gold layer used by the app

---

## 13) Configuration placeholders (avoid hardcoding)

When adapting this demo, treat these as parameters:
- `{catalog}`: UC catalog to deploy into
- `{schema_prefix}`: schema namespace prefix (e.g., `{schema_prefix}bronze`)
- `{warehouse_id}`: SQL Warehouse used by the App and dashboards
- `{vector_search_endpoint}`: Vector Search endpoint name
- `{fast_model_endpoint}`, `{smart_model_endpoint}`, `{embedding_model_endpoint}`: Model Serving endpoints for inference/embeddings
- `{lakebase_host}` and related connection settings (optional)

---

## 14) What to read next (repo docs)

- Narrative and demo flow: **story + runbook + demo script**
- Deployment: **setup and deploy instructions**
- PDR/spec: phased requirements and constraints (including streaming notes)

(These are described at a functional level here to keep this document reusable and free of workspace- or file-specific paths.)