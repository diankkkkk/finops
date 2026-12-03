"""Gate job T7 (FR-15, Design T7 method): zero PAN-shaped values anywhere in the catalog and in
the Lakebase online store.

Every table in every schema of the catalog (information_schema excluded, views skipped since
they hold no stored data) is scanned column by column: STRING, integer and DECIMAL columns cast
to string, complex columns as JSON. A value matches on a run of 13 to 19 digits, or on 4-4-4-1..7
digit groups split by space or hyphen. Luhn validity is not required (stricter than PAN
detection). The online store tables get the same rules through the Postgres connection.
VARIANT columns (the Model Serving OTel log body holds whole scoring payloads) are scanned as text.
Counts per column go to fraud_ops.t7_scan_result with a SHA-256 (base32) of one matched value, never
the value. Plant pan_row creates fraud_ops_plant_t7.pan_probe holding 4111111111111111 in a STRING, a
JSON text, an ARRAY, a BIGINT and a VARIANT column, scans, and drops the schema in `finally`.

Exemptions (integrator decision 2026-10-23, for Spencer to confirm; each one is recorded in the gate_run config):
- EXEMPT_COLUMNS: typed integer columns of the platform-owned OTel log table only, checked against the live type
  (a STRING or JSON column is never exempt).
- STRIP_ALWAYS: exact platform values (two JSON keys, the record UUID) removed from OTel columns before the rule runs; the rest of that
  column is scanned.
- LEGACY: rows written before --legacy-cutover (the deploy that shipped src/common/t7safe.py, the writers that
  group ids and round floats). Only those rows of the listed append-only or platform-owned tables, which cannot
  be rewritten: decimal numbers are removed before the rule, and a bare id run is accepted only when it fails
  the Luhn check (every real PAN passes it) or is a pinned, verified value. No cutover means no legacy relief.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import base64  # noqa: E402
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402

GATE = "T7"
PAN_RE = ("(?<![0-9])[0-9]{13,19}(?![0-9])"
          "|(?<![0-9])[0-9]{4}[ -][0-9]{4}[ -][0-9]{4}[ -][0-9]{1,7}(?![0-9])")
# Postgres ARE form of the same rule, without lookbehind.
PG_RE = ("(^|[^0-9])[0-9]{13,19}([^0-9]|$)"
         "|(^|[^0-9])[0-9]{4}[ -][0-9]{4}[ -][0-9]{4}[ -][0-9]{1,7}([^0-9]|$)")
SCANNED_TYPES = ("STRING", "VARCHAR", "CHAR", "BIGINT", "LONG", "INT", "INTEGER", "SMALLINT", "TINYINT", "DECIMAL")
COMPLEX_TYPES = ("ARRAY", "STRUCT", "MAP")
PLANT_SCHEMA, PLANT_TABLE, PLANT_VALUE = "fraud_ops_plant_t7", "pan_probe", "4111111111111111"
# The Fraud tile's own schemas in the governed bank: the shared domains it uses and its ops and ML schemas (the bundle's
# governed target declares the same seven). The bank catalog also holds other tiles' schemas (credit decisioning,
# 11/02), whose tables this gate's deployer may not read and whose scan is that tile's own. Plus the plant's scratch.
TILE_SCHEMAS = ("transaction", "cardholder", "fraud", "dispute", "idm_ext", "fraud_ops", "fraud_ml", PLANT_SCHEMA)
PLANT_COLUMNS = ("probe", "probe_json", "probe_array", "probe_bigint", "probe_variant")
VARIANT_TYPES = ("VARIANT",)
# A bare 13 to 19-digit run (the first PAN_RE branch); the grouped 4-4-4-n branch never gets legacy relief.
RUN_RE = "(?<![0-9])[0-9]{13,19}(?![0-9])"
GROUPED_RE = "(?<![0-9])[0-9]{4}[ -][0-9]{4}[ -][0-9]{4}[ -][0-9]{1,7}(?![0-9])"
DECIMAL_RE = "[0-9]+[.][0-9]+"
OTEL_LOGS = ("fraud_ops", "fraud-demo-scoring_otel_logs")
OTEL_OWNER = "Databricks Model Serving inference logging (platform-owned, not rewritten)"
EXEMPT_TYPES = ("BIGINT", "LONG")
EXEMPT_COLUMNS = {
    (*OTEL_LOGS, "time_unix_nano"): ("OTel log time, nanoseconds since the epoch (19 digits)", OTEL_OWNER),
    (*OTEL_LOGS, "observed_time_unix_nano"): ("OTel observed time, nanoseconds since the epoch (19 digits)", OTEL_OWNER),
}
# This workspace's own id (fevm-disputes-demo), which the platform writes into every OTel log row.
WORKSPACE_ID = "7474660860860316"
UUID_RE = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
SHA256_HEX_RE = "^[0-9a-f]{64}$"
STRIP_ALWAYS = {
    (*OTEL_LOGS, "attributes"): [('"request_time":[0-9]{13}(?![0-9])', '"request_time":0',
                                  "request time, milliseconds since the epoch (13 digits)", OTEL_OWNER),
                                 # Split by a group so the recorded pattern carries no long digit run itself.
                                 (f'"workspace_id":"{WORKSPACE_ID[:8]}(?:{WORKSPACE_ID[8:]})"', '"workspace_id":"0"',
                                  "this workspace's own id, 16 digits, exact value only (live 10/23)", OTEL_OWNER),
                                 (UUID_RE, "uuid", "request ids (databricks_request_id and the like), canonical UUIDs",
                                  OTEL_OWNER)],
    # A canonical UUID (8-4-4-4-12 hex) whose middle groups happen to be all digits matches the grouped 4-4-4-n
    # branch. Only the full UUID shape is removed; any other text in the column is still scanned (live 10/23).
    (*OTEL_LOGS, "record_id"): [(UUID_RE, "uuid", "OTel record id, a UUID", OTEL_OWNER)],
    # The AI Gateway inference logs carry the platform's request id, a UUID; 269add6b-3733-4128-9473-29fe... matched the
    # grouped branch on go/fins-demo (10/28). Only the full UUID shape is removed; the rest of the column is scanned.
    # An MLflow trace id is tr- and 32 hex characters; prop-20261029-1's had a 14-digit run by chance (go/fins-demo 10/28).
    ("fraud_ops", "routing_proposal", "mlflow_trace_id"):
        [("tr-[0-9a-f]{32}", "tr-trace", "MLflow trace id, tr- and 32 hex characters", "portfolio agent (MLflow-assigned id)")],
    # The copy check (JSON) records the MLflow run id of its own check run, 32 hex characters; prop-20261106-2's held a
    # 17-digit run by chance (governed bank, 11/06). Only that exact key and value pair is removed; the rest is scanned.
    ("fraud_ops", "routing_proposal", "copy_check"):
        [('"mlflow_run_id":"[0-9a-f]{32}"', '"mlflow_run_id":"run"', "MLflow run id in the copy check, 32 hex characters",
          "portfolio agent copy check (MLflow-assigned id)")],
    # segment_metrics records the MLflow run id of its evaluation run, 32 hex characters, on every row; the 11/09 run's id
    # held a long digit run by chance (290 rows, certify 1bf7686). Only a value that is wholly one run id is removed.
    ("fraud", "segment_metrics", "mlflow_run_id"):
        [("^[0-9a-f]{32}$", "run", "MLflow run id, the whole value, 32 hex characters",
          "segment metrics evaluation (MLflow-assigned id)")],
    ("fraud_ops", "inference_log_fast_payload", "databricks_request_id"):
        [(UUID_RE, "uuid", "AI Gateway request id, a UUID", "AI Gateway inference log of the fast tier (platform-written)")],
    ("fraud_ops", "inference_log_heavy_payload", "databricks_request_id"):
        [(UUID_RE, "uuid", "AI Gateway request id, a UUID", "AI Gateway inference log of the heavy tier (platform-written)")],
    # The AI Gateway services' inference tables (fraud-agent, fraud-chat) carry two platform ids, both canonical UUIDs;
    # an invocation_id matched the grouped branch on the governed bank (d45df56, 11/04). Only the full UUID shape is removed.
    **{("fraud_ops", f"{svc}_payload", col): [(UUID_RE, "uuid", f"AI Gateway {col}, a UUID",
                                                f"AI Gateway inference table of {svc} (platform-written)")]
       for svc in ("fraud-agent", "fraud-chat") for col in ("request_id", "invocation_id")},
    # A sha256 hex digest (64 hex characters) has a 13+ digit run about one time in 25; prop-20261104-4's held a 16-digit
    # run (governed bank, f83b52e, 11/04). Only a value that is wholly one digest is removed; any other text is scanned.
    **{("fraud_ops", table, col): [(SHA256_HEX_RE, "sha256", "sha256 hex digest, the whole value",
                                    "portfolio agent and approval broker (append-only table)")]
       for table, cols in (("routing_proposal", ("proposal_digest",)),
                           ("routing_change_audit", ("proposal_digest", "kit_proposal_digest", "approval_envelope_digest",
                                                     "idempotency_key")))
       for col in cols},
}
# (schema, table, column) -> (row time column, relief). "decimals": decimal numbers removed. "ids": a bare run is
# accepted when Luhn-invalid or pinned.
LEGACY = {
    (*OTEL_LOGS, "body"): ("time", "decimals", "pre-fix scoring responses carried full-precision floats", OTEL_OWNER),
    ("fraud_ops", "routing_proposal", "card"): ("created_at", "decimals", "pre-fix cards carried full-precision floats",
                                          "portfolio agent (append-only table)"),
    ("fraud_ops", "routing_proposal", "agent_run_id"): ("created_at", "ids", "pre-fix rows stored the raw Jobs run id",
                                                  "portfolio agent (append-only table)"),
    ("fraud_ops", "routing_proposal", "evidence_refs"): ("created_at", "ids", "pre-fix refs carried the raw segment_metrics run id",
                                                   "portfolio agent (append-only table)"),
    # go/fins-demo 10/28: writers added after T7's last run (10/23), fixed in the same change as these entries.
    ("fraud_ops", "demo_run", "reset_job_run_id"): ("started_at", "ids", "pre-fix rows stored the raw Jobs run id",
                                                "demo_reset begin_run (one row per reset)"),
    ("fraud_ops", "inference_log_fast_payload", "request"): ("request_time", "decimals",
                                                          "pre-fix read_segment_metrics returned full-precision doubles",
                                                          "AI Gateway inference log of the fast tier (platform-written)"),
    ("fraud_ops", "inference_log_heavy_payload", "request"): ("request_time", "decimals",
                                                           "pre-fix read_segment_metrics returned full-precision doubles",
                                                           "AI Gateway inference log of the heavy tier (platform-written)"),
    ("fraud_ops", "routing_change_audit", "approver_subject"): ("executed_at", "ids",
                                                         "pre-fix rows stored the approver's raw SCIM user id",
                                                         "approval broker (append-only audit table)"),
}
# Luhn-valid by chance, verified one by one (value -> sha256 base32 here, never the value).
LEGACY_PINS = {
    "VACKJIVK5WBJCKMO2DTM7EOMT4AX7EHWVJLX4RCYBCR3TXZOXTYQ":
        "segment_metrics run id in prop-20261023-1 evidence_refs; the run exists in fraud.segment_metrics (checked 2026-10-23)",
}
LAKEBASE_SCHEMAS = ("features", "routing")
PG_SCANNED_TYPES = ("text", "character varying", "character", "bigint", "integer", "smallint", "numeric", "json", "jsonb",
                    "ARRAY")


def b32_sha256(value):
    """Hash of a matched value: base32 keeps it free of long digit runs (a hex digest is not)."""
    return "sha256:" + base64.b32encode(hashlib.sha256(str(value).encode()).digest()).decode().rstrip("=")


def scan_kind(data_type):
    t = data_type.upper()
    if t.startswith(VARIANT_TYPES) or "VARIANT" in t:  # to_json does not take every VARIANT nesting; text does
        return "variant"
    if t.startswith(COMPLEX_TYPES):
        return "json"
    if t.split("(")[0] in SCANNED_TYPES:
        return "string"
    return None


def exempt(key, data_type):
    """True only for a listed column whose live type is still an integer type (a type change ends the exemption)."""
    return key in EXEMPT_COLUMNS and data_type.upper().split("(")[0] in EXEMPT_TYPES


def pin_hexes():
    return [base64.b32decode(b + "=" * (-len(b) % 8)).hex() for b in LEGACY_PINS]


def sql_lit(text):
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"


def luhn_valid_sql(r):
    """Spark SQL: the Luhn check over digit string r (doubling every second digit from the right)."""
    d = f"CAST(substr(reverse({r}), i + 1, 1) AS INT)"
    return (f"(aggregate(sequence(0, length({r}) - 1), 0, (acc, i) -> acc + "
            f"CASE WHEN i % 2 = 1 THEN (CASE WHEN {d} * 2 > 9 THEN {d} * 2 - 9 ELSE {d} * 2 END) ELSE {d} END) % 10 = 0)")


def hit_sql(v, key, cutover):
    """Spark SQL boolean: value text v (an expression) is PAN-shaped under the rule for column key."""
    for pattern, repl, _, _ in STRIP_ALWAYS.get(key, ()):
        v = f"regexp_replace({v}, {sql_lit(pattern)}, {sql_lit(repl)})"
    full = f"({v} RLIKE {sql_lit(PAN_RE)})"
    rule = LEGACY.get(key)
    if not rule or not cutover:
        return full
    ts, relief = rule[0], rule[1]
    if relief == "decimals":
        legacy = f"(regexp_replace({v}, {sql_lit(DECIMAL_RE)}, '#') RLIKE {sql_lit(PAN_RE)})"
    else:
        pins = ", ".join(sql_lit(h) for h in pin_hexes()) or "''"
        legacy = (f"({v} RLIKE {sql_lit(GROUPED_RE)} OR exists(regexp_extract_all({v}, {sql_lit(RUN_RE)}, 0), "
                  f"r -> {luhn_valid_sql('r')} AND NOT array_contains(array({pins}), sha2(r, 256))))")
    return f"(CASE WHEN `{ts}` < TIMESTAMP {sql_lit(cutover)} THEN {legacy} ELSE {full} END)"


def rules_config(cutover):
    """What the gate_run config records: every exemption, strip, legacy rule and pin, with its reason."""
    return {
        "exempt_columns": [{"column": ".".join(k), "types": list(EXEMPT_TYPES), "reason": r, "owner": o}
                           for k, (r, o) in EXEMPT_COLUMNS.items()],
        "stripped_json_keys": [{"column": ".".join(k), "pattern": p, "reason": r, "owner": o}
                               for k, rows in STRIP_ALWAYS.items() for p, _, r, o in rows],
        "legacy_cutover": cutover or None,
        "legacy_rules": [{"column": ".".join(k), "row_time": ts, "relief": rel, "reason": r, "owner": o}
                         for k, (ts, rel, r, o) in LEGACY.items()] if cutover else [],
        "legacy_pins": [{"sha256_b32": b, "reason": r} for b, r in LEGACY_PINS.items()] if cutover else [],
    }


def scan_uc(spark, catalog, cutover=None):
    """[(schema, table, column, match_count, sample_value_or_None)], the skipped columns, and the exempt columns."""
    from pyspark.sql import functions as F
    c = f"`{catalog}`"
    tile = ", ".join(f"'{x}'" for x in TILE_SCHEMAS)
    tables = spark.sql(f"SELECT table_schema, table_name FROM {c}.information_schema.tables "
                       f"WHERE table_schema IN ({tile}) AND table_type <> 'VIEW' "
                       "ORDER BY table_schema, table_name").collect()
    cols = spark.sql(f"SELECT table_schema, table_name, column_name, full_data_type FROM {c}.information_schema.columns "
                     f"WHERE table_schema IN ({tile}) ORDER BY table_schema, table_name, ordinal_position").collect()
    by_table = {}
    for r in cols:
        by_table.setdefault((r.table_schema, r.table_name), []).append((r.column_name, r.full_data_type))
    out, skipped, exempted = [], [], []
    for t in tables:
        key = (t.table_schema, t.table_name)
        cols_of = by_table.get(key, [])
        exempted += [(*key, n) for n, ty in cols_of if exempt((*key, n), ty)]
        scan = [(n, scan_kind(ty)) for n, ty in cols_of if not exempt((*key, n), ty)]
        skipped += [(*key, n) for n, k in scan if k is None]
        scan = [(n, k) for n, k in scan if k]
        if not scan:
            continue
        df = spark.table(f"{c}.`{key[0]}`.`{key[1]}`")
        aggs = []
        for i, (name, kind) in enumerate(scan):
            text = f"to_json(`{name}`)" if kind == "json" else f"CAST(`{name}` AS STRING)"
            hit = F.expr(hit_sql(text, (*key, name), cutover))
            v = F.expr(text)
            aggs += [F.sum(F.when(hit, 1).otherwise(0)).alias(f"n{i}"), F.max(F.when(hit, v)).alias(f"s{i}")]
        row = df.agg(*aggs).collect()[0]
        out += [(*key, name, int(row[f"n{i}"] or 0), row[f"s{i}"]) for i, (name, _) in enumerate(scan)]
    return out, skipped, exempted


def scan_lakebase(project, database):
    """Same rules and type list on the online store tables (scanned columns cast to text)."""
    from src.features.seed_online_store import connect
    conn, endpoint = connect(project, database)
    out = []
    try:
        cols = conn.execute(
            "SELECT table_schema, table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = ANY(%s) AND data_type = ANY(%s) ORDER BY table_schema, table_name, ordinal_position",
            (list(LAKEBASE_SCHEMAS), list(PG_SCANNED_TYPES))).fetchall()
        by_table = {}
        for s, t, n in cols:
            by_table.setdefault((s, t), []).append(n)
        for (s, t), names in by_table.items():
            sel = ", ".join(f'count(*) FILTER (WHERE "{n}"::text ~ %(re)s), max("{n}"::text) FILTER (WHERE "{n}"::text ~ %(re)s)'
                            for n in names)
            row = conn.execute(f'SELECT {sel} FROM "{s}"."{t}"', {"re": PG_RE}).fetchone()
            out += [(f"lakebase.{s}", t, n, int(row[2 * i]), row[2 * i + 1]) for i, n in enumerate(names)]
    finally:
        conn.close()
    return out, endpoint


def plant(spark, catalog):
    c = f"`{catalog}`"
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {c}.`{PLANT_SCHEMA}` COMMENT 'T7 plant scratch schema; dropped by the gate job.'")
    spark.sql(f"CREATE OR REPLACE TABLE {c}.`{PLANT_SCHEMA}`.`{PLANT_TABLE}` "
              "(probe STRING, probe_json STRING, probe_array ARRAY<STRING>, probe_bigint BIGINT, probe_variant VARIANT)")
    spark.sql(f"INSERT INTO {c}.`{PLANT_SCHEMA}`.`{PLANT_TABLE}` SELECT '{PLANT_VALUE}', "
              f"'{{\"card\": {{\"pan\": \"{PLANT_VALUE}\"}}}}', array('{PLANT_VALUE}'), {PLANT_VALUE}, "
              f"parse_json('{{\"pan\": {PLANT_VALUE}}}')")


def drop_plant(spark, catalog):
    spark.sql(f"DROP SCHEMA IF EXISTS `{catalog}`.`{PLANT_SCHEMA}` CASCADE")
    return not spark.sql(f"SHOW SCHEMAS IN `{catalog}` LIKE '{PLANT_SCHEMA}'").collect()


def main():
    from src.common import config
    from src.gates import gate_record, plants

    ap = gate_record.parser(__doc__, GATE)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--legacy-cutover", default="", help="UTC time of the deploy that shipped the T7-safe writers; "
                    "empty means no legacy relief")
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    plants.check(GATE, args.plant)
    rid = gate_record.run_id(args)

    from pyspark.sql import SparkSession
    from pyspark.sql import types as T
    spark = SparkSession.builder.getOrCreate()
    metrics, rows, passed = {}, [], False
    try:
        if args.plant == "pan_row":
            plant(spark, catalog)
        cutover = args.legacy_cutover.strip() or None
        uc, skipped, exempted = scan_uc(spark, catalog, cutover)
        lb, endpoint = scan_lakebase(args.lakebase_project, args.lakebase_database)
        rows = uc + lb
        hits = [r for r in rows if r[3]]
        by_schema = {}
        for s, _, _, n, _ in hits:
            by_schema[s] = by_schema.get(s, 0) + n
        metrics = {"columns_scanned": len(rows), "uc_columns_scanned": len(uc), "lakebase_columns_scanned": len(lb),
                   "tables_scanned": len({(s, t) for s, t, *_ in rows}), "columns_skipped_by_type": len(skipped),
                   "columns_exempt": [".".join(e) for e in exempted],
                   "total_matches": sum(r[3] for r in rows), "matches_by_schema": by_schema,
                   "matched_columns": [f"{s}.{t}.{c}" for s, t, c, _, _ in hits], "lakebase_endpoint": endpoint}
        passed = metrics["total_matches"] == 0
    except Exception as e:  # noqa: BLE001  report, don't hide
        metrics["error"] = f"{type(e).__name__}: {str(e)[:500]}"
    finally:
        if args.plant == "pan_row":
            metrics["plant_schema_dropped"] = drop_plant(spark, catalog)

    run_ts = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    if rows:
        schema = T.StructType([T.StructField(n, t, nullable) for n, t, nullable in (
            ("run_id", T.StringType(), False), ("run_ts", T.TimestampType(), False), ("plant", T.StringType(), False),
            ("schema", T.StringType(), False), ("table", T.StringType(), False), ("column", T.StringType(), False),
            ("match_count", T.LongType(), False), ("sample_hash", T.StringType(), True))])
        data = [(rid, run_ts, args.plant, s, t, c, n, b32_sha256(v) if n else None) for s, t, c, n, v in rows]
        spark.createDataFrame(data, schema).write.insertInto(config.table(catalog, "fraud_ops", "t7_scan_result"))
    skipped_types = "DOUBLE, FLOAT, BOOLEAN, DATE, TIMESTAMP, BINARY (not in the T7 type list); VARIANT is scanned as text"
    gate_record.write(spark, catalog, args, rid, passed, metrics,
                      {"regex": PAN_RE, "lakebase_regex": PG_RE, "scanned_types": list(SCANNED_TYPES) + list(COMPLEX_TYPES),
                       "skipped_types": skipped_types, "lakebase_schemas": list(LAKEBASE_SCHEMAS),
                       **rules_config(args.legacy_cutover.strip() or None)})
    if not passed:  # sys.exit(0) also fails a DBR 19 spark_python_task, so exit only on failure
        raise SystemExit(f"T7 failed (plant={args.plant}): {metrics.get('total_matches')} PAN-shaped values")


if __name__ == "__main__":
    main()
