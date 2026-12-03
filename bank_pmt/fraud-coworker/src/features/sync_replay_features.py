"""Job task: point-in-time replay table in Lakebase (gate 2, A19, Spencer).

Copies the test-window rows of fraud_ml.auth_features into features.replay_features, keyed by
authorization_id: the card and account state the batch features held at each authorization, plus
its feature_set_hash. The feed, detail rescoring and the injector send replay_ref = authorization_id,
and the endpoint scores those requests with this state, so a recorded authorization scores live
exactly as it scored in batch (tests/gates/test_replay_parity.py).

TRUNCATE and COPY in one transaction: the table is never dropped, so the scoring SP's SELECT grant
(src/schema/grants/gate2_lakebase_grants.sql, SELECT ON ALL TABLES IN SCHEMA features) survives a
re-sync. The OAuth database credential is minted at job start and never written out.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import json  # noqa: E402

import pandas as pd  # noqa: E402

from src.common import config  # noqa: E402
from src.features import definitions as D  # noqa: E402
from src.features.online_writer import _copy  # noqa: E402
from src.serving.feature_provider import REPLAY_COLS  # noqa: E402

DDL = ROOT / "src" / "schema" / "lakebase" / "replay_features.sql"
TABLE = "features.replay_features"
INT_COLS = ["authorization_id", "pan_record_id", "cardholder_account_id", "txn_count_10m", "txn_count_1h", "txn_count_24h",
            "distinct_mcc_24h", "xb_travel_count_30d", "new_device_7d", "tz_offset_h", "tenure_days", "account_tier_ord",
            "plaid_link_age_days", "ews_account_age_days"]


def replay_table_rows(pdf):
    """features.replay_features rows (REPLAY_COLS order) from the Spark extract: fraud_ml.auth_features columns plus
    tz_offset_h, plaid_link_age_days and request_timestamp (naive UTC). The vendor-score ages follow the
    generator: the Plaid link age on the request's UTC day, the EWS account age equal to tenure."""
    out = pdf.copy()
    out["plaid_link_age_days"] = out["plaid_link_age_days"].fillna(0)
    out["ews_account_age_days"] = out["tenure_days"]
    out["feature_ts"] = pd.to_datetime(out["request_timestamp"])
    for c in INT_COLS:
        out[c] = out[c].astype("int64")
    for c in set(REPLAY_COLS) - set(INT_COLS) - {"feature_ts", "feature_set_hash"}:
        out[c] = out[c].astype("float64")
    return out[REPLAY_COLS]


def connect(project, database):
    import psycopg
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    endpoint = f"projects/{project}/branches/production/endpoints/primary"
    host = w.postgres.get_endpoint(name=endpoint).status.hosts.host
    user = w.current_user.me().user_name
    token = w.postgres.generate_database_credential(endpoint=endpoint).token
    return psycopg.connect(host=host, dbname=database, user=user, password=token, sslmode="require"), endpoint


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--split", default="test", choices=["test"])  # the replay window is the T4 test window (Q1)
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F
    spark = SparkSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    t = lambda s, n: spark.table(config.table(catalog, s, n))  # noqa: E731

    tz = F.create_map(*[x for k, v in D.TZ_OFFSET_H.items() for x in (F.lit(k), F.lit(v))])
    state = [c for c in D.CARD_STATE if c != "tz_offset_h"]
    rows = (t("fraud_ml", "auth_features").where(F.col("split") == args.split)
            .select("authorization_id", "pan_record_id", "cardholder_account_id", "request_timestamp", *state,
                    "tenure_days", "account_tier_ord", "plaid_signal", "ews_signal", "feature_set_hash")
            .join(t("transaction", "authorization").select("authorization_id", "cardholder_profile_id"), "authorization_id")
            .join(t("cardholder", "cardholder_profile").select("cardholder_profile_id", "time_zone"), "cardholder_profile_id", "left")
            .join(t("fraud_ml", "account_vendor_inputs").select("cardholder_account_id", "plaid_link_date"), "cardholder_account_id", "left")
            .select("*", F.coalesce(tz[F.col("time_zone")], F.lit(0)).alias("tz_offset_h"),
                    F.date_diff(F.to_date("request_timestamp"), F.col("plaid_link_date")).alias("plaid_link_age_days")))
    pdf = replay_table_rows(rows.toPandas())
    hashes = sorted(pdf["feature_set_hash"].unique())
    assert hashes == [D.feature_set_hash()], f"fraud_ml.auth_features built under {hashes}, serving {D.feature_set_hash()}: rebuild features"

    conn, endpoint = connect(args.lakebase_project, args.lakebase_database)
    try:
        with conn.transaction():
            conn.execute("SET TIME ZONE 'UTC'")  # naive Spark timestamps are UTC (session time zone)
            conn.execute(DDL.read_text())
            _copy(conn, TABLE, pdf)
        n = conn.execute(f"SELECT count(*) FROM {TABLE}").fetchone()[0]
    finally:
        conn.close()
    print(f"REPLAY {endpoint}/{args.lakebase_database} split {args.split}: " + json.dumps({TABLE: n, "feature_set_hash": hashes[0]}))
    assert n == len(pdf), (n, len(pdf))


if __name__ == "__main__":
    main()
