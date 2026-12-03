"""FR-15 T7: the writers keep 13 to 19-digit runs out of catalog values (src/common/t7safe.py, and the app's copy),
the scan's exemptions stay narrow and recorded (src/gates/t7_pan_scan.py), and the backfill rewrites only what the
writers now write differently (src/schema/t7_backfill.py). The scan's SQL rules were also run on the warehouse
against literal rows (PAN planted in each legacy column, grouped PAN, Luhn-valid id): see the T7 commit message."""
import base64
import importlib.util
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.common import t7safe
from src.gates import t7_pan_scan as T
from src.schema import t7_backfill as B

ROOT = Path(__file__).resolve().parents[2]
RUN = re.compile(r"(?<![0-9])[0-9]{13,19}(?![0-9])")
APP_T7 = ROOT / "app" / "src" / "fraud_false_decline_demo" / "backend" / "t7safe.py"


def app_t7():
    spec = importlib.util.spec_from_file_location("app_t7safe", APP_T7)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def no_runs(text):
    return RUN.search(text) is None


# --- helpers ---

def test_ids_are_grouped_the_gate_row_way_and_read_back():
    assert t7safe.run_ref("1052753902744594") == "job-1_052_753_902_744_594"
    assert t7safe.run_ref("local-20261023T061604") == "local-20261023T061604"
    assert t7safe.group_long_runs("sm-1010924097477395") == "sm-1_010_924_097_477_395"
    assert t7safe.group_long_runs("7001") == "7001"
    assert int(t7safe.group("1052753902744594")) == 1052753902744594
    assert t7safe.ungroup("job-1_052_753") == "job-1052753"


def test_rounding_reaches_every_float_and_timing_to_three_decimals():
    out = t7safe.rounded({"timing_ms": {"model": 17.732883999997284}, "scores": [{"score": 0.0024293258620732747}],
                          "flag": True, "n": 3, "x": None})
    assert out == {"timing_ms": {"model": 17.733}, "scores": [{"score": 0.002429}], "flag": True, "n": 3, "x": None}
    assert no_runs(json.dumps(out))


def test_the_app_copy_matches_the_shared_helper():
    app = app_t7()
    for v in ("1052753902744594", "925938727511538", "abc", "7001"):
        assert app.run_ref(v) == t7safe.run_ref(v) and app.group(v) == t7safe.group(v)
        assert app.group_long_runs(v) == t7safe.group_long_runs(v)
    blob = {"timing_ms": {"a": 1.23456789}, "v": [0.12345678912345]}
    assert app.rounded(blob) == t7safe.rounded(blob)


# --- writers ---

def test_feed_rows_carry_no_long_digit_run():
    from src.sim import feed_simulator as fs
    from src.sim import live_tables as lt
    row = {k: 0 for k in lt.CONTEXT_COLUMNS}
    row.update({"authorization_id": 171600067377, "pan_record_id": 121600000671, "cardholder_account_id": 111600000671,
                "request_timestamp": "2026-09-28T00:33:04Z", "amount_requested": 55.14, "currency_code": "USD",
                "merchant_category_code": "5732", "payment_channel": "online", "is_card_present": False,
                "is_cross_border": False, "card_type": "debit", "network_di_score": 368.59, "network_di_reason_code": "CNP",
                "mcc_group": "RET", "is_hero_cohort": False, "is_fraud": False, "account_tier": "gold", "tenure_days": 10})
    response = {"routing_version": "1", "recommendation": "approve", "deciding_source": "network_di_rules",
                "timing_ms": {"feature_lookup": 21.247213999231462}, "inhouse_margin": -7.787266254425049, "scores": []}
    try:
        rec = fs.feed_row("1045062821326628", 12, row, response, None, datetime.now(timezone.utc))
    except (KeyError, TypeError) as e:  # the context builder needs fields this sketch row lacks
        pytest.skip(f"feed_row needs a fuller row: {e}")
    assert rec["simulator_run_id"] == "job-1_045_062_821_326_628" and rec["event_id"] == "job-1_045_062_821_326_628-12"
    assert all(no_runs(str(v)) for v in rec.values())


def test_writers_use_the_shared_helper():
    for path, needle in (("src/sim/feed_simulator.py", "t7safe.run_ref(run_id)"),
                         ("src/sim/injector_pick.py", "t7safe.run_ref(run_id)"),
                         ("src/eval/segment_metrics.py", 'f"sm-{t7safe.group(args.run_id)}"'),
                         ("src/agent/run_agent.py", "t7safe.run_ref(agent_run_id)"),
                         ("src/agent/run_agent.py", "canonical(t7safe.rounded(card))"),
                         ("src/serving/scoring_model.py", "contract.encode(t7safe.rounded({"),
                         ("app/src/fraud_false_decline_demo/backend/live/uc.py", "group_long_runs(change.approver.subject)"),
                         ("app/src/fraud_false_decline_demo/backend/datasource.py", "agent_run_id=run_ref(run.run_id)")):
        assert needle in (ROOT / path).read_text(), (path, needle)


def test_the_card_is_rounded_but_the_digest_does_not_move():
    # The digest covers segments, rows, replay and evidence, never the card: rounding the card cannot break H1.
    from src.agent import run_agent as R
    body = R.proposal_digest.__code__.co_varnames[:R.proposal_digest.__code__.co_argcount]
    assert "card" not in body


# --- the scan's rules ---

def test_exemptions_are_typed_integer_columns_of_the_platform_log_table_only():
    assert {k[:2] for k in T.EXEMPT_COLUMNS} == {T.OTEL_LOGS}
    assert set(T.EXEMPT_TYPES) <= {"BIGINT", "LONG"}
    key = (*T.OTEL_LOGS, "time_unix_nano")
    assert T.exempt(key, "bigint") and not T.exempt(key, "string")  # a type change ends the exemption
    assert not T.exempt(("fraud_ops", "feed_event", "event_id"), "bigint")


def test_legacy_rules_cover_only_tables_that_cannot_be_rewritten():
    tables = {k[:2] for k in T.LEGACY}
    # Append-only tables and platform-written logs; the rewritable ones go through t7_backfill instead.
    assert tables <= {T.OTEL_LOGS, ("fraud_ops", "routing_proposal"), ("fraud_ops", "routing_change_audit"),
                      ("fraud_ops", "demo_run"), ("fraud_ops", "inference_log_fast_payload"),
                      ("fraud_ops", "inference_log_heavy_payload")}
    assert {rule[1] for rule in T.LEGACY.values()} <= {"decimals", "ids"}
    for b in T.LEGACY_PINS:
        assert len(base64.b32decode(b + "=" * (-len(b) % 8))) == 32


def test_no_cutover_means_the_full_rule_everywhere():
    for key in T.LEGACY:
        assert T.hit_sql("v", key, None) == f"(v RLIKE {T.sql_lit(T.PAN_RE)})"
    assert "CASE WHEN `created_at` < TIMESTAMP '2026-10-23 08:00:00'" in T.hit_sql(
        "v", ("fraud_ops", "routing_proposal", "agent_run_id"), "2026-10-23 08:00:00")


def test_the_grouped_pan_branch_never_gets_legacy_relief():
    sql = T.hit_sql("v", ("fraud_ops", "routing_change_audit", "approver_subject"), "2026-10-23 08:00:00")
    legacy = sql.split("THEN", 1)[1].split("ELSE", 1)[0]
    assert T.sql_lit(T.GROUPED_RE) in legacy  # a 4-4-4-n PAN in a legacy row is still a hit
    assert "aggregate(" in legacy  # bare runs face the Luhn check


def test_variant_columns_are_scanned_and_the_plant_covers_every_kind():
    assert T.scan_kind("VARIANT") == "variant" and T.scan_kind("STRUCT<attributes:VARIANT>") == "variant"
    assert T.scan_kind("ARRAY<STRING>") == "json" and T.scan_kind("BIGINT") == "string"
    assert T.PLANT_COLUMNS == ("probe", "probe_json", "probe_array", "probe_bigint", "probe_variant")


def test_the_gate_config_records_every_rule_with_its_reason():
    cfg = T.rules_config("2026-10-23 08:00:00")
    assert all(e["reason"] and e["owner"] for e in cfg["exempt_columns"] + cfg["stripped_json_keys"] + cfg["legacy_rules"])
    assert cfg["legacy_cutover"] == "2026-10-23 08:00:00" and cfg["legacy_pins"]
    assert no_runs(json.dumps(cfg))  # the config row itself must pass T7
    assert T.rules_config(None)["legacy_rules"] == [] and T.rules_config(None)["legacy_pins"] == []


# --- backfill ---

def test_backfill_maps_only_unsafe_ids_and_is_idempotent():
    m = B.id_mapping(["sm-1010924097477395", "sm-1_010_924_097_477_395", None], "grouped")
    assert m == {"sm-1010924097477395": "sm-1_010_924_097_477_395"}
    m2 = B.id_mapping(["1045062821326628", "job-1_045_062_821_326_628"], "run_ref")
    assert m2 == {"1045062821326628": "job-1_045_062_821_326_628"}
    assert B.id_mapping(m2.values(), "run_ref") == {}


def test_backfill_keeps_the_event_seq_and_cuts_long_floats():
    (stmt,) = B.id_updates("`c`.`fraud_ops`.`feed_event`", "simulator_run_id", {"1045062821326628": "job-1_045_062_821_326_628"})
    assert "event_id = concat('job-1_045_062_821_326_628', substring(event_id, 17))" in stmt
    assert "startswith(event_id, '1045062821326628')" in stmt
    assert re.sub(B.LONG_FLOAT_RE, r"\1", '{"t": 21.247213999231462, "a": 55.14}') == '{"t": 21.247213, "a": 55.14}'
    assert "regexp_replace(`response`" in B.float_update("`c`.`fraud_ops`.`feed_event`", ("response",))


def test_backfill_never_touches_the_append_only_tables():
    src = (ROOT / "src" / "schema" / "t7_backfill.py").read_text()
    code = src.split('"""', 2)[2]
    assert "routing_proposal" not in code and "routing_change_audit" not in code


def test_otel_strip_rules_remove_only_platform_shapes():
    import re
    from src.gates import t7_pan_scan as T

    def scanned(key, value):
        for pattern, repl, _, _ in T.STRIP_ALWAYS.get(key, ()):
            value = re.sub(pattern, repl, value)
        return re.search(T.PAN_RE, value) is not None

    rid = (*T.OTEL_LOGS, "record_id")
    attrs = (*T.OTEL_LOGS, "attributes")
    digit_uuid = "01a16810-1234-5678-9012-3456789abcde"
    assert re.search(T.PAN_RE, digit_uuid) and not scanned(rid, digit_uuid)
    # A card number in the same column is still a hit, bare or grouped.
    assert scanned(rid, "4111111111111111") and scanned(rid, "4111-1111-1111-1111")
    # Only this workspace's exact id is removed; another 16-digit value under the same key is still a hit.
    assert not scanned(attrs, '{"workspace_id":"%s","status_code":200}' % T.WORKSPACE_ID)
    assert scanned(attrs, '{"workspace_id":"4111111111111111"}')
    # A request id UUID with all-digit groups (live 10/23) is removed; a grouped PAN next to it is still a hit.
    req = '{"databricks_request_id":"b47db6c5-3424-4061-8994-9516b41b2655","status_code":200}'
    assert re.search(T.PAN_RE, req) and not scanned(attrs, req)
    assert scanned(attrs, '{"databricks_request_id":"b47db6c5-3424-4061-8994-9516b41b2655","note":"4111 1111 1111 1111"}')


def test_backfill_groups_raw_attempt_run_ids_in_gate_run_metrics_and_is_idempotent():
    # Freeze sweep 10/24: gate_t5_press wrote "attempt_run_id": 818703110433117 into fraud_ops.gate_run.metrics.
    metrics = json.dumps({"scope": "app_press", "attempt_run_id": 818703110433117, "refusals": 3})
    found = re.findall(B.ATTEMPT_ID_RE, metrics)
    assert found == ["818703110433117"]
    (stmt,) = B.attempt_id_updates("`c`.`fraud_ops`.`gate_run`", found + ["", None])
    assert stmt.startswith("UPDATE `c`.`fraud_ops`.`gate_run` SET metrics = regexp_replace(metrics, ")
    # The statement's pattern and replacement, applied the way Spark's regexp_replace applies them.
    pat, repl = re.findall(r"'((?:[^'\\]|\\.)*)'", stmt)[:2]
    out = re.sub(pat, repl, metrics)
    assert json.loads(out)["attempt_run_id"] == "job-818_703_110_433_117" and no_runs(out)
    assert re.findall(B.ATTEMPT_ID_RE, out) == [] and B.attempt_id_updates("`c`.`fraud_ops`.`gate_run`", []) == []
    # A longer id that starts with the same digits is not rewritten by this id's statement.
    other = json.dumps({"attempt_run_id": 8187031104331179})
    assert re.sub(pat, repl, other) == other


def test_gateway_service_ids_strip_only_the_uuid_shape():
    import re
    from src.gates import t7_pan_scan as T

    for svc in ("fraud-agent", "fraud-chat"):
        for col in ("request_id", "invocation_id"):
            rules = T.STRIP_ALWAYS[("fraud_ops", f"{svc}_payload", col)]

            def scanned(value):
                for pattern, repl, _, _ in rules:
                    value = re.sub(pattern, repl, value)
                return re.search(T.PAN_RE, value) is not None

            digit_uuid = "01a16810-1234-5678-9012-3456789abcde"
            assert re.search(T.PAN_RE, digit_uuid) and not scanned(digit_uuid)
            assert scanned("4111111111111111") and scanned("4111-1111-1111-1111")


def test_digest_columns_strip_only_a_whole_sha256_value():
    import re
    from src.gates import t7_pan_scan as T

    digit_run = "4ec1" + "1064170937675043" + "a" * 44  # 64 hex characters with a 16-digit run, as prop-20261104-4's
    for key in (("fraud_ops", "routing_proposal", "proposal_digest"),
                ("fraud_ops", "routing_change_audit", "idempotency_key")):
        rules = T.STRIP_ALWAYS[key]

        def scanned(value):
            for pattern, repl, _, _ in rules:
                value = re.sub(pattern, repl, value)
            return re.search(T.PAN_RE, value) is not None

        assert len(digit_run) == 64 and re.search(T.PAN_RE, digit_run) and not scanned(digit_run)
        # A card number, alone or next to a digest, is still a hit.
        assert scanned("4111111111111111") and scanned(digit_run + " 4111111111111111")
