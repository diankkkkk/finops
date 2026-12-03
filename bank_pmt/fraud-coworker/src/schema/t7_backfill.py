"""Job t7_backfill (FR-15): rewrites rows written before the T7-safe writers (src/common/t7safe.py) in the tables
that are not append-only, so T7 scans them under the full rule. Run once by the deployer after the writer
deploy, with the feed stopped. Idempotent: a second run finds nothing to change.

- fraud.segment_metrics.metrics_run_id: sm-1010924097477395 -> sm-1_010_924_097_477_395.
- fraud_ops.feed_event.simulator_run_id and event_id: the raw Jobs run id -> job-1_045_062_821_326_628 (the event_id keeps
  its -seq suffix).
- fraud_ops.injector_pick.picked_by_run_id: the raw run id -> job-...
- fraud_ops.gate_run.metrics JSON: a raw "attempt_run_id": <Jobs run id> (written by gate_t5_press before 10/24) -> the
  quoted job-... form (freeze sweep, FREEZE-CANDIDATE-b703691.md).
- request, response and context JSON in fraud_ops.feed_event and fraud_ops.injector_pick: every float cut to 6 decimals (the
  writers round to 6; cutting the 7th and later digits moves a value by less than 1e-6, and no reader compares
  these floats exactly: the injector check compares recommendation, routing version, segment and source).

fraud_ops.routing_proposal and fraud_ops.routing_change_audit are delta.appendOnly and are not touched: T7 reads their pre-fix
rows under the legacy rules in src/gates/t7_pan_scan.py. The OTel log tables are platform-owned and not rewritten.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.common import t7safe  # noqa: E402

LONG_FLOAT_RE = "([0-9][.][0-9]{6})[0-9]+"
JSON_COLUMNS = {("fraud_ops", "feed_event"): ("request", "response", "context"),
                ("fraud_ops", "injector_pick"): ("request", "response", "context"),
                # gate_t4_live before 10/28 wrote full-precision floats into its mismatch text (go/fins-demo T7).
                ("fraud_ops", "gate_run"): ("metrics",)}
# (schema, table, id column, how the new value is built from the old)
ID_COLUMNS = (("fraud", "segment_metrics", "metrics_run_id", "grouped"),
              ("fraud_ops", "feed_event", "simulator_run_id", "run_ref"),
              ("fraud_ops", "injector_pick", "picked_by_run_id", "run_ref"))


def new_id(old, how):
    """The T7-safe form of one stored id; None when it is already safe."""
    s = str(old)
    if not t7safe.LONG_RUN.search(s):
        return None
    return t7safe.run_ref(s) if how == "run_ref" and s.isdigit() else t7safe.group_long_runs(s)


def id_mapping(values, how):
    """{old: new} for the stored ids that still carry a 13+ digit run."""
    return {v: n for v in values if v is not None for n in [new_id(v, how)] if n is not None}


def lit(s):
    return "'" + str(s).replace("\\", "\\\\").replace("'", "\\'") + "'"


def id_updates(table, column, mapping):
    """One UPDATE per old id (few distinct run ids per table). feed_event's event_id is old + '-seq'."""
    out = []
    for old, new in sorted(mapping.items()):
        sets = [f"`{column}` = {lit(new)}"]
        if table.endswith("`feed_event`") and column == "simulator_run_id":
            sets.append(f"event_id = concat({lit(new)}, substring(event_id, {len(old) + 1}))")
        cond = f"`{column}` = {lit(old)}"
        if table.endswith("`feed_event`") and column == "simulator_run_id":
            cond += f" AND startswith(event_id, {lit(old)})"
        out.append(f"UPDATE {table} SET {', '.join(sets)} WHERE {cond}")
    return out


ATTEMPT_ID_RE = '"attempt_run_id": ?([0-9]{13,})(?![0-9])'


def attempt_id_updates(table, old_ids):
    """One UPDATE per raw attempt run id inside fraud_ops.gate_run.metrics JSON: the bare number becomes the quoted
    job-... string the press now writes. Idempotent: a grouped id no longer matches."""
    out = []
    for old in sorted({str(i) for i in old_ids if i}):
        pat = f'"attempt_run_id": ?{old}(?![0-9])'
        out.append(f"UPDATE {table} SET metrics = regexp_replace(metrics, {lit(pat)}, "
                   f"{lit(chr(34) + 'attempt_run_id' + chr(34) + ': ' + chr(34) + t7safe.run_ref(old) + chr(34))}) "
                   f"WHERE metrics RLIKE {lit(pat)}")
    return out


def float_update(table, columns):
    sets = ", ".join(f"`{c}` = regexp_replace(`{c}`, {lit(LONG_FLOAT_RE)}, '$1')" for c in columns)
    where = " OR ".join(f"`{c}` RLIKE {lit(LONG_FLOAT_RE)}" for c in columns)
    return f"UPDATE {table} SET {sets} WHERE {where}"


def main():
    from src.common import config
    ap = config.parser(__doc__)
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    from pyspark.sql import SparkSession
    spark = SparkSession.builder.getOrCreate()
    report = {}
    for schema, name, column, how in ID_COLUMNS:
        table = config.table(catalog, schema, name)
        values = [r[0] for r in spark.sql(f"SELECT DISTINCT `{column}` FROM {table}").collect()]
        mapping = id_mapping(values, how)
        for stmt in id_updates(table, column, mapping):
            spark.sql(stmt)
        report[f"{schema}.{name}.{column}"] = len(mapping)
    gate_run = config.table(catalog, "fraud_ops", "gate_run")
    ids = [r[0] for r in spark.sql(f"SELECT DISTINCT regexp_extract(metrics, {lit(ATTEMPT_ID_RE)}, 1) FROM {gate_run} "
                                   f"WHERE metrics RLIKE {lit(ATTEMPT_ID_RE)}").collect()]
    for stmt in attempt_id_updates(gate_run, ids):
        spark.sql(stmt)
    report["fraud_ops.gate_run.metrics attempt_run_id"] = len([i for i in ids if i])
    for (schema, name), columns in JSON_COLUMNS.items():
        table = config.table(catalog, schema, name)
        before = spark.sql(f"SELECT count(*) FROM {table} WHERE "
                           + " OR ".join(f"`{c}` RLIKE {lit(LONG_FLOAT_RE)}" for c in columns)).collect()[0][0]
        if before:
            spark.sql(float_update(table, columns))
        report[f"{schema}.{name} json floats"] = int(before)
    print(f"T7_BACKFILL {report}")


if __name__ == "__main__":
    main()
