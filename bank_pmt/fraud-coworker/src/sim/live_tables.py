"""Shared by the live-mode jobs (FR-4): the test-window authorization read, the AuthContext built for each
send, and the fraud_ops.feed_event / fraud_ops.injector_pick DDL. Pure apart from `ensure_tables` and `rule_rows`.

The request is the gate 1 Interface shape (the casts match `src/serving/sample_requests.py`) with
replay_ref = authorization_id (A19), so the endpoint scores with as-of features and the score equals batch.
The context matches the app's live rescore (`LiveDataSource._rescore`), except that the simulator plays the
auth host: auth_status and response_code follow the endpoint's recommendation.
"""
import json
from pathlib import Path

from src.common import routing
from src.serving import contract

DDL_FILE = Path(__file__).resolve().parents[1] / "schema" / "ddl" / "gate2_live.sql"
FEED_COLUMNS = ("event_id", "simulator_run_id", "scored_at", "authorization_id", "request", "response", "context",
                "routing_version", "injected")
CONTEXT_COLUMNS = ("account_tier", "tenure_days", "is_hero_cohort", "is_fraud", "label_source")


def ddl_statements(catalog, ddl_file=DDL_FILE):
    """The DDL file's statements with ${catalog} substituted; whole-line `--` comments dropped."""
    text = "\n".join(line for line in ddl_file.read_text().splitlines() if not line.lstrip().startswith("--"))
    return [s.strip() for s in text.replace("${catalog}", catalog).split(";\n") if s.strip().rstrip(";")]


def ensure_tables(spark, catalog):
    for stmt in ddl_statements(catalog):
        spark.sql(stmt.rstrip(";"))


def authorizations_sql(catalog, *, hero_good_only=False, where="", order_by="e.request_timestamp, e.authorization_id",
                       limit=2000):
    """Test-window authorizations, request columns plus context columns (and the batch issuer score), in time
    order unless `order_by` says otherwise. Rows without ground truth are left out (the context needs is_fraud)."""
    c = f"`{catalog}`"
    hero = "AND e.is_hero_cohort AND NOT e.is_fraud" if hero_good_only else ""
    return f"""
      SELECT e.authorization_id, e.pan_record_id, e.cardholder_account_id,
             date_format(e.request_timestamp, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS request_timestamp,
             CAST(e.amount_requested AS DOUBLE) AS amount_requested, e.currency_code, e.merchant_category_code,
             e.payment_channel, e.is_card_present, e.is_cross_border, e.card_type,
             CAST(w.network_di_score AS DOUBLE) AS network_di_score, w.network_di_reason_code,
             e.account_tier, CAST(e.tenure_days AS INT) AS tenure_days, e.is_hero_cohort, e.is_fraud, e.label_source,
             e.mcc_group, e.segment_code, e.auth_status, CAST(w.issuer_inhouse_score AS DOUBLE) AS issuer_inhouse_score,
             e.cardholder_name, e.merchant_name, e.merchant_city, CAST(e.merchant_utc_offset_min AS INT) AS merchant_utc_offset_min
      FROM {c}.idm_ext.v_authorization_enriched e
      JOIN {c}.idm_ext.v_score_wide w ON w.authorization_id = e.authorization_id
      JOIN {c}.fraud_ml.auth_features f ON f.authorization_id = e.authorization_id
      WHERE f.split = 'test' AND e.is_fraud IS NOT NULL {hero} {where}
      ORDER BY {order_by}
      LIMIT {int(limit)}"""


def request_of(row):
    """The scoring request for one row (REQUEST_FIELDS plus replay_ref)."""
    req = {k: row[k] for k in contract.REQUEST_FIELDS}
    req["is_card_present"], req["is_cross_border"] = bool(req["is_card_present"]), bool(req["is_cross_border"])
    for k in ("authorization_id", "pan_record_id", "cardholder_account_id"):
        req[k] = int(req[k])
    for k in ("amount_requested", "network_di_score"):
        req[k] = float(req[k])
    req[contract.REPLAY_REF] = str(req["authorization_id"])
    return req


def rule_rows(spark, catalog):
    """rule_version_id -> condition_logic (dict) for every fraud.rule_version row that carries a segment."""
    rows = spark.sql(f"SELECT rule_version_id, condition_logic FROM `{catalog}`.fraud.rule_version "
                     "WHERE get_json_object(condition_logic, '$.segment_code') IS NOT NULL").collect()
    return {int(r["rule_version_id"]): json.loads(r["condition_logic"]) for r in rows}


def rules_fired(logic, row):
    """Names of the static rules that added points under the routing row that scored this one."""
    if not logic or logic.get("deciding_source") != routing.NETWORK_RULES:
        return []
    return [r["name"] for r in logic.get("static_rules", [])
            if bool(routing.rule_matches(r, row["amount_requested"], row["payment_channel"], bool(row["is_card_present"]),
                                         bool(row["is_cross_border"]), row["mcc_group"]))]


def context_of(row, response, logic):
    """AuthContext for one send. The host follows the endpoint: auth_status and response_code come from the
    recommendation. The display fields are the enriched view's synthetic names (src/common/presentation.py)."""
    rec = response["recommendation"]
    ctx = {k: row[k] for k in CONTEXT_COLUMNS}
    ctx["tenure_days"], ctx["is_hero_cohort"], ctx["is_fraud"] = (int(ctx["tenure_days"]), bool(ctx["is_hero_cohort"]),
                                                                  bool(ctx["is_fraud"]))
    ctx.update(auth_status=routing.AUTH_STATUS[rec], response_code=routing.RESPONSE[rec][0],
               rules_fired=rules_fired(logic, row), cardholder_name=row.get("cardholder_name"),
               merchant_name=row.get("merchant_name"), merchant_city=row.get("merchant_city"),
               merchant_utc_offset_min=int(row.get("merchant_utc_offset_min") or 0))
    return ctx
