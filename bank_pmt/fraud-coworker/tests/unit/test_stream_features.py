"""F4 stream contract, offline (prd_f4.md FR-F4-2, FR-F4-3, FR-F4-6, Q-F4-3): the rows the RTM
stream sends fit features.card_features, ingested_ts is the server's, only the real-time trigger
exists, simulated cards never touch real ones, and the RTM evidence check tells RTM from micro-batch.
"""
import datetime as dt
import re
from pathlib import Path

import pytest

from src.features import definitions as D
from src.features import stream_features as S
from src.features import stream_proof as P

ROOT = Path(__file__).resolve().parents[2]
ONLINE_DDL = ROOT / "src" / "schema" / "lakebase" / "online_store.sql"
STREAM_DDL = ROOT / "src" / "features" / "stream_online_store.sql"
STREAM_FILES = sorted((ROOT / "src" / "features").glob("stream_*.py"))
PG_TO_SPARK = {"BIGINT": "BIGINT", "INTEGER": "INT", "DOUBLE PRECISION": "DOUBLE", "TIMESTAMPTZ": "TIMESTAMP", "TEXT": "STRING"}
# Native sink options (databricks-spark-structured-streaming, lakebase-sink-python.md); any other key
# fails the query with JDBC_STREAMING_SINK_INVALID_OPTIONS.
SINK_OPTIONS = {"endpoint", "dbtable", "database", "upsertkey", "batchsize", "batchinterval", "checkpointLocation"}
# Gate 0 preflight, DBR 19.9 RTM run (preflight/results-2026-10-19.json): one 1 minute real-time batch.
GATE0_RTM_PROGRESS = {"numInputRows": 14175, "durationMs": {"addBatch": 62496, "queryPlanning": 8185,
                                                            "triggerExecution": 71225, "walCommit": 81}}


def card_features_ddl():
    body = re.search(r"CREATE TABLE IF NOT EXISTS features\.card_features \((.*?)\n\);", ONLINE_DDL.read_text(), re.S).group(1)
    cols = {}
    for line in body.strip().splitlines():
        m = re.match(r"\s*(\w+) (BIGINT|INTEGER|DOUBLE PRECISION|TIMESTAMPTZ|TEXT)(.*)", line)
        cols[m.group(1)] = (m.group(2), "NOT NULL" in m.group(3) or "PRIMARY KEY" in m.group(3))
    return cols


def alias(expr):
    return expr.rsplit(" AS ", 1)[1] if " AS " in expr else expr


def test_card_rows_fill_every_not_null_column_with_its_ddl_type():
    ddl = card_features_ddl()
    exprs = S.card_row_exprs()
    assert [alias(e) for e in exprs] == S.SINK_COLUMNS
    assert set(S.SINK_COLUMNS) <= set(ddl)
    not_null = {c for c, (_, required) in ddl.items() if required}
    assert not_null <= set(S.SINK_COLUMNS), not_null - set(S.SINK_COLUMNS)  # NOT NULL is checked before ON CONFLICT
    for expr in exprs:
        col = alias(expr)
        assert expr.startswith("CAST(") or col == "feature_source", expr
        if expr.startswith("CAST("):
            assert expr.endswith(f" AS {PG_TO_SPARK[ddl[col][0]]}) AS {col}"), expr


def test_stream_updates_velocity_fields_and_batch_only_fields_keep_defaults():
    exprs = {alias(e): e for e in S.card_row_exprs()}
    assert set(S.STREAM_FIELDS) | set(S.BATCH_ONLY) == set(D.CARD_STATE)
    assert set(S.BATCH_ONLY) == {"xb_travel_count_30d", "avg_amount_30d", "new_device_7d", "tz_offset_h"}
    for col in S.STREAM_FIELDS:
        assert exprs[col].startswith(f"CAST({col} AS ")
    for col in S.BATCH_ONLY:
        assert exprs[col].startswith(f"CAST({D.DEFAULTS[col]!r} AS ")
    assert exprs["feature_source"] == "'rtm' AS feature_source"
    assert exprs["feature_ts"] == "CAST(event_ts AS TIMESTAMP) AS feature_ts"
    assert S.card_row_exprs("held_ts")[S.SINK_COLUMNS.index("feature_ts")] == "CAST(held_ts AS TIMESTAMP) AS feature_ts"


def test_ingested_ts_is_never_sent_and_is_stamped_by_the_server_clock():
    assert "ingested_ts" not in S.SINK_COLUMNS
    sql = STREAM_DDL.read_text()
    func = re.search(r"FUNCTION features\.stamp_ingested_ts\(\).*?\$\$(.*?)\$\$", sql, re.S).group(1)
    assert "NEW.ingested_ts := clock_timestamp()" in func and "now()" not in func  # now() is the transaction start
    assert re.search(r"BEFORE INSERT OR UPDATE ON features\.card_features\s+FOR EACH ROW", sql)
    # Idempotent: re-run after any table rebuild.
    assert "ADD COLUMN IF NOT EXISTS ingested_ts" in sql and "CREATE OR REPLACE FUNCTION" in sql
    assert "DROP TRIGGER IF EXISTS card_features_ingested_ts" in sql


def test_rate_events_use_reserved_negative_card_ids_and_the_message_schema():
    first, second = S.rate_event_exprs(10_000)
    assert first[0] == "-(1 + value % 10000) AS pan_record_id"  # -1 to -10000; real pan_record_ids are positive
    assert [alias(e) for e in second] == ["pan_record_id", "authorization_id", "event_ts", *S.STREAM_FIELDS]
    assert "timestamp AS event_ts" in first
    # Counts are nested sums of non-negative terms, so 10m <= 1h <= 24h holds by construction.
    assert "c10m + c1h AS txn_count_1h" in second and "c10m + c1h + c24h AS txn_count_24h" in second
    assert P.CLEANUP_SQL.endswith("pan_record_id BETWEEN %s AND -1")


def test_only_the_real_time_trigger_exists_in_f4():
    assert STREAM_FILES, "no stream_* modules"
    for path in STREAM_FILES:
        text = path.read_text()
        assert not re.search(r"\b(processingTime|availableNow|once)\s*=", text), path.name
        for call in re.findall(r"\.trigger\((.*?)\)", text):
            assert call.startswith("realTime="), (path.name, call)


def test_sink_options_are_native_sink_options_with_long_form_interval():
    opts = S.sink_options("fraud-demo-online", "/Volumes/c/fraud_ops/scratch/rtm/x")
    assert set(opts) <= SINK_OPTIONS
    assert opts["endpoint"] == "fraud-demo-online.production"
    assert opts["dbtable"] == "features.card_features" and opts["upsertkey"] == "pan_record_id"
    assert opts["database"] == "fraud_online"
    assert re.fullmatch(r"\d+ (milliseconds|seconds?|minutes?)", opts["batchinterval"])
    assert re.fullmatch(r"\d+ (seconds?|minutes?)", S.BATCH_DURATION)
    assert S.BATCH_DURATION == f"{S.BATCH_DURATION_S // 60} minutes"
    assert S.checkpoint_path("cat", "t6_1").startswith("/Volumes/cat/fraud_ops/scratch/rtm/")


def test_sink_delay_holds_each_row_to_a_deadline_without_accumulating():
    clock = {"now": 100.0}
    slept = []

    def sleep(s):
        slept.append(round(s, 6))
        clock["now"] += s

    events = [dt.datetime.fromtimestamp(t, dt.timezone.utc) for t in (100.0, 100.001, 100.002, 99.0)]
    out = [S.hold_until(e, 2.0, now=lambda: clock["now"], sleep=sleep) for e in events]
    assert out == events  # the row passes unchanged
    assert slept == [2.0, 0.001, 0.001]  # each row leaves at event + 2 s; a late row (99.0) does not sleep


def test_real_time_evidence_tells_rtm_from_micro_batch():
    assert S.real_time_evidence(GATE0_RTM_PROGRESS, 60)["pass"]
    micro = {"numInputRows": 200, "durationMs": {"addBatch": 120, "triggerExecution": 400}}
    assert not S.real_time_evidence(micro, 60)["pass"]
    assert not S.real_time_evidence({**GATE0_RTM_PROGRESS, "numInputRows": 0}, 60)["pass"]
    assert not S.real_time_evidence(GATE0_RTM_PROGRESS, 60, plan="WriteToDataSourceV2\n+- MicroBatchScan rate")["pass"]
    ok = S.real_time_evidence(GATE0_RTM_PROGRESS, 60, plan="WriteToDataSourceV2\n+- RealTimeStreamScan rate")
    assert ok["pass"] and ok["real_time_scan"] and ok["plan_checked"]
    assert not S.real_time_evidence(None, 60)["pass"]


def test_p6a_skips_with_the_prd_note_when_no_keys(capsys):
    result = P.kafka_proof(None, "", "fraud-demo-events", "", "cat")
    assert result == {"skipped": True, "note": "Keys not present; skipping Kafka source proof.", "pass": True}
    assert "Keys not present; skipping Kafka source proof." in capsys.readouterr().out


@pytest.mark.parametrize("readback,ok", [
    ((100, 100, 100, "t0", "t1"), True),
    ((99, 99, 99, "t0", "t1"), False),       # a card never landed
    ((100, 98, 100, "t0", "t1"), False),     # rows not labeled rtm
    ((100, 100, 97, "t0", "t1"), False),     # ingested_ts not from this run's server clock
])
def test_p6b_readback_verdict(readback, ok):
    assert P.sink_readback_verdict(readback, 100)["pass"] is ok


def test_kafka_feature_stream_refuses_until_keys_and_batch_join_exist(monkeypatch):
    monkeypatch.setattr("sys.argv", ["stream_features.py", "--catalog", "c", "--catalog-guard", "c",
                                     "--lakebase-project", "p", "--source", "kafka"])
    with pytest.raises(SystemExit, match="Confluent keys"):
        S.main()
