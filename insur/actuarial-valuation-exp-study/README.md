# Actuarial Valuation & Experience Study

An insurance demo that takes a variable annuity (VA) block from raw policy and scenario files to a
reviewed, approved reserve on Databricks, then lets actuaries interrogate the results in natural
language. A companion long-term care (LTC) experience study shows the same pattern for assumption
setting. Everything ships as one [Databricks Asset Bundle](https://docs.databricks.com/dev-tools/bundles/index.html).

| | |
|---|---|
| **Sub-industry** | Insurance (life & annuity, LTC) |
| **Audience** | Chief actuary / valuation & financial reporting actuaries, actuarial modernization leads |
| **Owner** | Shirly Wang (shirly.wang@databricks.com) |
| **Support** | `#fins-demo-creation-community` |

## Enablement

| Asset | Link |
|---|---|
| Pitch deck | [Canva deck](https://www.canva.com/design/DAGo-UqRUPA/cdN6Zy5sssmDD6WFIITXMQ/watch?utm_content=DAGo-UqRUPA&utm_campaign=designshare&utm_medium=link2&utm_source=uniquelinks&utlId=hcbdea89804) |
| Demo video | [Recording (Google Drive)](https://drive.google.com/file/d/1WVdsTvkdnrrRquvaRoXeU_4-bBulpZgy/view?resourcekey) |

## The business problem

A VA reserve under principle-based / stochastic methods is not one number. It is the present value of
guaranteed-benefit payoffs (GMDB, GMIB, GMMB, GMWB riders) projected **policy by policy, scenario by
scenario, month by month**. For the block in this demo that is:

> **9,550 in-force contracts × 1,000 real-world economic scenarios × 361 monthly time steps
> ≈ 3.4 billion projected payoff cells** (~17 GB of raw projection output) every valuation cycle.

At most carriers this runs in a vendor projection engine, the output lands as flat files, and the
valuation team stitches it together in spreadsheets and desktop tools. Three things hurt:

1. **Close is slow and manual.** Each month-end, someone has to notice the files arrived, load them,
   rerun the aggregation, and rebuild the reserve exhibits. The year-end run adds annual exhibits.
2. **Questions queue behind the valuation team.** "Which product drove the reserve change?" or
   "What's the worst scenario for our GMWB block?" turns into a request to an actuary who knows where
   the files are.
3. **Management adjustments live in email.** Top-side adjustments to modeled payoffs, and changes to
   LTC incidence assumptions, are agreed outside any system, so the audit trail is reconstructed later.

## What the demo shows

| Pain | In the demo | What you can point to |
|---|---|---|
| Slow, manual close | `VA_Valuation` job, triggered when new files land in the `source_data` volume | One run takes raw CSVs to seriatim present values (`va_pv_seriatim`) and monthly or year-end reserve reports with no manual hand-offs; the year-end branch runs only when `month = 12` |
| Questions queue behind actuaries | **Data Assistant** (Genie) and **Augmented Actuary** (multi-agent supervisor) | Ask "What's the worst scenario for policies with GMWB?" and get an answer from the governed tables, cross-checked against the VA valuation guidelines |
| Adjustments in email | **Approval** pages | Reviewer enters per-product adjustments to modeled payoffs (or new LTC incidence, selection, morbidity-improvement and marital-status assumptions); every change is captured in a change log with user and comment |

### Data

All data is synthetic. The VA block is the public synthetic dataset from Gan & Valdez,
*Valuation of Large Variable Annuity Portfolios: Monte Carlo Simulation and Synthetic Datasets* (2017):

| Source file(s) | Table(s) built | Contents |
|---|---|---|
| `inforce_9550.csv` | `va_inforce`, `va_fund_fee` | 9,550 contracts across 10 product types (e.g. `DBRP` GMDB return of premium, `WBSU` GMWB annual ratchet); account values in 10 funds |
| `FundMap.csv` | `va_fund_map`, `va_products` | Mapping of the 10 funds to 5 asset classes; product/rider lookup |
| `FixedIncome.csv`, `IntlEquity.csv`, `LargeCapEquity.csv`, `Money.csv`, `SmallCapEquity.csv` | `va_scenarios_cumulative` | 1,000 real-world scenarios × 361 months of returns per asset class |
| `payoff_pol*.csv` (10 files) | `va_payoff_seriatim`, `va_disc_fac`, `va_disc_fac_long` | Monthly rider payoffs per contract per scenario, plus discount factors |
| (derived) | `va_pv_seriatim`, `va_pv_seriatim_long` | Present value of payoffs per contract per scenario |
| `ltc/SOA_LTC_2000_16_Incidence.txt`, `ltc/SOA_LTC_2000_16_Termination.txt` (tab-separated) | `ltc_incidence_w_comment`, `ltc_termination_w_comment` (built by `src/Load_LTC_data.py`) | SOA 2000–2016 LTC intercompany incidence and claim termination experience behind the LTC Genie space |
| `va_docs/*.pdf`, `ltc_docs/*.pdf` | Knowledge Assistant sources (read in place) | VA valuation guidelines and LTC experience study references |

## Architecture

```
 source_data volume (UC)         VA_Valuation job (serverless)                       Unity Catalog
 ────────────────────            ─────────────────────────────                       ─────────────
 inforce, fund map,   ──file──▶  Load_inforce ─▶ Load_product_mapping ─┐
 scenarios, payoffs   arrival    Load_claim_data ──────────────────────┴▶ Claim_report
                                 Load_scenarios ─┐                                    <catalog>.<schema>.va_*
                                 Load_inforce ───┴▶ Process_seriatim_projection ─▶ is_year_end?
                                                         ├─ true ─▶ Annual_reserve_exhibits
                                                         └─ false ▶ Monthly_reserve_reports

 Actuarial App (Databricks App, runs as its own service principal)
   Analytics ............ embedded AI/BI dashboards (VA, LTC), deployed by the bundle from dashboards/
   Data Assistant ....... Genie spaces over the va_* tables and the LTC incidence/termination tables
   Augmented Actuary .... multi-agent supervisors, each = Genie space + Knowledge Assistant on guideline docs
                          (all created by setup/agents.py from setup/agents/*.json)
   Approval ............. adjustment / assumption review with change log
```

| Component | Defined in |
|---|---|
| `VA_Valuation` job | [`resources/va_valuation.yml`](resources/va_valuation.yml), notebooks in [`src/`](src/) |
| `demo_setup` / `demo_teardown` jobs | [`resources/demo_setup.yml`](resources/demo_setup.yml), Python scripts in [`setup/`](setup/) |
| Genie spaces, Knowledge Assistants, multi-agent supervisors | [`setup/agents.py`](setup/agents.py), definitions in [`setup/agents/`](setup/agents/) |
| Actuarial App | [`resources/actuarial_app.yml`](resources/actuarial_app.yml), Flask source in [`app/`](app/) |
| AI/BI dashboards | [`resources/dashboards.yml`](resources/dashboards.yml), definitions in [`dashboards/`](dashboards/) |
| Variables (catalog, schema, warehouse, name prefix, LLM endpoint) | [`databricks.yml`](databricks.yml) |

```
├── databricks.yml            # bundle def, variables, dev/prod targets
├── resources/
│   ├── va_valuation.yml      # VA_Valuation job
│   ├── demo_setup.yml        # demo_setup / demo_teardown jobs
│   ├── dashboards.yml        # VA and LTC AI/BI dashboards
│   └── actuarial_app.yml     # Databricks App
├── setup/
│   ├── setup.py              # schema, volumes, source data copy, app grants
│   ├── agents.py             # Genie spaces, Knowledge Assistants, multi-agent supervisors
│   ├── teardown.py           # removes everything setup.py / agents.py / VA_Valuation created
│   ├── setup.sh              # one command: deploy bundle + run demo_setup + start app
│   ├── teardown.sh           # one command: run demo_teardown + destroy bundle
│   └── agents/               # agents.json + Genie space templates (genie_va.json, genie_ltc.json)
├── dashboards/               # *.lvdash.json dashboard definitions
├── src/                      # job notebook source (referenced as ../src by the job)
└── app/                      # Flask app source (source_code_path for the app)
```

## Prerequisites

- Databricks CLI with bundle support, and a profile for the target workspace
  (`databricks auth login --host <workspace-url> --profile <profile>`).
- A Unity Catalog catalog and schema you can write to (in go/fins-demo, the schema the FINS Demo Gateway
  provisioned). Set `catalog` and `schema` in `databricks.yml` or pass `--var`.
- Serverless jobs compute.

These are **not** created by the bundle and must exist first:

1. **Source data** in `source_data_path` (default `/Volumes/<catalog>/<schema>/source_data`), uploaded once;
   teardown never touches this location. Expected layout:
   ```
   source_data/
   ├── inforce_9550.csv, FundMap.csv
   ├── FixedIncome.csv, IntlEquity.csv, LargeCapEquity.csv, Money.csv, SmallCapEquity.csv
   ├── payoff_pol1_pol1000.csv … payoff_pol9001_pol9550.csv   (10 files, ~17 GB)
   ├── ltc/
   │   ├── SOA_LTC_2000_16_Incidence.txt     (tab-separated, ~480 MB)
   │   └── SOA_LTC_2000_16_Termination.txt   (tab-separated, ~42 MB)
   ├── va_docs/                          (PDFs for the VA Knowledge Assistant)
   │   ├── AFIRERM_Paper_Gan_Panama2017.pdf
   │   ├── Practice_Note_application_C3_Phase_II_Acutuarial_Guideline_XLIII_july2009.pdf
   │   ├── research-2015-variable-payout-annuities_.pdf
   │   └── sra1901.pdf
   └── ltc_docs/                         (PDFs for the LTC Knowledge Assistant)
       ├── 2000-2016-ltc-aggregate-database-report.pdf
       ├── 2015-ltc-exp-basic-table-report.pdf
       ├── LTCI_Practice_Note_5.21.pdf
       ├── Milliman’s annual U.S. industry LTCI claims projection.pdf
       └── ltc-incidence-rates.pdf
   ```
   The Knowledge Assistants index `va_docs/` and `ltc_docs/` in place, so `source_data_path` must be a
   Unity Catalog volume path.
2. **A SQL warehouse** for the dashboards and Genie spaces. The bundle looks up one named
   `Serverless Starter Warehouse`; pass `--var warehouse_id=<id>` to use another.

The bundle deploys the two AI/BI dashboards from [`dashboards/`](dashboards/), pointed at the demo schema.

Setup creates the Genie spaces, Knowledge Assistants and multi-agent supervisors (named with `name_prefix`,
default `actuarial-val-<target>`) on the same warehouse.

The app runs as its own service principal. The bundle grants it `CAN_QUERY` on the summarization LLM endpoint.
`demo_setup` grants it read access to the demo schema, `CAN_USE` on the warehouse, `CAN_RUN` on the Genie
spaces and `CAN_QUERY` on the Knowledge Assistants and supervisors, then writes their IDs to
`app_config/agents.json`, which the app reads. No per-user grants are needed. Embedded dashboards render with
each viewer's own login; the bundle shares them with all workspace users (`CAN_RUN`) and publishes them with
embedded credentials, so viewers need no table grants.

## Install and deploy

Replace `<profile>` with your CLI profile. The target workspace is not pinned in the bundle.

One command builds the whole demo from scratch (safe to re-run):

```bash
bash setup/setup.sh -t dev -p <profile>      # extra bundle args pass through, e.g. --var catalog=my_catalog
```

Or step by step:

```bash
# 1. Validate the bundle
databricks bundle validate -t dev --profile <profile>

# 2. Deploy the jobs, dashboards and the app
databricks bundle deploy -t dev --profile <profile>

# 3. Set up the demo: load data, run VA_Valuation, create Genie spaces / Knowledge Assistants /
#    supervisors, grant the app (safe to re-run)
databricks bundle run demo_setup -t dev --profile <profile>

# 4. Start the app, then open the URL it prints
databricks bundle run actuarial_app -t dev --profile <profile>
```

To rerun just the valuation (for example, for a different month), run
`databricks bundle run VA_Valuation -t dev --profile <profile> --params month=12` to take the year-end
branch. Use `-t prod` for the production target.

## Teardown

One command removes everything the demo created (safe to re-run):

```bash
bash setup/teardown.sh -t dev -p <profile>
```

Or step by step:

```bash
# Delete the supervisors, Knowledge Assistants and Genie spaces; drop all demo tables and volumes
# (keeps a pre-provisioned schema and source_data; safe to re-run)
databricks bundle run demo_teardown -t dev --profile <profile>

# Remove the jobs, dashboards and the app
databricks bundle destroy -t dev --profile <profile>
```

`setup/teardown.sh` followed by `setup/setup.sh` rebuilds the demo from scratch. Teardown keeps a pre-provisioned
schema (e.g. from the FINS Demo Gateway) and the `source_data` volume; a schema or catalog that setup created
itself is dropped.

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
