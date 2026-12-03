# Claims Call Centre — Real-Time Voice Analytics Demo

## Overview

This demo showcases an **agentic next-best-action (NBA) system** for a home-insurance claims call centre, built entirely on Databricks. A live operator console surfaces Customer 360 context, real-time sentiment, and cited next-best-action cards as a scripted call replays; the same enriched data feeds AI/BI Genie and a Lakeview dashboard for supervisors and compliance officers.

**All data is synthetic. The insurer ("Northbrook Insurance") and every customer, policy, and claim are entirely fictional.**

---

## Databricks Products Showcased

| Product | Role in Demo |
|---|---|
| **Databricks Apps** | Operator console (FastAPI + vanilla JS) served as a managed application |
| **Foundation Model APIs** | Claude Haiku (fast per-utterance agents), Claude Sonnet (NBA + Q&A), GTE embeddings |
| **Vector Search** | Delta-sync indexes over policy wordings and product catalog for grounded, cited retrieval |
| **Unity Catalog** | Governance, lineage, and PII masking across every layer |
| **Lakebase** | Managed Postgres OLTP serving layer for millisecond reads of live call state and Customer 360 |
| **AI/BI Genie** | Plain-English Q&A over Gold analytics views |
| **Lakeview Dashboards** | Supervisor, compliance, and call-centre manager views |
| **Structured Streaming** | A genuine `readStream → foreachBatch → Delta` pipeline variant (serverless, `availableNow` trigger) |
| **SQL `ai_*` functions** | `ai_transcribe`, `ai_classify`, `ai_analyze_sentiment`, `ai_extract`, `ai_mask`, `ai_summarize` — all demonstrated in plain SQL |
| **Databricks Asset Bundle (DAB)** | Parameterised deployment of the app resource; no hardcoded workspace values |

---

## Architecture Summary

```
Scripted call (4 scenarios, 243 utterances)
        │
        ▼  utterance at a time (Python replay loop)
┌───────────────────────────────────────────────┐
│ SPECIALIST AGENTS (Foundation Model APIs)      │
│  intent + question detection   (Haiku)         │
│  CSAT / escalation risk        (Haiku)         │
│  risk: fraud + vulnerability   (Haiku)         │
│  coverage & entitlement        (Sonnet + RAG)  │
│  propensity                    (rules + C360)  │
└───────────────────┬───────────────────────────┘
                    ▼  candidate actions + scores
┌───────────────────────────────────────────────┐
│ NBA DECISION ENGINE  (rules-based)             │
│  rank = confidence × type weight               │
│  6 guardrails: confidence · compliance ·       │
│    vulnerability(WARN) · context · fatigue ·   │
│    channel fit                                 │
│  emits reasoning trace                         │
└──────┬──────────────────────────┬─────────────┘
       ▼ live                     ▼ async
  LAKEBASE (Postgres)        DELTA bronze→silver→gold
       ▼                          ▼
  DATABRICKS APP             Genie + Lakeview
  (NBA cards, C360,          (supervisor,
   ask-the-assistant)         compliance, CX)
```

---

## Prerequisites

Before deploying, ensure the following are available in your target workspace:

- **Databricks CLI** v0.280 or later, authenticated:
  ```bash
  databricks auth login --profile <your-profile>
  ```
- A **SQL warehouse** (Serverless is fine) — note its ID
- A **Unity Catalog catalog** you can write to (schemas are created with a configurable prefix, defaulting to `cc_`, so they will not collide with existing schemas)
- **Foundation Model APIs** enabled for the following endpoints (illustrative names — use whatever is available in your workspace):
  - A fast Claude model (e.g. `databricks-claude-haiku-4-5`)
  - A smart Claude model (e.g. `databricks-claude-sonnet-5`)
  - A GTE embeddings model (e.g. `databricks-gte-large-en`)
- **Vector Search** available in the workspace
- **Python 3.10+** locally — the setup scripts use only the standard library plus the Databricks CLI; no `pip install` is required for the deploy scripts themselves

---

## Step-by-Step Setup

### Step 1 — Clone and configure

```bash
git clone <repo-url>
cd call-centre
cp .env.example .env
```

Edit `.env` and fill in, at minimum:

| Variable | Description |
|---|---|
| `DB_PROFILE` | The CLI profile you authenticated above |
| `DB_HOST` | `https://<workspace>.cloud.databricks.com` (no trailing slash) |
| `DB_USER` | Your workspace user (owns dashboards) |
| `DB_WAREHOUSE` | Your SQL warehouse ID |
| `DB_CATALOG` | The catalog to build into |
| `DB_SCHEMA_PREFIX` | Keep `cc_` unless it clashes with existing schemas |

`.env` is git-ignored and auto-loaded by the configuration module. Shell environment variables override it, so you can also `export DB_CATALOG=<value>` per invocation.

---

### Step 2 — (Optional) Regenerate synthetic data

The generated data files are already committed to the repository and are deterministic (seeded), so this step is optional. Run it only if you have edited the scenario definitions, product catalog, policy wordings, or call scripts:

```bash
python3 scripts/generate_synthetic_data.py
```

This script uses only the Python standard library and produces all files under `data/generated/`. After regenerating, review `data/generated/validation_report.txt` to confirm all consistency checks pass.

---

### Step 3 — Build the data, RAG, agents, and analytics

The recommended approach is the single idempotent entrypoint, which sequences all numbered scripts in order:

```bash
python3 scripts/setup.py
```

To also build the optional Lakebase serving layer:

```bash
python3 scripts/setup.py --with-lakebase
```

Alternatively, run the numbered scripts individually — each is idempotent (`CREATE OR REPLACE` / `IF NOT EXISTS`) and reads config from `.env`:

```bash
# 1. Create schemas, Delta tables, and load synthetic data
python3 scripts/01_deploy_data.py

# 2. Chunk the policy/playbook corpus by clause and create Vector Search indexes
#    (index creation can take several minutes to come online; the script waits)
python3 scripts/02_deploy_rag.py

# 3. Run the 5 specialist agents + NBA decision engine over all 4 scripted calls
python3 scripts/03_run_pipeline.py --fast

# 4. Create Gold analytics views, Lakeview dashboard, and Genie space
python3 scripts/04_deploy_analytics.py

# 5. (Optional) Showcase ai_* SQL functions
python3 scripts/07_ai_functions_demo.py

# 6. (Optional) Showcase ai_transcribe: call audio → transcript in SQL
python3 scripts/10_ai_transcribe.py

# 7. Build the persona Lakeview dashboard (Overview / Compliance / Manager tabs)
python3 scripts/09_persona_dashboard.py

# 8. (Optional) Build the Lakebase OLTP serving layer
python3 scripts/05b_lakebase_direct.py   # requires LAKEBASE_HOST in .env
```

> **Note on `ai_transcribe`:** This is a Beta SQL function. An admin must enable it on the workspace Previews page, and it has limited regional availability. The script falls back gracefully to a representative sample if the function is not enabled or no audio files are present. Drop rendered audio clips into `data/audio/` (see that folder's README) and re-run the script to transcribe for real.

---

### Step 4 — Deploy the operator console (Databricks Asset Bundle)

The repository is a **Databricks Asset Bundle** (`databricks.yml`). Every workspace-specific value is a bundle variable with no hardcoded paths or resource IDs.

**4a. Validate the bundle:**

```bash
databricks bundle validate -t dev
```

**4b. Create `app/app.yaml` from the template:**

```bash
cp app/app.yaml.example app/app.yaml
# Then edit app/app.yaml and replace every <placeholder> with your values
```

`app/app.yaml` is git-ignored so your real values are never committed.

**4c. Deploy the bundle:**

```bash
databricks bundle deploy -t dev \
  --var="catalog=<catalog>,warehouse_id=<warehouse-id>,dash_id=<dashboard-id>"
```

Replace `<catalog>`, `<warehouse-id>`, and `<dashboard-id>` with your actual values. The `dash_id` is printed by the dashboard creation script in Step 3; it is optional (controls the "Open dashboard" link in the console).

The bundle creates or updates the app resource, syncs the `app/` directory, and grants the app `CAN_USE` on the SQL warehouse.

**4d. (Alternative) Manual app deployment without the bundle:**

```bash
databricks workspace import-dir ./app /Workspace/Users/<your-user>/callcentre-app \
  --overwrite --profile <your-profile>

databricks apps deploy <your-app-name> \
  --source-code-path /Workspace/Users/<your-user>/callcentre-app \
  --profile <your-profile>
```

The CLI prints the app URL on completion.

---

### Step 5 — Grant the app's service principal access to Gold tables

If you want the app to read under its own service principal (recommended for production-like demos):

1. Note the app's service principal ID (visible in the app settings in the Databricks UI)
2. Set `DB_APP_SP_ID=<sp-id>` in `.env`
3. Re-run the analytics and dashboard scripts — they will grant `SELECT` on the Gold tables to the service principal:
   ```bash
   python3 scripts/04_deploy_analytics.py
   python3 scripts/09_persona_dashboard.py
   ```

If `DB_APP_SP_ID` is blank, the grants are skipped and the app reads under your own identity.

---

### Step 6 — Verify the demo is healthy

```bash
python3 scripts/check_demo_health.py
```

This script asserts the expected behaviour for each scenario:
- Scenario 1 has resolution cards and **no** product cards (context guardrail)
- Scenario 2 has a product card grounded in prior interaction history
- Scenario 3 has exactly one **warned** product card (vulnerability advisory)
- Scenario 4 has fraud signals and no vulnerability false positive
- Every card cites a source clause

Exit code 0 means the demo is safe to present.

---

## How the Data Is Sourced and Generated

### Authored inputs (committed to the repository)

| Asset | Description |
|---|---|
| Scenario definitions | Structured customer, policy, claim, and interaction-history records for 4 hero customers; includes expected demo behaviour per scenario |
| Product catalog | 8 home insurance add-on products with eligibility rules and propensity signals |
| Policy wordings | RAG corpus — escape of water, storm damage, contents theft (clause-level Markdown) |
| Claims playbooks | RAG corpus — vulnerability/Consumer Duty, fraud indicators (clause-level Markdown) |
| Call scripts | 4 scripted home-insurance call dialogues with per-utterance speaker labels and fact blocks |

### Generated outputs (committed; regenerate with the data generation script)

The data generation script reads the authored inputs and produces:

| Output | Consumed by |
|---|---|
| Timestamped transcripts (JSON + JSONL) | Replay harness and streaming pipeline |
| Customer 360 profiles | Delta Gold → Lakebase serving |
| Interaction history | Delta Gold → Lakebase serving |
| Policies and claims | Delta Gold reference data |
| Pre-computed eligibility matrix | NBA propensity agent |
| Product catalog for Vector Search | Vector Search product index |
| TTS render manifest | Optional ElevenLabs audio production |
| Validation report | Consistency checks (spoken references, cadence, guardrail preconditions) |

The generator is deterministic (seeded) so demo runs are repeatable. After any edit to the authored inputs, re-run the generator and check the validation report before re-running the pipeline.

### Regenerating synthetic data

```bash
python3 scripts/generate_synthetic_data.py
```

After regenerating, re-run the pipeline and health check:

```bash
python3 scripts/03_run_pipeline.py --fast
python3 scripts/check_demo_health.py
```

---

## Running the Demo

Once deployed, open the app URL printed by the bundle deploy command (or visible in the Databricks Apps UI).

**Recommended demo flow (~5–7 minutes):**

1. Select **Scenario 3** from the call picker and press **▶ Start call**
2. Watch the Customer 360 panel populate as identity is verified turn by turn
3. When the customer discloses job loss, observe the vulnerability flag appear in the transcript header
4. When a product card appears with an amber advisory, click **Why?** to show the reasoning trace, then click **Dismiss** — the dismissal is logged as Consumer Duty evidence
5. Click **Management view** to show the guardrail audit table
6. Switch to **Scenario 2** to contrast: no flags, a product card grounded in a two-year-old interaction the handler never saw
7. Use the **Ask the assistant** box to demonstrate grounded Q&A with clause citations

**Persona lens:** Use the **View as** dropdown to spotlight the panels relevant to each stakeholder (call handler, compliance officer, CDO, data engineer).

**Architecture view:** Click **Architecture** to open the full solution diagram; hover any component for a description, click to open the real resource in the workspace.

---

## Teardown

To remove all resources created by the setup scripts:

```bash
python3 scripts/teardown.py        # drops schemas (CASCADE), Vector Search indexes,
                                   # dashboard, and Genie space
databricks bundle destroy -t dev   # removes the app resource
```

Set `DB_DASH_ID`, `DB_GENIE_ID`, and `LAKEBASE_HOST` (if used) in `.env` before running teardown so those resources are included; otherwise they are skipped.

`teardown.py` tolerates missing resources, so **`setup → teardown → setup` returns a clean, working state with no orphans**.

---

## Rebranding for a Customer

All customer-facing content is fictional and straightforward to swap:

| To change | Where |
|---|---|
| Company name and logo | The brand block in the console's HTML file — replace the text logo tile, brand name, and subtitle; drop in an `<img>` for a real logo |
| Colours and theme | CSS variables at the top of the stylesheet (`--accent`, `--bg-*`, etc.) and the dashboard palette constant in the dashboard builder scripts |
| Scenarios and customers | The scenario definitions file and the generated data files — re-run the data generation script after editing |
| Products offered | The product catalog JSON file (8 add-ons with eligibility rules) |
| Policy wordings and playbooks | The Markdown files in the policy wordings and claims playbooks folders — re-run the RAG deployment script after editing |
| Call scripts | The call scripts document in the docs folder |

After any data edit, re-run the pipeline and health check to confirm the demo still behaves correctly.

---

## Bundle Variables Reference

All workspace-specific values are bundle variables in `databricks.yml`. Pass them on the deploy command or set defaults in the file:

| Variable | Description | Default |
|---|---|---|
| `catalog` | Unity Catalog to deploy into | `main` |
| `schema_prefix` | Prefix for created schemas | `cc_` |
| `warehouse_id` | SQL warehouse ID the app queries | *(required)* |
| `vs_endpoint` | Vector Search endpoint name | `callcentre-vs` |
| `fast_model` | Foundation Model endpoint for fast per-utterance agents | `databricks-claude-haiku-4-5` |
| `smart_model` | Foundation Model endpoint for coverage and Q&A | `databricks-claude-sonnet-5` |
| `dash_id` | Lakeview dashboard ID for the console link | *(optional)* |
| `genie_id` | Genie space ID for the architecture deep-link | *(optional)* |
| `app_name` | Databricks App name | `claims-call-centre` |
| `lakebase_host` | Lakebase Postgres host for the optional OLTP layer | *(optional)* |

---

## Known Limitations

The following are documented honestly in the repository and should be understood before presenting:

1. **Not streaming by default.** The main demo path is a sequential Python replay loop, not a live Structured Streaming job. The agentic enrichment is real; the transport is a controlled replay. A genuine Structured Streaming variant exists in the repository (`streaming/`) and has been verified working, but the operator console reads from the batch tables.
2. **p95 latency is 5–7 seconds, not under 2 seconds.** Agents run sequentially. Parallelising them is the primary optimisation and is not implemented. The mean across all utterances (including turns that do no agent work) is lower; the mean across turns that actually produce NBA decisions is the honest figure.
3. **Lakebase is optional.** The console reads from Delta by default. The Lakebase path is proven independently but requires `LAKEBASE_HOST` to be set and the optional deployment script to be run.
4. **Replay, not live audio.** By design. Timestamped transcripts drive the pipeline; TTS audio is optional presentation garnish.
5. **No domain review.** Policy thresholds (adjuster referral threshold, single article limit, storm wind-speed definition) are invented but plausible. Have a UK home-insurance domain expert review before any customer-facing use.
6. **CustomerLake is Phase 2.** The Customer 360 is built from hand-crafted synthetic data with a known customer ID. Agentic Identity Resolution across messy sources is deferred.