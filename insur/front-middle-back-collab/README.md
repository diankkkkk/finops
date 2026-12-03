# Front-Middle-Back Office Collaboration (Insurance)

One business request, four personas, one governed platform: an insurer's asset/liability duration mismatch goes from
detection to an approved, reconciled portfolio change without leaving Databricks.

## Business context

**Who:** life and annuity insurers that manage general-account assets against long-dated policy liabilities, with these teams:
- Actuarial (ALM)
- Portfolio management (front office)
- Investment operations (middle office)
- Finance (back office)

**The pain:** asset/liability management decisions cross four teams that each work in their own tools.
1. The actuary sees liability durations drift away from asset durations in one system.
2. The request to rebalance travels by email and spreadsheet to the portfolio manager.
3. The portfolio manager researches market outlook by hand, then edits the mandate somewhere else.
4. Operations reconciles the Investment Book of Record (IBOR) against the Accounting Book of Record (ABOR) every day, and logs root causes in yet another tool.
5. Finance approves adjustments it can't trace back to the original break.

Every hand-off makes a copy of the data and adds delay, and each team works from its own definition of "duration",
"exposure" or "break".

**What the demo shows:** the same request flowing through four Databricks-native experiences over one Unity Catalog
schema, with role-scoped access and a shared business vocabulary:

| Step | Persona | Experience | Databricks capability |
|---|---|---|---|
| 1 | **Actuary** | Asks "*Do the durations of insurance liabilities match the durations of assets?*" and gets a grounded answer flagging the mismatch, then triggers a rebalance request | Databricks One chat, Genie, Lakeflow Designer |
| 2 | **Portfolio Manager** | Opens the request for a client (e.g. *Alpha Pension Fund*, PF001, 6% expected return), asks the AI companion "*How should I adjust expected return if I increase target duration by 0.5 years?*", and submits the mandate change | Databricks Apps, Foundation Model API (Claude Opus), SQL warehouse |
| 3 | **Operations** | Works the latest day's in-flight breaks (IBOR/ABOR for an asset manager, or source system vs book for life, P&C and reinsurance via *Switch Industry*), uses *Ask Genie* to investigate, records the root cause and sends it for approval | Databricks Apps on Lakebase (Postgres), Genie |
| 4 | **Finance** | Reviews breaks pending approval, approves them, sees the GL impact in *Financial Close* (balance sheet, income statement, PDF export), and reviews trends in *Reconciliation Insights* with an AI chat over the breaks | Databricks Apps on Lakebase, Foundation Model API, AI/BI |

**Note:** the Portfolio Manager's AI companion doesn't use MCP (Tavily web search) at the moment, because of setup issues with the Tavily MCP connection. It calls the `databricks-claude-opus-4-8` Foundation Model endpoint directly, so it answers without live web search and doesn't cite current market reports.

**Concrete outcomes visible in the demo:**
- **One session:** mismatch detected → mandate change submitted → breaks root-caused → adjustments approved, in about 12 minutes ([recording](https://drive.google.com/file/d/1_SekDXjCSJo8XpTVivCVGrkufpsZ1TxE/view)).
- **No copies:** zero data exports or copies between teams. Every persona reads the same `asset_holdings`, `portfolios`, `positions` and liability tables, scoped by role.
- **Real reconciliation volume:** 400 breaks a day across 13 portfolios and 81 securities. On the latest valuation date, 350 breaks are still in flight: 294 `Open`, 37 `PendingApproval`, 19 `Investigating`.
- **Instant hand-off:** each root cause and status change is written to Lakebase as it happens, so Finance sees it at once with no batch hand-off.

**What to measure in a customer POC:**
- cycle time from the ALM finding to an implemented mandate change
- breaks resolved per analyst per day
- % of breaks closed with a categorized root cause
- days to close

## Architecture

```mermaid
flowchart LR
  subgraph UC["Unity Catalog: ${catalog}.${schema}"]
    AH[asset_holdings]:::t
    PF[portfolios]:::t
    POS["positions / transcations"]:::t
    LIA["liability_inforce / liability_cashflow"]:::t
    RB["reconciliation_breaks<br/>(+ _life / _pc / _reinsurance)"]:::t
  end
  subgraph Setup["setup job (serverless)"]
    GEN[generate_reference_data] --> AH & PF & RB
    SIM[Data Simulation notebooks] --> POS & LIA
  end
  DSN["Lakeflow Designer<br/>Aggregate Liability Data"] -- reads --> LIA
  RB -- load --> LB[("Lakebase Postgres<br/>${pg_schema}.reconciliation_breaks*")]
  FM["Foundation Model API<br/>${companion_endpoint}"]

  RA[Role Assignment app] -. links .-> GEN1["Genie spaces / AI/BI dashboards / Databricks One"]
  RA -. links .-> DSN
  RA -. links .-> PR & RC
  PR[Portfolio Requests app] -- "SQL warehouse, on behalf of user" --> PF & POS
  PR -- "AI companion (chat)" --> FM
  RC[Reconciliation app] -- "read / write" --> LB
  RC -- "Insights chat" --> FM
  GEN1 --> UC
  classDef t fill:#eef,stroke:#669
```

| Component | Path | Runs on |
|---|---|---|
| Role Assignment app: persona switcher, role-scoped data access, business ontology, links to that persona's dashboards, Genie spaces and apps | `app-role-assignment/` | Databricks Apps (Flask) |
| Portfolio Requests app: client requests, current mandate and positions, AI companion | `app-portfolio-requests/` | Databricks Apps (Flask), SQL warehouse (on behalf of the user), Foundation Model API |
| Reconciliation app: Operations and Finance views of reconciliation breaks for four industries (*Switch Industry*: asset management, life, P&C, reinsurance), *Financial Close* statements with PDF export, and *Insights* with an AI chat | `app-reconciliation/` | Databricks Apps (Flask), Lakebase, Foundation Model API |
| Synthetic data: security master, mandates and reconciliation breaks per industry (fixed seed); positions and transactions (2025-10-01 → 2026-01-31); 11,429 seriatim policies with 360-month cash-flow projections | `setup/generate_reference_data.py`, `data_related/` | Serverless jobs |
| Genie spaces: *Liabilities Data* and *Investment Data*, with instructions, sample questions and example SQL (liability and asset duration) | `resources/genie_spaces.yml` | Genie |
| AI/BI dashboards: *Middle Office Operations* and *Investment Office Data Hub* | `dashboards/`, `resources/dashboards.yml` | AI/BI dashboards |
| Lakeflow Designer visual data prep *Aggregate Liability Data*: joins product-level inforce totals to liability cash flows | `designer/`, `resources/designer.yml` (source tables hard-coded in the file, see [MANUAL_DEPLOY.md](MANUAL_DEPLOY.md#lakeflow-designer-pipeline)) | Lakeflow Designer, serverless job |
| Bundle: 3 apps (2 created by the bundle, plus Role Assignment, bound to an existing app on `fins`), 2 Genie spaces, 2 dashboards, `setup`, `teardown` and Designer jobs | `databricks.yml`, `resources/` | Databricks Asset Bundles |

The demo has **three apps**. The bundle creates two of them, Portfolio Requests (`ftb-port-request-<target>`) and
Reconciliation (`ftb-reconciliation-<target>`). The third, Role Assignment, is the persona entry point. On `fins` the
bundle binds it to the existing `front-middle-back-collab` app that the FINS Demo Gateway provisioned, and deploys the
Role Assignment code into it. On other targets the bundle creates it as `ftb-role-assignment-<target>`.

All data is synthetic. Client names such as *Alpha Pension Fund* are fictitious.

## Prerequisites

**Workspace features** (built on an AWS e2 demo workspace):
- Unity Catalog, with `CREATE SCHEMA` on the target catalog (default `financial_services`)
- Serverless compute for jobs and notebooks
- Databricks Apps, with user authorization (on-behalf-of-user, `sql` scope) enabled
- A Lakebase database instance; your user needs a Postgres role that can create schemas in the database
- Foundation Model APIs: `databricks-claude-opus-4-8` for the AI companion and `databricks-claude-sonnet-4-6` for response drafting and the Reconciliation *Insights* chat (both configurable)
- A SQL warehouse you can `CAN_USE`
- Genie, AI/BI dashboards and Lakeflow Designer
- Five account-level groups assigned to the workspace (`bu_demo_actuary`, `bu_demo_operations`, `bu_demo_client`,
  `bu_demo_finance`, `bu_demo_private`), with the Role Assignment app's service principal as Group Manager on each.
  See [MANUAL_DEPLOY.md](MANUAL_DEPLOY.md#persona-groups-role-assignment-app)

**Local tools:**

| Tool | Version |
|---|---|
| Databricks CLI | v1.18.0 (the version the bundle was validated with). Needs bundle support for app `config` and `user_api_scopes`. |
| bash, Python 3 | Any recent version (used by `setup/*.sh`) |

**Pinned runtime libraries** (installed by the apps and notebooks themselves):
- Flask 3.0.3
- `databricks-sdk` 0.86.0 (reconciliation), 0.33.0 (role assignment), 0.38.0 (portfolio requests)
- `psycopg[binary,pool]` 3.3.6
- `reportlab` 4.1.0 and `openai` 2.16.0 (reconciliation: Financial Close PDF export and Insights chat)

## Configuration

Set these per target in `databricks.yml` (`targets.<name>.variables`), or at deploy time with `--var name=value` or
`BUNDLE_VAR_<name>=value`.

| Variable | Example (dev) | Purpose |
|---|---|---|
| `catalog` | `financial_services` | Existing catalog; setup creates the schema inside it |
| `schema` | `ftb_collab_dev` (default `ftb_collab_${bundle.target}`) | Per-target schema created by setup and dropped by teardown |
| `warehouse_id` | `<16-hex warehouse id>` | Warehouse the Portfolio Requests app, Genie spaces and dashboards query |
| `lakebase_instance` / `lakebase_database` | `databricks-demos-shared` / `databricks_postgres` | Lakebase instance and database |
| `pg_schema` | `ftb_collab_dev` | Per-target Postgres schema |
| `companion_endpoint` | `databricks-claude-opus-4-8` | Foundation model chat endpoint behind the AI companion |
| `llm_endpoint` | `databricks-claude-sonnet-4-6` | Model that drafts portfolio modification responses and answers the Reconciliation *Insights* chat |
| `liability_pipeline_url` | default: the deployed `designer/aggregate_liability_data.designer.ipynb` | Link to the Lakeflow Designer pipeline (`none` hides it) |
| `actuary_group_id`, `operations_group_id`, `client_group_id`, `finance_group_id`, `private_group_id` | `"79337063908087"` | Account group IDs of the `bu_demo_*` groups the Role Assignment app manages (required, account-specific) |

The Genie space and dashboard links are wired to the bundle's own resources, so they need no variables. Optional links
default to `none` and are hidden in the apps. Don't set them to `""`: Databricks Apps rejects empty environment variable values.

## Install and deploy

1. **Clone and authenticate**
   ```bash
   git clone https://github.com/databricks-field-eng/front-middle-back-collab.git
   cd front-middle-back-collab
   databricks auth login -p <profile>        # the workspace you'll deploy to
   ```
2. **Create the shared prerequisites.** Set up the catalog, SQL warehouse, Lakebase instance and
   `bu_demo_*` groups listed above. See [MANUAL_DEPLOY.md](MANUAL_DEPLOY.md) for click paths.
3. **Set the variables** for your target in `databricks.yml`, at least `warehouse_id` and the five group IDs.
   **If your catalog or schema isn't `insur.front_middle_back_collab`, also change the table names in the Designer file**:
   they're hard-coded, not read from the variables. See [.demo-guild/SETUP.md](.demo-guild/SETUP.md#2-create-shared-prerequisites) for the command.
   Then check the config:
   ```bash
   databricks bundle validate -t dev -p <profile>
   ```
4. **Build from zero.** This deploys the bundle (apps, Genie spaces, dashboards, jobs), runs the `setup` job, and starts the three apps:
   ```bash
   setup/setup.sh dev -p <profile>
   ```
   The `setup` job:
   - creates the schema
   - generates the reference data and the reconciliation breaks for each industry
   - simulates positions, transactions and liabilities, and adds PK/FK constraints
   - loads the four break tables into Lakebase and grants the Reconciliation app access

   It's safe to re-run.
5. **Verify.** Run `databricks bundle summary -t dev -p <profile>` to get the app URLs. Then:
   - Open *Role Assignment*, pick **Actuarial**, and check that role-scoped tables appear.
   - Open *Reconciliation* and check that the latest date (2025-09-01) shows open breaks, then switch industry and open *Financial Close*.
   - Open the Genie spaces and dashboards from `databricks bundle summary` and check that they return data.
   - Open *Portfolio Requests*, load *Alpha Pension Fund*, and send the AI companion a question.
6. **Optional: run the Lakeflow Designer pipeline and create the Databricks One chat agent.** Run the Designer job once with
   `databricks bundle run -t <target> liability_data_aggregation`. The Agent Bricks agent is created by hand. See [MANUAL_DEPLOY.md](MANUAL_DEPLOY.md).
7. **Tear down** when you're done. This deletes both schemas, and then the apps, Genie spaces, dashboards and jobs:
   ```bash
   setup/teardown.sh dev -p <profile>
   ```
   On `fins`, the bound `front-middle-back-collab` app counts as a bundle app, so tearing down deletes it too. To keep it,
   unbind it first: `databricks bundle deployment unbind role_assignment -t fins -p <profile>`.

## Running the demo

The full click path and talk track is in [enablement/DEMO_SCRIPT.md](enablement/DEMO_SCRIPT.md).

| Asset | Link |
|---|---|
| Demo script (in repo) | [enablement/DEMO_SCRIPT.md](enablement/DEMO_SCRIPT.md) |
| Demo script (Google Doc) | [Front Office - Back Office Insurance Demo Script](https://docs.google.com/document/d/1nagkYusbwkYDUqwEn72q90VpUBbQcOZBKDNM3LqSUrU/edit?tab=t.0) |
| Pitch deck | [Insurance Reference Architectures](https://docs.google.com/presentation/d/1nv5Rrrcpc-qoSl8vEk_6JvpXt9uaHkNx) (the demo setup is on slide 7) |
| Demo video | [Demo recording (12 min)](https://drive.google.com/file/d/1_SekDXjCSJo8XpTVivCVGrkufpsZ1TxE/view) |
| Blog | [How FSIs eliminate silos between clients, operations, and finance](https://www.databricks.com/blog/how-fsis-eliminate-silos-between-clients-operations-and-finance) |

## Ownership

- **Owner:** Shirly Wang (shirly.wang@databricks.com)
- **Demo script:** Anindita Mahapatra
- **Issues:** open a GitHub issue in this repo

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
