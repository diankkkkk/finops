# SherlockAML — Agentic AML Investigation Platform: Setup Guide

## Overview

SherlockAML is a complete, partner-deployable reference solution for Anti-Money Laundering (AML) investigation, built on the Databricks Data Intelligence Platform. It collapses ten siloed compliance systems into a single governed lakehouse and deploys a multi-agent AI system to automate data gathering, pattern analysis, and SAR narrative drafting — reducing end-to-end case processing from 3–6 hours to approximately 10–20 minutes.

The solution ships as two Databricks Asset Bundles:

| Bundle | Purpose |
|---|---|
| **Data bundle** (`fins-aml-data-bundle`) | Generates synthetic AML data, provisions the Lakeview executive dashboard, and creates the full agent graph (Knowledge Assistants, Genie Spaces, Supervisor Agent, optional MCP) |
| **App bundle** (`fins-aml-app-bundle`) | Deploys the SherlockAML investigation app (FastAPI backend + React frontend) as a Databricks App |

**Deploy order: data bundle first, then app bundle.** The app depends on tables, volumes, a dashboard, and a Supervisor Agent endpoint that the data bundle creates.

---

## Architecture

```
User → React SPA → FastAPI (Databricks App)
         ↓
   Supervisor Agent (Agent Bricks)
         ├── Knowledge Assistant: Case Details (EDD memos, SAR narratives, case notes, correspondence)
         ├── Knowledge Assistant: Policies & Regulations
         ├── Knowledge Assistant: Adverse Media
         ├── Genie Space: Case360 Executive View (cases, customers, SAR filings, audit log)
         ├── Genie Space: Alert360 Executive View (alerts, accounts, customers, transactions, watchlist)
         └── (Optional) You.com MCP — external web search
         ↓
   Unity Catalog ({catalog}.{schema}.*)
   + Unity Catalog Volumes (knowledge_base/)
   + Vector Search (graph node embeddings for Graph Explorer semantic search)
   + (Optional) Lakebase Postgres (sub-10ms graph reads)
```

The app exposes three surfaces:
- **Executive Overview** — embedded Lakeview dashboard + KPI cards
- **Alert Investigation** — per-alert investigation workspace with AI chat (Supervisor Agent), transaction timeline, and SAR generation
- **Graph Explorer** — interactive customer relationship graph with semantic search (Vector Search + Foundation Model)

---

## Prerequisites

### Tooling (local machine)

- **Databricks CLI v0.299.1 or newer**
  ```bash
  brew upgrade databricks
  # or follow https://docs.databricks.com/en/dev-tools/cli/install.html
  ```
- **Configured CLI profile** pointing at your target workspace:
  ```bash
  databricks auth login \
    --host https://<your-workspace>.cloud.databricks.com \
    --profile <your-profile>
  ```
- **Python 3.11+** (for local `deploy.sh` variable resolution)
- **PyYAML** (used by the app bundle's deploy script):
  ```bash
  pip install pyyaml
  ```

### Workspace features (confirm with your workspace admin)

| Feature | How to verify |
|---|---|
| Unity Catalog | `databricks catalogs list --profile <your-profile>` returns results |
| Serverless compute for Jobs | Visible in workspace settings; data bundle uses serverless exclusively |
| Agent Bricks (Knowledge Assistants, Supervisor Agents) | "Agents" visible in left nav |
| Genie Spaces | "Genie" visible in left nav |
| Vector Search | Required for Graph Explorer semantic search; KAs provision their own VS endpoints automatically |
| Databricks Apps | Required for the app bundle |
| *(Optional)* Lakebase | `databricks postgres list-projects --profile <your-profile>` returns (even if empty) |

### Workspace permissions (for the deploying user)

- `CAN_USE` on a SQL warehouse
- `CAN_MANAGE` (or ownership) on the catalog and schema you will create — the app bundle's deploy script grants the app's service principal read access automatically, which requires this
- Permission to create Knowledge Assistants, Genie Spaces, Supervisor Agents, and Databricks Apps

### Optional: You.com API key

For web-search capability as a 6th sub-agent, obtain an API key from [you.com/developer](https://you.com/developer). Without it, the Supervisor Agent deploys with 5 sub-agents (3 KAs + 2 Genies) and all other features work normally.

---

## Step 1 — Configure the Data Bundle Target

The data bundle has no persistent target block to edit; all configuration is passed as `--var` flags at deploy time. Gather these values:

| Value | How to find it |
|---|---|
| `<your-profile>` | Your `~/.databrickscfg` profile name |
| `<your-catalog>` | The Unity Catalog name to create (e.g., a catalog you own) |
| `<your-schema>` | The schema name to create inside that catalog |
| `<your-warehouse-id>` | `databricks warehouses list --profile <your-profile>` |

---

## Step 2 — Deploy and Run the Data Bundle

### 2a. (Optional) Create the You.com secret

If you want web-search capability, create the secret before deploying:

```bash
databricks secrets create-scope youcom --profile <your-profile>
databricks secrets put-secret youcom api_key --profile <your-profile>
# Paste your You.com API key when prompted
```

### 2b. Deploy the data bundle

The data bundle's deploy script renders the executive dashboard template for your catalog/schema (required before `bundle deploy` — the processed dashboard file is gitignored and must exist before the bundle is uploaded), then runs `databricks bundle deploy`.

```bash
cd fins-aml-data-bundle

# Without You.com MCP:
./deploy.sh <your-profile> <your-catalog> <your-schema> <your-warehouse-id> false

# With You.com MCP (if you created the secret above):
YOUCOM_SECRET_SCOPE=youcom YOUCOM_SECRET_KEY=api_key \
  ./deploy.sh <your-profile> <your-catalog> <your-schema> <your-warehouse-id> false
```

### 2c. Run the data generation pipeline

```bash
databricks bundle run aml_data_generation_pipeline \
  --profile <your-profile> \
  --var catalog=<your-catalog> \
  --var schema=<your-schema> \
  --var warehouse_id=<your-warehouse-id> \
  --var force_rebuild=false
```

The pipeline runs six tasks in sequence:

| Task | What it does | Approx. time |
|---|---|---|
| `process_dashboard_template` | Renders the Lakeview dashboard JSON for your catalog/schema | ~1 min |
| `generate_base_data` | Creates all core AML tables (customers, accounts, transactions, alerts, cases, SAR filings, etc.) | ~15–30 min |
| `watchlist_screening` | Runs watchlist/sanctions screening logic against the generated customers | ~10 min |
| `graph_model` | Builds `graph_nodes` and `graph_edges` tables for the Graph Explorer | ~10 min |
| `knowledge_base` | Uses LLMs to generate synthetic SAR narratives, EDD memos, adverse media reports, case notes, and policy documents into a Unity Catalog Volume | ~30–60 min |
| `provision_agents` | Creates 3 Knowledge Assistants (with Vector Search indexing), 2 Genie Spaces, and the Supervisor Agent; optionally adds the You.com MCP | ~30–60 min |

A parallel task `provision_graph_index` (depends on `graph_model`) creates the Vector Search endpoint and Delta Sync index over graph nodes for the Graph Explorer's semantic search feature.

**Total expected runtime: 60–120 minutes.** The knowledge base generation (LLM calls) and Knowledge Assistant indexing are the longest steps.

### What the pipeline creates

**Tables** under `{catalog}.{schema}`:
- `customers`, `accounts`, `transactions`, `alerts`, `cases`, `sar_filings`, `case_audit_log`, `watchlist`, `graph_nodes`, `graph_edges`, `graph_features`

**Unity Catalog Volume** at `/Volumes/{catalog}/{schema}/knowledge_base/`:
- `sar_narratives/` — synthetic SAR narrative documents
- `edd_memos/` — Enhanced Due Diligence memos
- `adverse_media/` — adverse media screening reports
- `case_notes/` — case investigation notes
- `correspondence/` — customer correspondence logs
- `policies_and_regulations/` — AML policy documents

**Agent graph:**
- Knowledge Assistant: Case Details (indexes EDD memos, SAR narratives, case notes, correspondence)
- Knowledge Assistant: Policies & Regulations (indexes policy documents)
- Knowledge Assistant: Adverse Media (indexes adverse media reports)
- Genie Space: Case360 Executive View (cases, customers, SAR filings, audit log)
- Genie Space: Alert360 Executive View (alerts, accounts, customers, transactions, watchlist)
- Supervisor Agent: wires all sub-agents together
- *(Optional)* You.com MCP connection (if secret was provided)

**Vector Search:**
- Endpoint: `fins-aml-vs-endpoint`
- Index: `{catalog}.{schema}.graph_node_embeddings_index` (Delta Sync over `graph_node_embeddings` source table)

**Lakeview Dashboard:** "AML Executive Dashboard" registered in the workspace

---

## Step 3 — Retrieve Outputs from the Data Bundle

After the pipeline completes, retrieve two values needed for the app bundle.

### 3a. Supervisor Agent endpoint name and URL

```bash
databricks api get "/api/2.0/tiles?tile_type=MAS" --profile <your-profile> \
  | python3 -c "
import json, sys
tiles = json.load(sys.stdin).get('tiles', [])
for t in tiles:
    if t.get('name') == 'FIN-AML-mas':
        print('endpoint_name:', t['serving_endpoint_name'])
        break
"
```

The endpoint URL follows the pattern:
```
https://<your-workspace>.cloud.databricks.com/serving-endpoints/<endpoint-name>/invocations
```

### 3b. Dashboard ID

```bash
databricks api get "/api/2.0/lakeview/dashboards" --profile <your-profile> \
  | python3 -c "
import json, sys
for d in json.load(sys.stdin).get('dashboards', []):
    if d.get('display_name') == 'AML Executive Dashboard':
        print('dashboard_id:', d['dashboard_id'])
        break
"
```

---

## Step 4 — Configure the App Bundle Target

Open `fins-aml-app-bundle/databricks.yml`. Add a target block under `targets:` (or create a gitignored `fins-aml-app-bundle/databricks.local.yml` — it is picked up automatically via the `include: ["*.local.yml"]` glob):

```yaml
targets:
  my-workspace:
    mode: development
    default: true
    workspace:
      host: https://<your-workspace>.cloud.databricks.com
    variables:
      databricks_hostname: "<your-workspace>.cloud.databricks.com"
      workspace_id: "<numeric-workspace-id>"          # from the URL ?o= parameter
      warehouse_id: "<your-warehouse-id>"
      catalog: "<your-catalog>"
      schema: "<your-schema>"
      mas_endpoint_url: "https://<your-workspace>.cloud.databricks.com/serving-endpoints/<mas-endpoint-name>/invocations"
      mas_endpoint_name: "<mas-endpoint-name>"        # from Step 3a
      dashboard_id: "<dashboard-id>"                  # from Step 3b
```

**Variables with defaults** (`catalog` defaults to `fins_aml`, `schema` to `data_generation`, `mas_endpoint_url`/`dashboard_id` default to `""`) can be omitted if the defaults match your deployment.

**What happens if optional variables are empty:**

| Variable | Feature affected | Degraded behavior |
|---|---|---|
| `mas_endpoint_url` | AI Investigation Chat, SAR Narrative Generation | Chat returns an error; SAR generation falls back to a template narrative |
| `dashboard_id` | Executive Overview embedded dashboard | Executive tab shows a loading state; Alert Investigation works normally |

---

## Step 5 — Deploy the App Bundle

```bash
cd fins-aml-app-bundle
./deploy.sh my-workspace <your-profile>
```

The deploy script performs these steps automatically:

1. **Validates** the bundle configuration (`databricks bundle validate`)
2. **Deploys the bundle** (`databricks bundle deploy`) — uploads app code to the workspace and binds the app's SQL warehouse and Supervisor Agent serving endpoint resources (so `DATABRICKS_WAREHOUSE_ID` resolves and the app's service principal gets `CAN_QUERY` on the endpoint)
3. **Resolves `app.yaml` variables** — `databricks bundle deploy` does not substitute `${var.xxx}` references in `app.yaml`; the script resolves them from your target block and uploads the resolved file
4. **Starts the app** — newly created Databricks Apps come up `STOPPED`; the script starts the app and waits for it to be `RUNNING` before proceeding
5. **Deploys the app code** (`databricks apps deploy`)
6. **Grants the app's service principal read access** — `USE_CATALOG` on the catalog, `USE_SCHEMA` / `SELECT` / `READ_VOLUME` on the schema (requires the deploying user to own or hold `CAN_MANAGE` on the catalog/schema)

The app URL is printed at the end of the deploy.

### One remaining manual step: dashboard sharing

For the embedded executive dashboard to work, share the published Lakeview dashboard with the app's service principal:

1. In the workspace UI, open the "AML Executive Dashboard"
2. Click **Share** → find the app's service principal (visible under **Apps → fins-aml-platform → Service Principal**)
3. Grant **CAN RUN**

The app's service principal already has `CAN_USE` on the SQL warehouse (from the resource binding in step 5), so the dashboard's queries will execute correctly.

---

## Step 6 — Verify the Deployment

Open the app URL printed by `deploy.sh`. Sign in with your Databricks identity.

| Surface | What to check |
|---|---|
| **Executive Overview** | KPI cards load with real data; embedded dashboard renders |
| **Alert Investigation** | Alert queue populates; clicking an alert loads transaction timeline and customer details; AI chat responds |
| **Graph Explorer** | Customer graph renders for a selected alert; semantic search returns results |

**Health check endpoint:**
```bash
curl https://<app-url>/health
# Expected: {"status": "healthy", "service": "FINS AML Platform"}
```

---

## Synthetic Data Generation Details

All AML data is **fully synthetic** — no real customer or transaction data is used. The data bundle's notebooks generate:

- **Notebook 1 (Base Data):** Customers (individuals and businesses), accounts, transactions, alerts across 9 AML detection scenarios (structuring, rapid fund movement, PEP/sanctions, high-risk geography, dormant account reactivation, round dollar pattern, third-party deposits, related account movement, beneficiary mismatch), cases, SAR filings, and a case audit log. Uses Python with randomized but realistic distributions.

- **Notebook 2 (Watchlist Screening):** Runs synthetic watchlist/sanctions screening against the generated customer population, producing watchlist match records.

- **Notebook 3 (Graph Model):** Derives `graph_nodes` and `graph_edges` tables from the base data, representing customers, accounts, transactions, alerts, counterparties, and watchlist matches as a property graph.

- **Notebook 4 (Knowledge Base):** Uses LLMs (via Databricks AI Gateway) to generate realistic unstructured documents — SAR narratives, EDD memos, adverse media reports, case notes, and correspondence — and writes them to a Unity Catalog Volume. Checks for existing files before regenerating (smart caching).

**To regenerate data from scratch**, set `force_rebuild=true` when running the pipeline:
```bash
databricks bundle run aml_data_generation_pipeline \
  --profile <your-profile> \
  --var catalog=<your-catalog> \
  --var schema=<your-schema> \
  --var warehouse_id=<your-warehouse-id> \
  --var force_rebuild=true
```

**To regenerate only the knowledge base documents**, delete the files in the volume first:
```bash
databricks fs rm -r dbfs:/Volumes/<your-catalog>/<your-schema>/knowledge_base/ --profile <your-profile>
# Then re-run the pipeline with force_rebuild=false
```

---

## Optional: Lakebase Postgres Graph Backend

For graph-heavy use cases, the app can read `graph_nodes` / `graph_edges` from a Lakebase Postgres instance instead of the SQL warehouse. Postgres queries return in single-digit milliseconds vs. 500ms–2s for warehouse queries. The app falls back to the SQL warehouse automatically if Lakebase is unreachable.

### Provision Lakebase

```bash
PROFILE=<your-profile>
PROJECT=fins-aml-graph          # illustrative example name
DATABASE=fins_aml_graph         # illustrative example database name

# 1. Create the Lakebase project
databricks postgres create-project $PROJECT \
  --json '{"spec": {"display_name": "FINS AML Graph"}}' \
  --profile $PROFILE

# 2. Wait for the endpoint to become ACTIVE (1-2 minutes)
# Check status with:
databricks postgres list-endpoints projects/$PROJECT/branches/production \
  --profile $PROFILE -o json

# 3. Capture the host
HOST=$(databricks postgres list-endpoints projects/$PROJECT/branches/production \
  --profile $PROFILE -o json \
  | python3 -c "import json,sys; print(json.load(sys.stdin)[0]['status']['hosts']['host'])")

# 4. Generate a credential token
TOKEN=$(databricks postgres generate-database-credential \
  projects/$PROJECT/branches/production/endpoints/primary \
  --profile $PROFILE -o json \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['token'])")

EMAIL=$(databricks current-user me --profile $PROFILE -o json \
  | python3 -c "import json,sys; print(json.load(sys.stdin)['userName'])")

# 5. Create the graph schema
PGPASSWORD="$TOKEN" psql "host=$HOST port=5432 dbname=postgres user=$EMAIL sslmode=require" \
  -c "CREATE DATABASE $DATABASE;"

PGPASSWORD="$TOKEN" psql "host=$HOST port=5432 dbname=$DATABASE user=$EMAIL sslmode=require" <<'SQL'
CREATE TABLE graph_nodes (
    node_id        BIGINT NOT NULL,
    node_type      TEXT   NOT NULL,
    node_label     TEXT,
    risk_score     BIGINT,
    risk_category  TEXT,
    properties     JSONB,
    PRIMARY KEY (node_id, node_type)
);
CREATE TABLE graph_edges (
    edge_id           BIGINT PRIMARY KEY,
    source_node_id    BIGINT NOT NULL,
    source_node_type  TEXT,
    target_node_id    BIGINT NOT NULL,
    target_node_type  TEXT,
    edge_type         TEXT,
    weight            DOUBLE PRECISION,
    properties        JSONB
);
CREATE INDEX idx_edges_source ON graph_edges (source_node_id, source_node_type);
CREATE INDEX idx_edges_target ON graph_edges (target_node_id, target_node_type);
CREATE INDEX idx_edges_type   ON graph_edges (edge_type);
CREATE INDEX idx_nodes_type   ON graph_nodes (node_type);

GRANT USAGE  ON SCHEMA public TO PUBLIC;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO PUBLIC;
SQL

# 6. Grant the app's service principal access
# Get the SP client ID from: databricks apps get fins-aml-platform --profile $PROFILE
databricks postgres create-role projects/$PROJECT/branches/production \
  --json '{"spec":{"postgres_role":"<app-sp-client-id>","auth_method":"LAKEBASE_OAUTH_V1","identity_type":"SERVICE_PRINCIPAL"}}' \
  --profile $PROFILE
```

Load graph data from the Unity Catalog `graph_nodes` / `graph_edges` tables into Lakebase (one-shot copy or via a UC → Lakebase synced table).

### Enable in the app

Add these variables to your target in `fins-aml-app-bundle/databricks.yml` and redeploy:

```yaml
use_lakebase: "true"
lakebase_host: "<host-from-step-3-above>"
lakebase_database: "<your-database-name>"
lakebase_endpoint_path: "projects/<project-id>/branches/production/endpoints/primary"
```

```bash
cd fins-aml-app-bundle
./deploy.sh my-workspace <your-profile>
```

---

## Teardown

To remove all demo resources:

```bash
cd setup
./teardown.sh <your-profile> <your-catalog> <your-schema> <your-warehouse-id>
```

The teardown script runs in dependency order:

1. **`teardown.py --apply`** — removes the Supervisor Agent, Knowledge Assistants, Genie Spaces, MCP connection, Vector Search index and endpoint, and drops the UC schema (`DROP SCHEMA ... CASCADE`, which removes all tables, views, and volumes)
2. **`databricks bundle destroy`** on the app bundle — removes the Databricks App
3. **`databricks bundle destroy`** on the data bundle — removes the Job and Dashboard

**Dry-run first** (safe to run against the live workspace — only lists what would be removed):
```bash
python3 fins-aml-data-bundle/teardown.py \
  --profile <your-profile> \
  --catalog <your-catalog> \
  --schema <your-schema> \
  --warehouse-id <your-warehouse-id>
# No --apply = dry-run only
```

Partial teardown flags: `--keep-data`, `--keep-agents`, `--keep-vector-search`.

> ⚠️ **Always verify against a throwaway catalog/schema before running teardown against a live demo.** `DROP SCHEMA ... CASCADE` is irreversible.

---

## One-Command Setup (from scratch)

```bash
./setup/setup.sh <profile> <catalog> <schema> <warehouse_id> [app_target]
```

This script deploys the data bundle, runs the generation pipeline, and deploys the app bundle end-to-end. All steps are idempotent and safe to re-run.

---

## Customization

| What to change | Where |
|---|---|
| **Swap synthetic data for real data** | Replace the data generation notebooks with your own data sources; keep the table schemas the same |
| **Adjust agent instructions or knowledge sources** | Edit the JSON specs under `fins-aml-data-bundle/agents/` before running `bundle deploy` |
| **Add or remove sub-agents** | Edit `fins-aml-data-bundle/agents/mas.json` (the Supervisor Agent spec) |
| **Use Neo4j as the graph backend** | See `legacy/neo4j-integration/` for a reference implementation; instructions in that directory's README |
| **Restyle the frontend** | The React app is a single HTML file with inline-styled components — edit colors and typography directly |
| **Enable debug API endpoints** | Set `DEBUG_MODE=true` in the app environment (exposes schema introspection endpoints; do not use in production) |

---

## Troubleshooting

| Symptom | Likely cause | Resolution |
|---|---|---|
| Pipeline fails at `knowledge_base` task | LLM quota or timeout | Re-run with `force_rebuild=false`; existing files are skipped |
| Pipeline fails at `provision_agents` | KA indexing timeout (>60 min) | Re-run `provision_agents.py` standalone (see data bundle README) |
| App shows demo/fallback data | App SP lacks read access to catalog/schema | Re-run `deploy.sh` (step 5 grants access); or grant manually |
| Executive dashboard shows loading state | Dashboard not shared with app SP | Share the dashboard with the app's service principal (CAN RUN) |
| Graph Explorer search returns 500 | Vector Search index not ready | Check `provision_graph_index` task logs; re-run if needed |
| `databricks bundle deploy` fails with "warehouse not found" | Wrong warehouse ID | `databricks warehouses list --profile <your-profile>` |
| App chat returns "Agent service error" | `mas_endpoint_url` not set or SP lacks `CAN_QUERY` | Verify endpoint name/URL in `databricks.yml`; check resource binding |

---

## Support and Contributing

- **Issues / bugs:** Open a GitHub issue on this repository
- **Contributing:** See `CONTRIBUTING.md` — Databricks employees only per field engineering policy
- **Security disclosures:** See `SECURITY.md`
- **License:** Databricks License — see `LICENSE.md`