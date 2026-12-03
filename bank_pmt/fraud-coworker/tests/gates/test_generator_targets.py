"""AC-4 to AC-7: generator targets on the written history. Run after the generate_history job
(AC-5 also needs batch_score, which writes the issuer_inhouse rows).

Days are UTC days (unix seconds / 86400), so results do not depend on the warehouse session
time zone. Split windows come from src/data/config/generator.yml, the generator's own config.
"""
import datetime as dt
import json

import pytest
import yaml

from src.common import ids, routing
from tests.gates.conftest import REPO

CFG = yaml.safe_load((REPO / "src" / "data" / "config" / "generator.yml").read_text())
UTC_DAY = "floor(unix_seconds({}) / 86400)"
SOURCES = ids.SCORE_SOURCES
pytestmark = pytest.mark.timeout(900)


def t(catalog, schema, name):
    return f"`{catalog}`.`{schema}`.`{name}`"


def day_number(col):
    """1-based generator day (day 1 = start_date) of a timestamp column."""
    start = (dt.date.fromisoformat(CFG["start_date"]) - dt.date(1970, 1, 1)).days
    return f"(CAST({UTC_DAY.format(col)} AS BIGINT) - {start} + 1)"


def one(sql, statement):
    rows = sql(statement)
    assert len(rows) == 1, rows
    return rows[0]


def test_volume_prevalence_and_coverage_targets(sql, catalog):
    r = one(sql, f"""SELECT
        (SELECT count(*) FROM {t(catalog, 'cardholder', 'cardholder_account')}) AS accounts,
        (SELECT count(*) FROM {t(catalog, 'transaction', 'authorization')}) AS auths,
        (SELECT CAST({UTC_DAY.format('max(request_timestamp)')} - {UTC_DAY.format('min(request_timestamp)')} + 1 AS BIGINT)
           FROM {t(catalog, 'transaction', 'authorization')}) AS span_days,
        (SELECT avg(CAST(is_fraud AS INT)) FROM {t(catalog, 'idm_ext', 'auth_ground_truth')}) AS prevalence,
        (SELECT count(*) FROM {t(catalog, 'cardholder', 'segment')}) AS segments,
        (SELECT count(DISTINCT segment_code) FROM {t(catalog, 'cardholder', 'segment')}) AS segment_codes,
        (SELECT count(*) FROM {t(catalog, 'transaction', 'authorization')} a
           LEFT JOIN (SELECT authorization_id, count(*) AS n FROM {t(catalog, 'idm_ext', 'auth_ground_truth')} GROUP BY 1) g
           USING (authorization_id) WHERE g.n IS NULL OR g.n <> 1) AS bad_truth,
        (SELECT count(*) FROM {t(catalog, 'idm_ext', 'auth_ground_truth')}) AS truth_rows""")
    print(json.dumps(r))
    assert 49_500 <= int(r["accounts"]) <= 50_500
    assert 4_750_000 <= int(r["auths"]) <= 5_250_000
    assert int(r["span_days"]) == 90
    assert 0.0012 <= float(r["prevalence"]) <= 0.0018
    assert int(r["segments"]) == 72 and int(r["segment_codes"]) == 72
    assert int(r["bad_truth"]) == 0 and int(r["truth_rows"]) == int(r["auths"])


def test_four_labeled_sources_per_authorization(sql, catalog):
    se, ext = t(catalog, "fraud", "score_event"), t(catalog, "idm_ext", "score_event_ext")
    per_auth = ", ".join(f"sum(CASE WHEN x.score_source = '{s}' THEN 1 ELSE 0 END) AS n_{s}" for s in SOURCES)
    r = one(sql, f"""WITH p AS (
          SELECT a.authorization_id, count(s.score_event_id) AS n, {per_auth}
          FROM {t(catalog, 'transaction', 'authorization')} a
          LEFT JOIN {se} s ON s.authorization_id = a.authorization_id
          LEFT JOIN {ext} x ON x.score_event_id = s.score_event_id
          GROUP BY a.authorization_id)
        SELECT count(*) AS auths,
          sum(CASE WHEN n = 4 AND {' AND '.join(f'n_{s} = 1' for s in SOURCES)} THEN 0 ELSE 1 END) AS bad_auths,
          (SELECT count(*) FROM {se} WHERE fraud_score < 0 OR fraud_score > 999 OR fraud_score IS NULL) AS out_of_range,
          (SELECT count(*) FROM {se} s LEFT ANTI JOIN {ext} x ON x.score_event_id = s.score_event_id) AS unlabeled
        FROM p""")
    print(json.dumps(r))
    assert int(r["bad_auths"]) == 0, f"{r['bad_auths']} authorizations without exactly one row per source"
    assert int(r["out_of_range"]) == 0 and int(r["unlabeled"]) == 0

    for schema, name in (("fraud", "score_event"), ("idm_ext", "score_event_ext")):
        tags = sql(f"""SELECT tag_value FROM `{catalog}`.information_schema.table_tags
                       WHERE schema_name = '{schema}' AND table_name = '{name}' AND tag_name = 'simulated'""")
        assert [x["tag_value"] for x in tags] == ["true"], f"{schema}.{name} simulated tag"
    comment = one(sql, f"""SELECT comment FROM `{catalog}`.information_schema.tables
                           WHERE table_schema = 'fraud' AND table_name = 'score_event'""")["comment"]
    assert "SIMULATED" in comment
    col = one(sql, f"""SELECT comment FROM `{catalog}`.information_schema.columns
                       WHERE table_schema = 'fraud' AND table_name = 'score_event' AND column_name = 'fraud_score'""")
    assert "SIMULATED" in col["comment"]


def rule_sql(rule):
    """SQL predicate for one static rule, mirroring src/common/routing.rule_matches."""
    from src.common import segments
    when, conds = rule["when"], []
    if "amount_gte" in when:
        conds.append(f"a.amount_requested >= {when['amount_gte']}")
    if "is_card_present" in when:
        conds.append(f"a.is_card_present = {str(when['is_card_present']).lower()}")
    if "is_cross_border" in when:
        conds.append(f"p.is_cross_border = {str(when['is_cross_border']).lower()}")
    if "payment_channel_in" in when:
        conds.append(f"a.payment_channel IN ({', '.join(repr(c) for c in when['payment_channel_in'])})")
    if "mcc_group_in" in when:
        conds.append(f"{segments.mcc_group_sql('a.merchant_category_code')} IN ({', '.join(repr(g) for g in when['mcc_group_in'])})")
    assert set(when) <= {"amount_gte", "is_card_present", "is_cross_border", "payment_channel_in", "mcc_group_in"}, when
    return " AND ".join(conds) or "true"


def test_auth_status_reproduces_routing_v1(sql, catalog):
    # Routing version 1 as stored, not as configured: every row must be version 1 and active.
    rows = sql(f"""SELECT r.rule_code, v.version_number, v.rule_version_status, v.condition_logic
                   FROM {t(catalog, 'fraud', 'rule_version')} v JOIN {t(catalog, 'fraud', 'fraud_rule')} r USING (fraud_rule_id)""")
    assert len(rows) == 73
    logic = [json.loads(r["condition_logic"]) for r in rows]
    assert {r["version_number"] for r in rows} == {"1"} and {r["rule_version_status"] for r in rows} == {"active"}
    shapes = {json.dumps({k: v for k, v in x.items() if k != "segment_code"}, sort_keys=True) for x in logic}
    assert len(shapes) == 1, "routing v1 differs across segments; this check assumes one shared row"
    row = logic[0]
    assert row["deciding_source"] == routing.NETWORK_RULES

    points = " + ".join(f"CASE WHEN {rule_sql(r)} THEN {r['points']} ELSE 0 END" for r in row["static_rules"]) or "0"
    score = f"round(least(s.fraud_score + {points}, 999), 2)"
    decision = (f"CASE WHEN {score} >= {row['decline_threshold']} THEN '{routing.AUTH_STATUS['decline']}' "
                f"WHEN {score} >= {row['review_threshold']} THEN '{routing.AUTH_STATUS['review']}' "
                f"ELSE '{routing.AUTH_STATUS['approve']}' END")
    r = one(sql, f"""SELECT count(*) AS auths,
          sum(CASE WHEN {decision} = a.auth_status THEN 0 ELSE 1 END) AS mismatched,
          sum(CASE WHEN {score} = a.fraud_score THEN 0 ELSE 1 END) AS score_mismatched
        FROM {t(catalog, 'transaction', 'authorization')} a
        JOIN {t(catalog, 'transaction', 'payment_txn')} p ON p.payment_txn_id = a.payment_txn_id
        JOIN {t(catalog, 'fraud', 'score_event')} s ON s.authorization_id = a.authorization_id
        JOIN {t(catalog, 'idm_ext', 'score_event_ext')} x ON x.score_event_id = s.score_event_id AND x.score_source = 'network_di'""")
    print(json.dumps(r))
    assert int(r["auths"]) > 0
    n = one(sql, f"SELECT count(*) AS n FROM {t(catalog, 'transaction', 'authorization')}")["n"]
    assert int(r["auths"]) == int(n), "every authorization needs its network_di score"
    assert int(r["mismatched"]) == 0 and int(r["score_mismatched"]) == 0


def window_stats(sql, catalog, window):
    lo, hi = CFG["splits"][window]
    rows = sql(f"""SELECT is_hero_cohort AS hero,
          sum(CASE WHEN NOT is_fraud THEN 1 ELSE 0 END) AS good,
          sum(CASE WHEN is_fraud THEN 1 ELSE 0 END) AS fraud,
          sum(CASE WHEN NOT is_fraud AND auth_status = 'declined' THEN 1 ELSE 0 END) AS good_declined,
          sum(CASE WHEN is_fraud AND auth_status = 'declined' THEN 1 ELSE 0 END) AS fraud_declined
        FROM {t(catalog, 'idm_ext', 'v_authorization_enriched')}
        WHERE {day_number('request_timestamp')} BETWEEN {lo} AND {hi}
        GROUP BY is_hero_cohort""")
    return {r["hero"] == "true": {k: int(v) for k, v in r.items() if k != "hero"} for r in rows}


def test_planted_network_bias_visible_and_powered(sql, catalog):
    s = window_stats(sql, catalog, "test")
    hero, rest = s[True], s[False]
    fdr_hero = hero["good_declined"] / hero["good"]
    fdr_rest = rest["good_declined"] / rest["good"]
    print(json.dumps({"hero": hero, "rest": rest, "fdr_hero": fdr_hero, "fdr_rest": fdr_rest}))
    assert fdr_hero >= 3 * fdr_rest
    # NFR-4 goods floor amended 20,000 -> 10,000 (Spencer 2026-10-21); fraud floor unchanged
    assert hero["good"] >= 10_000 and hero["fraud"] >= 60
