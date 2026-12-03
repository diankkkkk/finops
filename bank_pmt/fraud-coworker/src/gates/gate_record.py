"""One fraud_ops.gate_run row per gate run (FR-11), written even when the gate fails. Gate jobs exit
non-zero when passed is false; the pytest wrappers assert on the row, not the exit code.
"""
import datetime as dt
import json

from src.common import config
from src.gates import plants


def parser(description, gate_id):
    ap = config.parser(description)
    ap.add_argument("--plant", default=plants.NONE)
    ap.add_argument("--git-sha", required=True)
    ap.add_argument("--run-id", default=None, help="job run id ({{job.run_id}}); a UTC stamp when absent")
    ap.set_defaults(gate_id=gate_id)
    return ap


def run_id(args):
    """Job run ids are 16-digit numbers, which T7 flags as PAN-shaped, so they are stored
    digit-grouped (job-1_052_753_902_744_594); a UTC stamp when run locally."""
    if not args.run_id:
        return dt.datetime.now(dt.timezone.utc).strftime("local-%Y%m%dT%H%M%S")
    return "job-" + f"{int(args.run_id):_}" if args.run_id.isdigit() else args.run_id


def _rounded(v):
    """Floats to 6 decimals before JSON encoding: full-precision floats in JSON strings carry
    13+ digit runs that T7 would match."""
    if isinstance(v, float):
        return round(v, 6)
    if isinstance(v, dict):
        return {k: _rounded(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_rounded(x) for x in v]
    return v


def dumps(v):
    return json.dumps(_rounded(v), sort_keys=True, default=lambda o: _rounded(float(o)) if hasattr(o, "__float__") else str(o))


def write(spark, catalog, args, rid, passed, metrics, cfg):
    from pyspark.sql import types as T
    schema = T.StructType([T.StructField(n, t, False) for n, t in (
        ("gate_id", T.StringType()), ("run_id", T.StringType()), ("run_ts", T.TimestampType()),
        ("git_sha", T.StringType()), ("plant", T.StringType()), ("passed", T.BooleanType()))]
        + [T.StructField("metrics", T.StringType()), T.StructField("config", T.StringType())])
    row = (args.gate_id, rid, dt.datetime.now(dt.timezone.utc).replace(tzinfo=None), args.git_sha, args.plant, bool(passed),
           dumps(metrics), dumps(cfg))
    spark.createDataFrame([row], schema).write.insertInto(config.table(catalog, "fraud_ops", "gate_run"))
    print(f"GATE_RUN {json.dumps({'gate_id': args.gate_id, 'run_id': rid, 'plant': args.plant, 'passed': bool(passed), **metrics}, default=float)}")
