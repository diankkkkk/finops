# Changelog — Streaming CDC to Lakehouse

Cross-version diffs and migration notes. The newest version is at the top.

---

## v2026.06 — initial release

**Released:** 2026-06 (extracted from FDR Phase 1 kit during the velocity kit pilot sprint).

### Trigger

State Street's FDR (Fund Data Repository → FADS) migration was the first kit authored by the velocity kit tool. The default architecture suggester (word-overlap) returned a false positive (`arch_multi_agent_research_assistant`) because no streaming-CDC arch existed in the catalog yet. Decision (2026-06-04): (a) creating the right architecture inline, (b) tightening the suggester to surface gaps and let SAs review before binding.

### Initial reference kits

- State Street FDR Phase 1 (Closed Won 2025-02-01, $253k; U6 Live since 2025-07-23; competitive win against Snowflake at the platform layer + Aladdin at the solution layer)

### Stack at first publish

Lakeflow Declarative Pipelines with AutoCDC, Delta Lake B/S/G under Unity Catalog, Enzyme incrementalization, Databricks SQL + Delta Sharing + Delta Uniform for cross-platform interop, optional Mosaic AI Serving for downstream prediction APIs.

### Migration notes for future versions

When Lakeflow Connect adds first-class connectors for new CDC sources (currently OGG via files, native Oracle/SQL-Server CDC, Debezium); the variations table will likely shrink as features land natively rather than as customer-specific patterns. Watch for: native OGG REST/streaming connector, automated PL/SQL-to-Spark-SQL translation reaching production quality (so the LLM-assisted variation can be retired), Lakebase generally available for low-latency OLTP companion stores.
