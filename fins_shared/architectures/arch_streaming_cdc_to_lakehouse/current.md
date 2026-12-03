# Reference Architecture — Streaming CDC to Lakehouse (CURRENT)

> **Version:** `v2026.06` (live, just authored).
> **Earlier versions:** none yet (this is the first version).
> **Maintained by:** TBD.

![Streaming CDC to Lakehouse reference architecture](./diagram.png)

## Pattern

Continuous change-data-capture from a source system of record (relational DB, mainframe, transactional event stream) is applied declaratively into a Delta Lake medallion under Unity Catalog, with downstream consumption marts materialized incrementally for serving (Databricks SQL, downstream BI, cross-platform shares, or model serving).

The architectural physics: applying CDC as streaming deltas to a log-structured storage engine (Delta) under optimistic concurrency avoids the row-level locking and full-partition-rewrite cost that legacy MERGE-heavy engines (Snowflake, Oracle, classic data warehouses) incur. Incremental materialization (Enzyme) recomputes only changed partitions of downstream views rather than triggering full refreshes, collapsing what takes hours on the legacy stack into minutes on the lakehouse.

## Current Reference Stack

| Layer | Component |
|---|---|
| Source CDC | Oracle GoldenGate, Debezium, SQL Server CDC, LogMiner, or vendor CDC files |
| Ingest | **Lakeflow Declarative Pipelines** with AutoCDC |
| Storage | Delta Lake Bronze/Silver/Gold under Unity Catalog |
| Compute | Serverless or job clusters tiered by table size (small / medium / large) |
| Incremental materialization | Lakeflow Enzyme (analyzes downstream views, recomputes only changed partitions) |
| Consumption — SQL | Databricks SQL warehouses |
| Consumption — cross-platform | Delta Sharing (live shares to peer Databricks workspaces) + Delta Uniform (Iceberg/Snowflake last-mile interop) |
| Consumption — model serving | Optional Mosaic AI Serving for downstream prediction APIs |
| Orchestration | Workflows or Lakeflow pipeline triggers |
| Governance | Unity Catalog — fine-grained access, lineage, audit |

## When to use

**Customer signals indicating fit:**

- High-volume, low-latency CDC from on-prem or cloud sources (millions+ records/day)
- Pattern of failure on a legacy warehouse: MERGE bottlenecks, batch-only ingestion, multi-hour incremental load windows
- Cross-team data sharing where the SLA matters (intraday consumption, near-real-time analytics)
- Cost pressure on a vendor warehouse (Snowflake, Exadata, Teradata) where compute scales with data movement
- IP / governance pressure where data must stay in-platform under fine-grained ACLs

**Outcome Map cells primarily served:**

- Buyside / Operate More Efficiently / Fund Operations / **Fund Accounting Automation**
- Buyside / Operate More Efficiently / Middle Office / Reconciliation & Breaks
- Sellside / Operate More Efficiently / Operations / **Trade Lifecycle Automation**
- Sellside / Operate More Efficiently / Operations / Reconciliation & Breaks
- Data & Analytic Providers / *gap-anchored via D16 functional_use_cases free text* — Aladdin-class platform modernization (FDR / FADS)
- Market Infrastructure / *gap-anchored* — Custody, clearing, and settlement data pipelines

## When NOT to use

- Bulk historical-only migrations with no ongoing CDC stream — use Auto Loader + Spark batch instead; the streaming/incremental overhead isn't justified
- Pure structured-warehouse workloads with batch-tolerant SLAs — classic ETL into Delta via Workflows is simpler
- Document-oriented or unstructured workloads — see `arch_multi_agent_research_assistant` for RAG / GenAI document retrieval
- Real-time market-data tick stores — different architecture (Kafka + Tickerplant + time-series engines)

## Common Variations

| Variation | When applied |
|---|---|
| Dual-path ingestion (append for bulk historical hydration + AutoCDC for ongoing OGG/CDC files) | When historical loads measure in billions of rows and MERGE-style apply degrades; switch via pipeline parameter |
| Hash-key generation over compound primary keys (10+ fields) | When source-system PKs are wide; enables efficient file pruning + clustering on Delta |
| Per-table-size cluster tiers (small / medium / large) | When the source schema has wildly different table sizes and a single cluster size wastes spend on small tables |
| LLM-assisted PL/SQL → Spark SQL conversion | When migration tooling (e.g., Lakebridge) underperforms on complex source views; pair with manual remediation |
| Delta Uniform for cross-platform interop | When downstream consumers can't be moved off Snowflake or other warehouses immediately; keeps the lakehouse as source of truth while maintaining client compatibility |
| Lakebase / OLTP companion store | When low-latency reads against curated marts are required for client-facing apps |

## Reference Diagrams

See the diagram at the top of this page (`diagram.png`).

- **Canonical "after" diagram (v2026.06):** Source DB → CDC capture (OGG/Debezium/etc.) → Lakeflow Declarative Pipelines (Bronze) → AutoCDC apply → Silver tables → Enzyme-materialized Gold consumption marts → Databricks SQL + Delta Sharing + (optional) Delta Uniform / Mosaic AI Serving
- **Style:** see [`architectures/DIAGRAM_STYLE.md`](../DIAGRAM_STYLE.md). Regenerate via `tool/velocitykit/render/diagram.py`.
- **Before-state diagrams are customer-specific** — every legacy warehouse stack differs (Oracle Exadata, Snowflake, Teradata, Hadoop, mainframe DB2 + middleware). Each referencing kit captures its customer's specific before-state.

## Reference Kits

- `velocity-kits/kits/fund-accounting/state-street-modernization.md` — State Street FDR (Fund Accounting / NAV calc modernization for 250k+ funds; OGG → Exadata legacy → Lakehouse; competitive win vs Snowflake)

## Version policy

- Date-stamped (`v2026.06`).
- Bumped when a current-stack component is materially replaced.
- Minor edits (new evaluation tooling, expanded AI Gateway features) → in-place edit of current.md + changelog entry. No new snapshot file.
- Major bumps: copy current.md → new `vYYYY.MM.md` snapshot, then update current.md to new content.
- Historical version files are frozen — never edited after a new version supersedes them.
