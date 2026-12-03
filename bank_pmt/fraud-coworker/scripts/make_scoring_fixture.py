# /// script
# requires-python = ">=3.11,<3.14"
# ///
"""Pull the AC-13 fixture once from the workspace so tests/unit/test_scoring_model.py runs
offline: 500 test-window authorizations (distinct cards and accounts) with their training
features, request fields, stored vendor scores and the batch issuer_inhouse score, plus the
champion issuer_inhouse_xgb booster.

    uv run --python 3.12 python scripts/make_scoring_fixture.py [--profile fraud-demo]
"""
import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
OUT = REPO / "tests" / "fixtures" / "scoring"
N = 500


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", default="fraud-demo")
    args = ap.parse_args()

    import mlflow
    import pandas as pd
    import yaml
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service.sql import Disposition, Format

    from src.features import definitions as D

    catalog = yaml.safe_load((REPO / "databricks.yml").read_text())["variables"]["catalog"]["default"]
    ws = WorkspaceClient(profile=args.profile)
    wh = sorted(ws.warehouses.list(), key=lambda w: (not w.enable_serverless_compute, w.name))[0].id
    c = f"`{catalog}`"
    feats = ", ".join(f"f.{n}" for n in D.FEATURE_NAMES)
    q = f"""
      WITH pick AS (
        SELECT f.*, row_number() OVER (PARTITION BY f.cardholder_account_id ORDER BY f.authorization_id) AS rn_a,
               row_number() OVER (PARTITION BY f.pan_record_id ORDER BY f.authorization_id) AS rn_p
        FROM {c}.fraud_ml.auth_features f WHERE f.split = 'test' AND pmod(xxhash64(f.authorization_id), 97) = 3)
      SELECT f.authorization_id, f.pan_record_id, f.cardholder_account_id,
             date_format(a.request_timestamp, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS request_timestamp,
             CAST(a.amount_requested AS DOUBLE) AS amount_requested, a.currency_code, a.merchant_category_code, a.payment_channel,
             a.is_card_present, p.is_cross_border, a.card_type, a.auth_status, f.segment_code, {feats},
             datediff(to_date(from_unixtime(unix_seconds(a.request_timestamp))), v.plaid_link_date) AS plaid_link_age_days,
             max(CASE WHEN x.score_source = 'network_di' THEN CAST(s.fraud_score AS DOUBLE) END) AS network_di_score,
             max(CASE WHEN x.score_source = 'network_di' THEN s.reason_code END) AS network_di_reason_code,
             max(CASE WHEN x.score_source = 'plaid' THEN CAST(s.fraud_score AS DOUBLE) END) AS plaid_score,
             max(CASE WHEN x.score_source = 'ews' THEN CAST(s.fraud_score AS DOUBLE) END) AS ews_score,
             max(CASE WHEN x.score_source = 'issuer_inhouse' THEN CAST(s.fraud_score AS DOUBLE) END) AS inhouse_score,
             max(CASE WHEN x.score_source = 'issuer_inhouse' THEN s.reason_code END) AS inhouse_reason_code,
             max(CASE WHEN x.score_source = 'issuer_inhouse' THEN s.model_version END) AS inhouse_model_version
      FROM pick f
      JOIN {c}.transaction.authorization a USING (authorization_id)
      JOIN {c}.transaction.payment_txn p ON p.payment_txn_id = a.payment_txn_id
      JOIN {c}.fraud_ml.account_vendor_inputs v ON v.cardholder_account_id = f.cardholder_account_id
      JOIN {c}.fraud.score_event s ON s.authorization_id = f.authorization_id
      JOIN {c}.idm_ext.score_event_ext x ON x.score_event_id = s.score_event_id
      WHERE f.rn_a = 1 AND f.rn_p = 1
      GROUP BY ALL ORDER BY f.authorization_id LIMIT {N}"""
    r = ws.statement_execution.execute_statement(statement=q, warehouse_id=wh, wait_timeout="50s",
                                                 disposition=Disposition.INLINE, format=Format.JSON_ARRAY)
    while r.status.state.value in ("PENDING", "RUNNING"):
        r = ws.statement_execution.get_statement(r.statement_id)
    assert r.status.state.value == "SUCCEEDED", r.status.error
    cols = [x.name for x in r.manifest.schema.columns]
    df = pd.DataFrame(r.result.data_array, columns=cols)
    assert len(df) == N, len(df)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "requests.csv", index=False)

    mlflow.set_tracking_uri(f"databricks://{args.profile}")
    mlflow.set_registry_uri(f"databricks-uc://{args.profile}")
    name = f"{catalog}.fraud_ml.issuer_inhouse_xgb"
    version = mlflow.MlflowClient().get_model_version_by_alias(name, "champion").version
    booster = mlflow.xgboost.load_model(f"models:/{name}@champion")
    booster.save_model(str(OUT / "booster.json"))
    (OUT / "meta.json").write_text(json.dumps({"model_version": str(version), "rows": N}, indent=2) + "\n")
    print(f"FIXTURE {len(df)} rows, booster v{version} ({(OUT / 'booster.json').stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
