# Changelog — EDW Modernization Reference Architecture

## v2026.06 (current)

Initial version. Authored 2026-06-05 as a sibling pattern to [`arch_streaming_cdc_to_lakehouse`](../arch_streaming_cdc_to_lakehouse/current.md).

**Why both patterns exist:** Both are migration-flavored, but the legacy-shape and ingest-style differ enough that they fit different customer signals.

- **Streaming CDC to Lakehouse** anchors on a transactional DB with continuous CDC (OGG, Debezium, SQL CDC) flowing into Delta — the pattern is dominated by streaming ingest and incremental materialization.
- **EDW Modernization** anchors on a legacy MPP warehouse + ETL stack (Netezza, Teradata, Exadata + Informatica, Ab Initio) where the migration challenge is **code conversion**, **legacy-logic preservation**, and **multi-mode ingest** (often hybrid batch + streaming).

A customer engagement may touch both patterns; the kit picks the dominant pattern and notes variations from the other.

### Seed kit
- Barclays CIB Post-Trade Cash Equities Core Load (IBM Netezza → Lakehouse, Solace/Kafka streaming + Ab Initio/Informatica batch ETL, Impetus SI, Snowflake displaced).
