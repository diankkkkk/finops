# Reference Architecture — EDW Modernization (CURRENT)

> **Version:** `v2026.06` (live, just authored).
> **Earlier versions:** none yet (this is the first version).
> **Maintained by:** TBD.

![EDW Modernization reference architecture](./diagram.png)

## Pattern

Migration of a legacy MPP data warehouse (IBM Netezza, Teradata, Oracle Exadata, Azure Synapse, etc.) and its surrounding ETL stack (Informatica, Ab Initio, DataStage, SSIS) onto the Databricks Data Intelligence Platform. The source environment typically also includes proprietary stream-in adapters (Solace/Kafka with bespoke decoders), BI tools (Tableau, QlikView, MicroStrategy) reading via JDBC, and tightly-coupled stored-procedure / graph logic that resists lift-and-shift.

The architectural physics: legacy MPP warehouses couple compute to a fixed schema-on-write storage tier, forcing all transformation logic into proprietary SQL dialects, stored procedures, and external ETL graphs. The lakehouse decouples compute from storage (Delta as open format under Unity Catalog), runs Spark in any language, and lets legacy business logic that has no direct SQL equivalent (Java protobuf decoders, complex Ab Initio graphs, vendor UDFs) be preserved via Spark UDFs during a phased migration. Automated code-conversion tooling (Remorph, Bladebridge) plus LLM-assisted manual remediation lets a large stored-procedure surface (hundreds-to-thousands of objects) be modernized in months rather than years.

## Current Reference Stack

| Layer | Component |
|---|---|
| Source legacy stack | IBM Netezza / Teradata / Oracle Exadata / Synapse + Informatica / Ab Initio / DataStage + Tableau / QlikView |
| Streaming ingest (if present) | Solace / Kafka / AWS MSK feeding Spark Structured Streaming |
| Batch ingest | Auto Loader, Lakeflow Declarative Pipelines (file-based or JDBC pull) |
| Code conversion | Remorph (analyzer + assisted conversion) + LLM-assisted manual remediation for complex stored procedures and graph logic |
| Compute | Serverless SQL warehouses + job clusters tiered by workload size + Photon |
| Legacy logic preservation | Spark UDFs (Java, Scala, Python) wrapping irreplaceable business logic during the migration window |
| Storage | Delta Lake Bronze/Silver/Gold under Unity Catalog |
| Orchestration | Workflows (or Lakeflow pipeline triggers) replacing Informatica / Ab Initio / Control-M chains |
| Data validation | Remorph Reconcile + custom pre/post-migration consistency checks |
| Consumption — SQL | Databricks SQL warehouses, JDBC for legacy BI tools (Tableau, QlikView) |
| Consumption — modern BI | AI/BI Dashboards + Genie for natural-language Q&A |
| Consumption — cross-platform | Delta Sharing (open or D2D) + Delta Uniform (Iceberg interop) |
| Governance | Unity Catalog — fine-grained access, lineage, audit, persona-based RBAC |

## When to use

**Customer signals indicating fit:**

- Legacy MPP warehouse approaching EOL (Netezza/Pure Data EOL 2028-2029; Teradata exit timelines; Exadata cost pressure)
- Multi-vendor on-prem ETL stack (Informatica + Ab Initio + custom code) with maintenance burden
- Stored-procedure surface in the thousands with embedded business logic
- High TCO from incumbent platform (licensing + hardware refresh)
- BI tools tightly coupled via JDBC where consumption can't be paused
- Internal mandate for cloud + lakehouse / open-format strategy
- Competitive risk from Snowflake or AWS-native warehouses positioning as the "safe migration target"

**Outcome Map cells primarily served:**

- Sellside / Operate More Efficiently / Operations / **Trade Lifecycle Automation** (post-trade equity / FICC processing)
- Sellside / Operate More Efficiently / Operations / Reconciliation & Breaks
- Sellside / Operate More Efficiently / Operations / Settlement Automation
- Sellside / Operate More Efficiently / Treasury & Finance / Regulatory Reporting
- Sellside / Operate More Efficiently / Middle Office / Pricing & Risk Analytics
- Sellside / Protect the Firm / Risk Management / Market & Credit Risk
- Buyside / Operate More Efficiently / Fund Operations / **Fund Accounting Automation** (when source is Exadata/legacy DW, not CDC stream)
- Data & Analytic Providers / *gap-anchored* — Aladdin-class platform infrastructure modernization
- Market Infrastructure / *gap-anchored* — Exchange / clearing / settlement data platform migration

## When NOT to use

- Pure streaming CDC from a transactional database — use [`arch_streaming_cdc_to_lakehouse`](../arch_streaming_cdc_to_lakehouse/current.md) instead
- Document-oriented / unstructured workloads — see [`arch_multi_agent_research_assistant`](../arch_multi_agent_research_assistant/current.md)
- Greenfield analytics with no legacy DW to migrate — simpler lakehouse build, no migration scaffolding needed
- Pure lift-and-shift of SQL-only workloads with no surrounding ETL or stored-proc complexity — Lakebridge / direct SQL conversion may be cheaper than this full pattern

## Common Variations

| Variation | When applied |
|---|---|
| Hybrid streaming + batch ingest (Kafka/Solace stream-in + nightly batch backfill) | When the source environment has a real-time feed alongside batch ETL (typical in cash equities, FX, fixed income post-trade) |
| Java/Scala UDFs wrapping legacy protobuf/Avro decoders | When the on-prem stack has a custom stream adapter that encodes business logic with no direct SQL equivalent |
| Three-phase ingest pattern (Tactical passthrough → Strategic UDF-in-Spark → Long-term native PySpark) | When the team is Spark-naive and needs a graduated migration path to retire the legacy logic over multiple quarters |
| Persona-based UC ACL hierarchy (Service Principal Admin / Data Engineer / Solution Architect) | When the customer enforces regulated multi-division environments with strict access separation |
| Dual-running cost coverage via DPP + AWS/Azure credits | When the customer needs the legacy DW running in parallel with the lakehouse during migration; the funding structure is often the dealbreaker, not the technology |
| LLM-assisted PL/SQL → Spark SQL conversion (Claude, Bladebridge analyzer + manual remediation) | When automated tooling underperforms on complex stored procedures and graph logic |
| Delta Uniform for Iceberg / Snowflake interop | When downstream consumers cannot be moved off external warehouses immediately |

## Reference Diagrams

See the diagram at the top of this page (`diagram.png`).

- **Canonical "after" diagram (v2026.06):** Legacy MPP + ETL stack → Lakeflow LDP (batch + streaming ingest) → Spark with Photon + UDFs → Delta Lake medallion → Databricks SQL / AI/BI / Genie + Delta Sharing
- **Style:** see [`architectures/DIAGRAM_STYLE.md`](../DIAGRAM_STYLE.md). Regenerate via `tool/velocitykit/render/diagram.py`.
- **Before-state diagrams are customer-specific** — each legacy stack differs. Each referencing kit captures its customer's specific before-state.

## Reference Kits

- [`velocity-kits/kits/trade-lifecycle/barclays-edw-migration.md`](../../velocity-kits/kits/trade-lifecycle/barclays-edw-migration.md) — Barclays CIB Post-Trade Cash Equities core load (IBM Netezza + Ab Initio + Informatica → Lakehouse; Impetus SI partner; Snowflake displaced; $14.1M Post-Trade Supersede)

## Version policy

- Date-stamped (`v2026.06`).
- Bumped when a current-stack component is materially replaced.
- Minor edits (new conversion tooling, expanded Remorph features) → in-place edit of current.md + changelog entry. No new snapshot file.
- Major bumps: copy current.md → new `vYYYY.MM.md` snapshot, then update current.md to new content.
- Historical version files are frozen — never edited after a new version supersedes them.
