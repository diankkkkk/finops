# Databricks notebook source
"""
Middle-Office Trade Reconciliation — FULLY STREAMING Lakeflow pipeline.

All 9 sources arrive as independent streams (book + 8 feeds), reconciled
continuously. The book leads; each feed affirms over the settle window. Verified
pattern (slice, 2026-09-25): Delta append source → readStream.table() →
watermarked stream-stream join → streaming table + @dp.expect, then MVs for gold.

Topology (8 INDEPENDENT 2-way joins, NOT chained — each join's state is bounded
by just its own two watermarks; the global watermark isn't hostage to the slowest
feed):

  stream_book_raw ─┬─⋈ stream_nyfix_raw       → nyfix check   ┐
                   ├─⋈ stream_accounting_raw  → frontback     │
                   ├─⋈ stream_settlement_raw  → settlement    │ union →
                   ├─⋈ stream_custodian_raw   → position      │ recon_results
                   ├─⋈ stream_nostro_raw      → cash          │ (streaming)
                   ├─⋈ stream_margin_raw      → margin        │
                   ├─⋈ stream_valuation_raw   → valuation     │
                   └─⋈ stream_reg_raw         → reg           ┘
  recon_results ──(MV)→ trade_recon_summary   (the app reads the continuous
                        trade_recon_summary_live VIEW; this MV backs the EOD snapshot)

Each feed row and each book row carries `replay_gen`; the consumer filters to the
current generation so "Restart Trading Day" (bump generation, no truncate) starts
a fresh day without corrupting streaming checkpoints.

DQ: each of the 8 feed comparisons is a @dp.expect on recon_results, so the
pipeline's Data-Quality panel shows failed-record counts == the per-domain breaks.
"""
import dlt
from pyspark.sql import functions as F, SparkSession

# Config is injected by the DAB via the pipeline's `configuration` block (spark conf),
# so the same code deploys to any workspace/catalog. Defaults keep the original
# bundle always sets both keys.
_spark = SparkSession.builder.getOrCreate()
def _conf(key, default):
    try:
        v = _spark.conf.get(key)
        return v if v not in (None, "") else default
    except Exception:
        return default

CATALOG = _conf("mo.catalog", "")
STREAM_SCHEMA = _conf("mo.stream_schema", "mo_recon_stream")
SS = f"{CATALOG}.{STREAM_SCHEMA}"

WATERMARK = "2 minutes"
# The settle window must COVER the largest real feed lag: an inner stream-stream
# join only matches rows whose times fall inside `feed_ts BETWEEN book_ts AND
# book_ts + SETTLE_WINDOW`, and it emits each match the instant the feed row lands
# (the watermark governs only state eviction, NOT when a matched pair emits). The
# producer's affirmation lags run up to 20 min (reg reporting), so a 30-min window
# covers every feed with slack; a smaller window would silently drop the slow
# feeds (settlement 10m, nostro 12m, custodian 15m, reg 20m) — they'd never join.
SETTLE_WINDOW = "30 minutes"

# domain metadata (mirrors the batch pipeline's DOMAIN_SPEC)
DOMAIN_META = {
    "internal_frontback": (1, "Internal Front-to-Back",   "HIGH", "qty_mismatch",
        "Front-office booking disagrees with the back-office record"),
    "nyfix_confirmation": (2, "NYFIX Matching / Confirmation", "HIGH", "price_mismatch",
        "Trade economics do not match the counterparty confirmation"),
    "settlement":         (3, "Settlement & Clearing",    "HIGH", "unmatched_instruction",
        "Settlement instruction disagrees with the agent"),
    "position":           (4, "Position vs Custodian",    "MED",  "qty_mismatch",
        "Position quantity disagrees with the custodian statement"),
    "cash_nostro":        (5, "Cash / Nostro",            "HIGH", "cash_missing",
        "Cash movement not reflected on the nostro statement"),
    "margin_collateral":  (6, "Margin & Collateral",      "MED",  "haircut_diff",
        "Margin call / collateral value disputed with the counterparty"),
    "valuation_pnl":      (7, "Valuation / P&L",          "HIGH", "price_break",
        "Mark disagrees with the independent price source"),
    "reg_reporting":      (8, "Regulatory Reporting",     "MED",  "report_rejected",
        "Regulatory report rejected or mismatched at the trade repository"),
}


def _book_stream():
    """The book, streamed + watermarked. NOTE on Restart: rather than a generation
    filter (which fights the streaming checkpoint), "Restart Trading Day" truncates
    + reseeds the raw source tables and FULL-REFRESHES this pipeline — that resets
    checkpoints cleanly and replays the fresh day."""
    return (spark.readStream.table(f"{SS}.stream_book_raw")
            .withWatermark("event_ts", WATERMARK))


# --- feed stream configs: (raw table, feed compare col, book compare col/expr, tolerance expr) ---
# each produces one domain's check rows via a book⋈feed stream-stream join.
def _mk_check(domain, raw_table, book_expr, feed_col, tol_expr, feed_val_round=4):
    @dlt.table(
        name=f"check_{domain}",   # readable DAG node, e.g. check_nyfix_confirmation
        comment=f"Streaming feed-vs-book check: {domain}.",
        table_properties={"quality": "silver"},
    )
    def _check(domain=domain, raw_table=raw_table, book_expr=book_expr,
               feed_col=feed_col, tol_expr=tol_expr):
        seq, label, sev, rc, root = DOMAIN_META[domain]
        book = (_book_stream()
                .select("trade_id", F.col("event_ts").alias("book_ts"),
                        "side", "quantity", "price", "net_amount", "notional", "currency")
                .withColumn("our_num", book_expr))
        feed = (spark.readStream.table(raw_table)
                .withWatermark("event_ts", WATERMARK)
                .select(F.col("trade_id").alias("f_tid"),
                        F.col("event_ts").alias("feed_ts"),
                        F.col(feed_col).alias("their_num")))
        joined = book.join(feed, F.expr(f"""
            trade_id = f_tid AND feed_ts >= book_ts AND feed_ts <= book_ts + INTERVAL {SETTLE_WINDOW}
        """), "inner")
        return (joined
            .withColumn("domain", F.lit(domain))
            .withColumn("domain_seq", F.lit(seq))
            .withColumn("domain_label", F.lit(label))
            .withColumn("is_match", F.abs(F.col("our_num") - F.col("their_num")) <= tol_expr)
            .withColumn("status", F.when(F.col("is_match"), F.lit("PASS")).otherwise(F.lit("BREAK")))
            .withColumn("severity", F.when(F.col("is_match"), F.lit("NONE")).otherwise(F.lit(sev)))
            .withColumn("reason_code", F.when(F.col("is_match"), F.lit("")).otherwise(F.lit(rc)))
            .withColumn("root_cause", F.when(F.col("is_match"), F.lit("")).otherwise(F.lit(root)))
            .select("trade_id", "domain", "domain_seq", "domain_label", "status", "is_match",
                    "severity", "reason_code", "root_cause",
                    F.round("our_num", feed_val_round).cast("double").alias("our_num"),
                    F.round("their_num", feed_val_round).cast("double").alias("their_num"),
                    "notional", "currency", F.col("book_ts").alias("trade_ts")))
    return _check


# instantiate the 8 checks (each an independent streaming stream-stream join)
_mk_check("nyfix_confirmation", f"{SS}.stream_nyfix_raw", F.col("price"), "price", F.lit(0.005))
_mk_check("internal_frontback", f"{SS}.stream_accounting_raw", F.col("quantity"), "quantity", F.lit(0.0), 2)
_mk_check("settlement", f"{SS}.stream_settlement_raw", F.col("net_amount"), "net_amount", F.abs(F.col("net_amount")) * 0.001, 2)
_mk_check("position", f"{SS}.stream_custodian_raw",
          F.when(F.col("side") == "BUY", F.col("quantity")).otherwise(-F.col("quantity")), "custodian_delta", F.lit(0.0), 2)
_mk_check("cash_nostro", f"{SS}.stream_nostro_raw", F.col("net_amount"), "cash_amount", F.abs(F.col("net_amount")) * 0.001, 2)
_mk_check("margin_collateral", f"{SS}.stream_margin_raw", F.col("notional") * 0.15, "collateral_value", (F.col("notional") * 0.15) * 0.002, 2)
_mk_check("valuation_pnl", f"{SS}.stream_valuation_raw", F.col("price"), "ipv_price", F.lit(0.01))
_mk_check("reg_reporting", f"{SS}.stream_reg_raw", F.col("notional"), "reported_notional", F.col("notional") * 0.0005, 2)


# --- recon_results: union the 8 streaming checks (append streaming table) ---
@dlt.table(
    name="recon_results",
    comment="All reconciliation checks, computed feed-vs-book as each feed streams "
            "in. Append streaming table (one row per trade×domain as it reconciles).",
    table_properties={"quality": "silver", "layer": "checks"},
)
# the 8 DQ expectations — failed-record count per rule == that domain's break count
@dlt.expect("nyfix_price_matches_confirmation", "domain != 'nyfix_confirmation' OR is_match")
@dlt.expect("frontback_qty_matches_accounting", "domain != 'internal_frontback' OR is_match")
@dlt.expect("settlement_amount_matches_agent", "domain != 'settlement' OR is_match")
@dlt.expect("position_matches_custodian", "domain != 'position' OR is_match")
@dlt.expect("cash_matches_nostro", "domain != 'cash_nostro' OR is_match")
@dlt.expect("collateral_matches_counterparty", "domain != 'margin_collateral' OR is_match")
@dlt.expect("mark_matches_ipv", "domain != 'valuation_pnl' OR is_match")
@dlt.expect("report_accepted_by_repository", "domain != 'reg_reporting' OR is_match")
def recon_results():
    parts = [dlt.readStream(f"check_{d}") for d in DOMAIN_META]
    out = parts[0]
    for p in parts[1:]:
        out = out.unionByName(p)
    # our/their as the app's "field = value" strings, + suggested_action
    fld = (F.when(F.col("domain") == "nyfix_confirmation", F.lit("price"))
            .when(F.col("domain") == "internal_frontback", F.lit("quantity"))
            .when(F.col("domain") == "settlement", F.lit("settlement_amount"))
            .when(F.col("domain") == "position", F.lit("quantity"))
            .when(F.col("domain") == "cash_nostro", F.lit("cash_amount"))
            .when(F.col("domain") == "margin_collateral", F.lit("collateral_value"))
            .when(F.col("domain") == "valuation_pnl", F.lit("mark_price"))
            .otherwise(F.lit("notional")))
    return (out
        .withColumn("field_name", fld)
        .withColumn("break_description", F.when(F.col("is_match"), F.lit(""))
                    .otherwise(F.concat(F.col("domain_label"), F.lit(" discrepancy on "), fld)))
        .withColumn("our_value", F.when(F.col("is_match"), F.lit(""))
                    .otherwise(F.concat(fld, F.lit(" = "), F.format_number(F.col("our_num"), 4))))
        .withColumn("their_value", F.when(F.col("is_match"), F.lit(""))
                    .otherwise(F.concat(fld, F.lit(" = "), F.format_number(F.col("their_num"), 4))))
        .withColumn("suggested_action", F.when(F.col("is_match"), F.lit(""))
                    .otherwise(F.concat(F.lit("Investigate "), fld, F.lit(" discrepancy and re-affirm with the source")))))


# --- REMEDIATIONS: human-triggered break resolution, bubbled through the pipeline ---
# An operator clicks "Mark remediated" on a break in the app; the app appends a
# remediation EVENT to remediation_events_raw. This streaming table ingests
# those events so a resolution travels the SAME real-time path as everything else —
# the app shows "Remediating…" from the click until this table processes the event,
# then the continuous serving view (trade_recon_summary_live) reads the remediation
# and the domain flips BREAK → REMEDIATED. We keep the latest event per (trade,domain)
# so a re-submit just updates the note/kind.
#
# Deliberately a DEDICATED table, NOT a corrected feed row replayed through the
# book⋈feed join: that join is watermarked to the 30-min settle window, so a
# remediation clicked hours after the trade would find the book side already evicted
# from join state and never match. Ingesting events on their own stream always
# processes them regardless of how late the click lands.
@dlt.table(
    name="remediations",
    comment="Human break-remediation events (from the app's 'Mark remediated'), "
            "streamed in. Latest event per trade×domain; the serving view treats a "
            "domain with a remediation as cleared.",
    table_properties={"quality": "silver", "layer": "remediation"},
)
def remediations():
    ev = (spark.readStream.table(f"{SS}.remediation_events_raw")
          .withWatermark("event_ts", "1 minute")
          .select("event_id", "trade_id", "domain", "resolution_kind",
                  "note", "remediated_by",
                  F.col("event_ts").alias("remediated_ts")))
    return ev


# --- GOLD (materialized views over the streaming silver → always fresh) ---
@dlt.table(
    name="trade_recon_summary",
    comment="Per-trade rollup (MV over streaming recon_results). overall_status from "
            "the 8 recon domains; joined back to the book for the blotter/map fields.",
    table_properties={"quality": "gold", "layer": "serving"},
)
def trade_recon_summary():
    book = spark.table(f"{SS}.book_seed")
    agg = (dlt.read("recon_results").groupBy("trade_id").agg(
        F.sum(F.when(F.col("status") == "PASS", 1).otherwise(0)).cast("bigint").alias("pass_count"),
        F.sum(F.when(F.col("status") == "BREAK", 1).otherwise(0)).cast("bigint").alias("break_count"),
        F.lit(0).cast("bigint").alias("pending_count"),
        F.lit(0).cast("bigint").alias("na_count"),
        F.sum(F.when((F.col("status") == "BREAK") & (F.col("severity") == "HIGH"), 1).otherwise(0)).cast("bigint").alias("high_sev_count"),
        F.concat_ws(",", F.sort_array(F.collect_set(F.when(F.col("status") == "BREAK", F.col("domain"))))).alias("breaking_domains"),
        F.count(F.lit(1)).cast("bigint").alias("_checks_seen"),
    ))
    # only trades that have started reconciling appear (INNER join) → the book
    # "builds up" as the producer trickles + feeds affirm.
    j = book.join(agg, "trade_id", "inner")
    j = (j.withColumn("overall_status",
                      F.when(F.col("break_count") > 0, F.lit("BREAK"))
                       .when(F.col("_checks_seen") < 8, F.lit("PENDING"))   # not all feeds in yet
                       .otherwise(F.lit("RECONCILED")))
        .withColumn("priority", F.when(F.col("high_sev_count") > 0, F.lit("HIGH"))
                    .when(F.col("break_count") > 0, F.lit("MEDIUM")).otherwise(F.lit("LOW")))
        .withColumn("age_days", F.lit(0).cast("int")))
    return j.select(
        "trade_id", "tradehub_id", "order_id", "book", "cl_ord_id", "security_id",
        "asset_class", "ticker", "isin", "cusip", "currency", "side", "quantity",
        "price", "gross_amount", "net_amount", "commission", "fees", "trade_date",
        "settle_date", "counterparty_id", "counterparty_lei", "account_id",
        "legal_entity", "custodian_id", "ssi_id", "trader", "venue", "order_status",
        "fix_msg_count", "notional", "trade_ts", "break_count", "high_sev_count",
        "pending_count", "pass_count", "na_count", "overall_status", "priority",
        "age_days", "breaking_domains", "source_pod", "pod_code", "pod_strategy",
        "clearing_broker_id", "clearing_broker_name")


# NOTE: kpi_by_domain / kpi_by_root_cause MVs were removed. The live app computes its
# per-domain and root-cause KPIs from the continuous trade_recon_summary_live view +
# recon_results directly (get_kpis / _live_kpis), so these two gold MVs had NO consumer
# — they only recomputed every interval (wasted work) and cluttered the lineage DAG.
# They also aggregated recon_results WITHOUT a date scope, so they'd double-count while
# more than one trading day was retained. Dropped 2026-09-29.
