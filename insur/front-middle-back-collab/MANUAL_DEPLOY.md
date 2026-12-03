# Manual deployment steps

Everything deployable lives in the Asset Bundle (`databricks.yml` + `resources/`):

| Component | Bundle resource |
|---|---|
| Portfolio Requests app (`app-portfolio-requests/`) | `resources.apps.portfolio_requests` |
| Reconciliation app (`app-reconciliation/`) | `resources.apps.reconciliation` |
| Role Assignment app (`app-role-assignment/`) | `resources.apps.role_assignment` (on `fins`: bound to the existing `front-middle-back-collab` app) |
| Build-from-zero setup: UC schema, generated synthetic data, Lakebase load | `resources.jobs.setup` (`setup/create_uc_objects.py`, `setup/generate_reference_data.py`, `data_related/`) |
| Teardown of everything setup created | `resources.jobs.teardown` (`setup/teardown.py`) |
| Genie spaces *Liabilities Data* and *Investment Data* | `resources.genie_spaces.liabilities_data`, `resources.genie_spaces.investment_data` (`resources/genie_spaces.yml`) |
| AI/BI dashboards *Middle Office Operations* and *Investment Office Data Hub* | `resources.dashboards.middle_office_operations`, `resources.dashboards.investment_office_data_hub` (`dashboards/*.lvdash.json`) |
| Lakeflow Designer *Aggregate Liability Data* | `resources.jobs.liability_data_aggregation` (`resources/designer.yml`, `designer/aggregate_liability_data.designer.ipynb`) |

The items below can't be deployed by a bundle, or are shared workspace objects the bundle only references.
Create them once per workspace and wire their names/IDs into the target's `variables:` in `databricks.yml`.

## Apps

The demo has **three apps**. The bundle creates two of them, Portfolio Requests (`ftb-port-request-<target>`) and
Reconciliation (`ftb-reconciliation-<target>`). The third, Role Assignment, is the persona entry point. On `fins` the
bundle binds it to the existing `front-middle-back-collab` app that the FINS Demo Gateway provisioned, and deploys the
Role Assignment code into it. On other targets the bundle creates it as `ftb-role-assignment-<target>`.

The binding is set up once per workspace. The target overrides the app name to `front-middle-back-collab`
(`targets.fins.resources.apps.role_assignment.name` in `databricks.yml`), and the binding is recorded in the bundle state:

```bash
databricks bundle deployment bind role_assignment front-middle-back-collab -t fins -p <profile> --auto-approve
databricks bundle deploy -t fins -p <profile>
```

Binding needs `CAN_MANAGE` on the existing app (workspace admins have it). The first deploy replaces the app's
description and configuration with the bundle's. Once bound, the app is managed like the other two, so `bundle destroy`
deletes it. Unbind it first to keep it: `databricks bundle deployment unbind role_assignment -t fins -p <profile>`.

## Setup and teardown

Both are idempotent and scoped to one bundle target.

```bash
setup/setup.sh dev -p <profile>        # bundle deploy (apps, Genie spaces, dashboards, jobs) → setup job → start the 3 apps
setup/teardown.sh dev -p <profile>     # teardown job → bundle destroy
```

Setup creates, per target:
- UC schema `${var.catalog}.ftb_collab_<target>`
- the demo tables, all generated in code with a fixed seed (no files or volumes). `setup/generate_reference_data.py` writes
  the security master, portfolio mandates and one reconciliation-breaks table per industry; `data_related/` notebooks
  derive positions, transactions and liabilities from them
- Postgres schema `ftb_collab_<target>` on the Lakebase instance, loaded from the four UC break tables (the Reconciliation
  app is granted access):

  | Table | *Switch Industry* option | Reconciliation types (`FieldName`) |
  |---|---|---|
  | `reconciliation_breaks` | Asset Management | `Quantity`, `Price`, `DailyPNL`, `AccruedIncome` |
  | `reconciliation_breaks_life` | Life Insurance | `ReserveValuation`, `PremiumReconciliation`, `InvestmentValuation`, `ReinsuranceRecoverable`, `AccruedIncome` |
  | `reconciliation_breaks_pc` | P&C Insurance | `LossReserve`, `PremiumEarned`, `CededReinsurance`, `InvestmentValuation`, `SalvageSubrogation`, `AccruedIncome` |
  | `reconciliation_breaks_reinsurance` | Reinsurance | `AssumedPremium`, `RetrocessionRecoverable`, `IBNRReserve`, `FundsHeld`, `InvestmentValuation`, `AccruedIncome` |

  Field names and root causes match what the app maps to GL accounts (`FIELD_GL_MAP` in `app-reconciliation/app.py`) and
  offers in its root-cause picker. The life, P&C and reinsurance breaks are synthetic: the original demo's tables weren't
  checked in, so `PortfolioID` holds a line of business or treaty line and `AssetID` a policy, claim or treaty reference.

Teardown deletes those objects. `bundle destroy` then removes the apps (including a bound Role Assignment app, see [Apps](#apps)), Genie spaces, dashboards and jobs.
Teardown refuses to drop the shared `front-to-back-office-collaboration` UC schema or the `public` Postgres schema.

## Shared prerequisites (referenced, not owned, by the bundle)

| Object | Variable | Notes |
|---|---|---|
| UC catalog | `catalog` | Must exist; setup creates its schema inside it. Never dropped. |
| SQL warehouse | `warehouse_id` | Used by the Portfolio Requests app (on-behalf-of-user, `sql` scope), the Genie spaces and the dashboards. |
| Lakebase instance + database | `lakebase_instance`, `lakebase_database` | Shared or dedicated instance (the `fins` target uses its own, `ftb-collab-lakebase`). Setup and teardown only touch the per-target Postgres schema. |

## Persona groups (Role Assignment app)

The Role Assignment app moves the signed-in user between five groups. Bundles can't create groups or grant group roles,
so provision them once per workspace before deploying:

| Group (exact name) | Team in the app | Variable |
|---|---|---|
| `bu_demo_actuary` | Actuarial | `actuary_group_id` |
| `bu_demo_operations` | Operations | `operations_group_id` |
| `bu_demo_client` | Portfolio Management | `client_group_id` |
| `bu_demo_finance` | Investment Office (Finance) | `finance_group_id` |
| `bu_demo_private` | Private-asset access (Portfolio Management only, when the user opts in) | `private_group_id` |

1. **Create them as account-level groups and assign them to the workspace.** Workspace-local groups don't work: the app
   changes membership through the account SCIM API (`/api/2.0/account/scim/v2/Groups/<id>`, proxied by the workspace host).
2. **Make the Role Assignment app's service principal a Group Manager on each group.** The app calls SCIM as its own
   service principal, not as the user. Deploy the bundle once to create the app, then get the client ID with
   `databricks apps get <role-assignment-app-name> -p <profile>` (`service_principal_client_id`) and add it under
   each group's *Permissions* → *Group manager* in the account console.
3. **Set the group IDs on the target** in `databricks.yml` (quote them, they're numeric strings), then redeploy:
   ```bash
   databricks groups list --filter 'displayName sw "bu_demo"' -p <profile>   # id + displayName
   ```

The IDs are account-specific, so every target in a new workspace needs its own values. All five are required.

The groups drive membership only. The per-team table access the app shows (e.g. "no access to private holding details",
"insurance portfolio data only") is descriptive: setup doesn't create grants, row filters or column masks for these groups.
To enforce it, add UC grants per group and row filters / column masks that check `is_account_group_member('bu_demo_private')`
(on `asset_holdings`) and the team groups (on `portfolios`).

## Genie spaces and dashboards

Both are bundle resources, so they're created and updated by `bundle deploy` and removed by `bundle destroy`. Their tables
follow the target: the Genie spaces' `serialized_space` uses `${var.catalog}.${var.schema}`, and the dashboards' queries
use unqualified table names with `dataset_catalog` / `dataset_schema` set to the same values. The apps' links and
*Ask Genie* buttons point at these resources directly.

To change a Genie space, edit `resources/genie_spaces.yml` (keep each list sorted by `id` / `identifier`). To change a
dashboard, edit it in the UI and pull the definition back into the repo:
`databricks bundle generate dashboard --resource <key> -t <target>` (add `--watch` to keep syncing while you edit).

## Lakeflow Designer pipeline

`designer/aggregate_liability_data.designer.ipynb` is the *Aggregate Liability Data* visual data prep exported from the
Designer canvas. A bundle deploys it as a workspace file (object type `DESIGNER_FILE`, which keeps the `.designer.ipynb`
suffix) and runs it as a job `notebook_task`, which the Jobs UI shows as a *Visual data prep* task.

- **Flow:** sources `liability_cashflow` and `liability_inforce` → aggregate inforce by product and valuation date →
  join to the cash flows → round reserves → select columns (`agg_liabilities`). There's no Output operator, so a run
  computes the result without writing a table. Add one on the canvas (and re-export) to persist it.
- **Hard-coded source tables:** every target deploys the file and its job, and the Role Assignment app links to it
  (`liability_pipeline_url` defaults to the deployed file). But the two source tables are written into the file as
  `insur.front_middle_back_collab.*`; they don't follow the `catalog` / `schema` variables. For any other catalog or
  schema, replace the four references (each source's `tableName` appears in its YAML header and its generated `config`):
  ```bash
  sed -i '' 's/insur\.front_middle_back_collab\./<catalog>.<schema>./g' designer/aggregate_liability_data.designer.ipynb
  ```
  Nothing catches a mismatch: `bundle validate` and `deploy` succeed, and the job or canvas reads the wrong schema (or
  fails if it doesn't exist). The alternative is to rebuild the sources in the Designer UI with `catalog` / `schema`
  parameters (`:catalog || '.' || :schema || '.liability_cashflow'`), re-export, and pass them from the job's
  `parameters`. Hand-editing `:catalog` markers into the file doesn't work: job parameters don't bind to them.
- Designer locks operator code that's changed outside the canvas until someone clicks *Regenerate code*.

## Components that can't be DAB-deployed

| Component | Variable | How to create |
|---|---|---|
| *Asset Liabilities Management Q&A* (Agent Bricks agent in Databricks One chat) | — (linked as `<host>/one/chat`) | Create in Agent Bricks over the liability/investment data (for example, on top of the two Genie spaces). |

The Portfolio Requests app's AI companion calls a pay-per-token Foundation Model API endpoint directly
(`companion_endpoint`, default `databricks-claude-opus-4-8`); nothing is deployed for it. The app's service principal
must be able to query that endpoint.

The AI companion doesn't use MCP (Tavily web search) at the moment, because of setup issues. The original design used a
Mosaic AI agent that called Tavily through a UC HTTP connection flagged as MCP (`front-to-back-web-search-tavily`). On
`fevm-fins-demo` that connection doesn't exist, and the existing Tavily connections there belong to other users and need
`USE CONNECTION` grants. So the companion answers from the model alone, with no live web search or cited market reports.
Restoring web search means creating a Tavily MCP connection (API key in a secret scope), granting `USE CONNECTION`, and
bringing back an agent (the removed `mcp/` code is in git history).

Any link variable left at its default (`none`) is hidden in the apps. Use `none` rather than `""`: Databricks Apps rejects
empty environment variable values, so an empty link fails the app deployment.
