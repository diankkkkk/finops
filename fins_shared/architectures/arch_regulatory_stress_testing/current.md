# Reference Architecture — Regulatory Stress Testing Modernization (CURRENT)

> **Version:** `v2026.06` (live, just authored).
> **Earlier versions:** none yet (this is the first version).
> **Maintained by:** TBD.

![Regulatory Stress Testing Modernization reference architecture](./diagram.png)

## Pattern

Modernization of a regulatory stress-testing workload — CCAR, DFAST, FRTB, IFRS 9, CECL, ICAAP — onto the Databricks Data Intelligence Platform. The incumbent stack is typically a fragmented chain of SAS Grid (single-threaded model execution), legacy DW (DB2, Oracle Exadata, or Snowflake) as the source tables, a custom Central Execution Service hand-coded against those tables for orchestration, and Excel-based overlay sheets carrying expert-judgment inputs at submission time.

The architectural physics: stress-testing workloads run a directed acyclic graph of 100+ interdependent models (revenue forecasts, balance-sheet projections, market-shock scenarios, credit migration) across multiple scenario shocks, with regulator-mandated audit trails on every input. SAS Grid serializes execution and cannot fan-out scenarios in parallel; Excel overlays carry no write-lock primitive so expert-judgment inputs cannot be immutably snapshotted at submission time; the bespoke Central Execution Service has no native dependency graph so model lineage must be reconciled by hand before the FR Y-14A / DFAST / FRTB submission window closes. The lakehouse decouples model orchestration (Databricks Workflows DAG) from data pipeline orchestration (Lakeflow Declarative Pipelines), wraps each model in an MLflow PyFunc that auto-logs inputs/outputs, locks input tables at run-time via Unity Catalog to satisfy ICFR/SOX audit requirements, and lets scenario fan-out run in parallel on Spark — collapsing a multi-tool execution chain into a single governed runtime.

## Current Reference Stack

| Layer | Component |
|---|---|
| Source legacy stack | SAS Grid (model execution) + DB2 / Snowflake / Oracle (source tables) + custom Central Execution Service + Excel-based overlay sheets |
| Batch ingest | Lakeflow Declarative Pipelines pulling source tables (JDBC) and writing them to UC-governed Delta tables with run-time input locking |
| Model orchestration | Databricks Workflows — DAG-based, resolves the 100+-model dependency graph automatically |
| Data-pipeline orchestration | Lakeflow Declarative Pipelines — handles upstream data lineage, materialization of source tables, and CCAR's multi-model data dependencies |
| Model packaging | MLflow PyFunc wrappers — each stress-test model is registered with custom inference logging; Model Serving endpoints capture raw request/response via inference tables |
| Overlay management | UC-governed Delta tables for expert-judgment inputs with write-lock primitive at submission time (replaces Excel) |
| Scenario fan-out | Spark parallel execution across N scenario shocks; results written to scenario-keyed Delta tables (e.g. `stress_test.scenario_severe_adverse.revenue_forecast_v3`) |
| Storage | Delta Lake under Unity Catalog, partitioned by submission year + scenario key |
| Governance | Unity Catalog — fine-grained access controls per model, full lineage from source through submission, run-time input-table locking, audit-grade logging for ICFR/SOX |
| Audit trail | MLflow inference tables + UC table history + custom `logging.info()` logs for intermediary calculations; queryable via SQL for regulator inquiries |
| Consumption — regulatory output | FR Y-14A / FR Y-14Q / DFAST / IFRS 9 ECL / CECL submission pipelines writing Fed-formatted CSV/XBRL |
| Consumption — internal | AI/BI Dashboards for stress-test scenario rollups; Genie for analyst Q&A ("which expert judgment inputs have the highest impact?") |
| Consumption — risk committee | Tableau / QlikView via JDBC for the firm's existing Risk Committee reporting |

## When to use

**Customer signals indicating fit:**

- Regulator-mandated stress-test program (Fed CCAR/DFAST, ECB SREP, BoE STDF, OSFI ICAAP, FRTB market-risk capital, IFRS 9 / CECL credit-loss provisioning)
- SAS Grid as the incumbent model execution environment with no native scenario parallelism
- Multi-source stress-test inputs (DB2 + Snowflake + on-prem warehouses) stitched via custom orchestration with manual lineage reconciliation
- Excel-based expert-judgment overlay process flagged by audit or regulator as data-quality risk
- FR Y-14A / submission deadline pressure (typically annual but with quarterly iteration) creating forcing function on execution-runtime modernization
- Tier-1 bank / G-SIB with material capital adequacy requirement and direct shareholder-distribution dependency on stress-test outcome
- Model surface ≥ 50 interdependent models in the stress-test DAG with sensitivity-analysis requirements that serialize on the legacy stack
- Established adoption of Snowflake or another firmwide landing zone — this pattern is the wedge into regulatory workloads where lakehouse model orchestration outcompetes warehouse-native SQL

**Outcome Map cells primarily served:**

- Sellside / Protect the Firm / Risk Management / **Stress Testing & VaR** (CCAR, DFAST, FRTB, ICAAP)
- Sellside / Protect the Firm / Risk Management / **Market & Credit Risk** (when the stress-test program drives capital calculations)
- Sellside / Protect the Firm / Compliance & Regulatory / **Regulatory Reporting** (FR Y-14A, FR Y-14Q submission pipelines)
- Sellside / Operate More Efficiently / Treasury & Finance / FP&A Automation (overlap when the stress-test results feed the capital-planning forecast)
- Buyside / Protect the Firm / Risk Management / Portfolio Risk Analytics (analogous for asset-manager liquidity stress + concentration tests)

## When NOT to use

- Pure EDW migration with no model-execution layer — use [`arch_edw_modernization`](../arch_edw_modernization/current.md)
- Streaming-CDC from a transactional database — use [`arch_streaming_cdc_to_lakehouse`](../arch_streaming_cdc_to_lakehouse/current.md)
- Document-oriented / unstructured workloads — use [`arch_multi_agent_research_assistant`](../arch_multi_agent_research_assistant/current.md)
- Ad-hoc analyst notebooks for one-off scenario analysis with no submission deadline — too much governance overhead for the workload
- Greenfield risk analytics with no SAS Grid / legacy execution engine to modernize — simpler lakehouse build pattern, no migration scaffolding required

## Common Variations

| Variation | When applied |
|---|---|
| Split LDP (data engineering) + Workflows (model orchestration) | Default. Reflects the lesson learned at Morgan Stanley CCAR: combined-LDP-for-both fails brittly on regulatory workloads. |
| MLflow PyFunc with `logging.info()` for intermediate calculations | When the model surface is mostly Python; gives ICFR-grade audit trails per-calculation without a separate logging tier. |
| SAS-to-Spark code conversion via Bladebridge + LLM-assisted manual remediation | When the customer has a multi-thousand-line SAS Grid surface and needs a phased retirement path |
| Three-phase scenario execution (Tactical SAS in parallel → Strategic Spark-with-UDFs → Long-term native PySpark) | When the model surface can't be retired in one window; lets the team graduate scenarios off SAS over multiple submission cycles |
| Run-time input-table locking via UC with custom write-lock procedures | When the ICFR audit requires immutability proof at submission time |
| Production-mirror workspace for scenario backtesting | When the team needs to replay prior submissions against new model versions for backtesting / model-risk validation |
| Dual-running cost coverage via DPP + Azure/AWS credits | When the customer must keep SAS Grid running in parallel with the lakehouse for the first submission cycle |
| Hybrid Snowflake source + Databricks compute pattern | When Snowflake is the firmwide landing zone (often via ETS architectural mandate) but compute-storage separation forces model orchestration onto a separate platform; Delta Sharing or zero-copy reads bridge them |

## Reference Diagrams

See the diagram at the top of this page (`diagram.png`).

- **Canonical "after" diagram (v2026.06):** Legacy stack (SAS + DB2/Snowflake + Excel overlays) → Lakeflow LDP for data + Workflows for model DAG → MLflow PyFunc + Model Serving + Spark scenario fan-out → Delta Lake under Unity Catalog → FR Y-14A submission + AI/BI risk dashboards + Genie analyst Q&A
- **Style:** see [`architectures/DIAGRAM_STYLE.md`](../DIAGRAM_STYLE.md). Regenerate via `tool/velocitykit/render/diagram.py`.
- **Before-state diagrams are customer-specific** — each legacy SAS/DW/Excel stack differs in source vendors and overlay topology. Each referencing kit captures its customer's specific before-state.

## Reference Kits

- [`velocity-kits/kits/stress-testing/morgan_stanley__regulatory_stress.md`](../../velocity-kits/kits/stress-testing/morgan_stanley__regulatory_stress.md) — Morgan Stanley CCAR Phase I (DB2 + Snowflake + SAS + Excel → Databricks Workflows + Lakeflow LDP + MLflow + UC; Snowflake as firmwide landing zone, displaced for model orchestration; Phase II production cutover Q2 2026)

## Version policy

- Date-stamped (`v2026.06`).
- Bumped when a current-stack component is materially replaced.
- Minor edits (new regulatory cells covered, expanded variations) → in-place edit of current.md + changelog entry. No new snapshot file.
- Major bumps: copy current.md → new `vYYYY.MM.md` snapshot, then update current.md to new content.
- Historical version files are frozen — never edited after a new version supersedes them.
