"""scripts/spread_schemas.py: the inverse of collapse_schemas.py. Every object the collapse maps goes back to the schema
it owns (ops to fraud_ops, ml to fraud_ml), in every reference shape the collapse rewrites, and an unknown name fails."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


C = _load("collapse_schemas")
S = _load("spread_schemas")
TO = "fraud_false_decline_desk"
TARGET = {"ops": "fraud_ops", "ml": "fraud_ml"}
EXPECTED = {(schema, name): TARGET.get(schema, schema) for schema, names in C.OBJECTS.items() for name in names}


def _collapse(text):
    return C.rewrite(text, C.rules(TO))


def test_every_object_owner_is_one_of_the_seven_governed_schemas():
    assert set(S.SEVEN) == {"transaction", "cardholder", "fraud", "dispute", "idm_ext", "fraud_ops", "fraud_ml"}
    assert set(S.OWNER.values()) <= set(S.SEVEN)
    assert {name: S.OWNER[name] for name in ("gate_run", "rule_version", "auth_features")} == {
        "gate_run": "fraud_ops", "rule_version": "fraud", "auth_features": "fraud_ml"}


@pytest.mark.parametrize("schema,name", sorted(EXPECTED))
def test_backtick_and_dotted_forms_spread_to_the_owner(schema, name):
    owner = EXPECTED[(schema, name)]
    assert S.spread_text(f"`{{catalog}}`.`{TO}`.`{name}`") == f"`{{catalog}}`.`{owner}`.`{name}`"
    assert S.spread_text(f"{{catalog}}.{TO}.{name}") == f"{{catalog}}.{owner}.{name}"
    assert S.spread_text(f'SELECT * FROM {TO}.{name}') == f"SELECT * FROM {owner}.{name}"


@pytest.mark.parametrize("schema,name", sorted(EXPECTED))
def test_collapse_then_spread_round_trips_every_object(schema, name):
    """The original seven-schema reference comes back with ops to fraud_ops and ml to fraud_ml."""
    original = f"SELECT * FROM {{catalog}}.{schema}.{name} WHERE 1 = 1"
    collapsed = _collapse(original)
    assert f"{TO}.{name}" in collapsed, collapsed
    assert S.spread_text(collapsed) == f"SELECT * FROM {{catalog}}.{EXPECTED[(schema, name)]}.{name} WHERE 1 = 1"


def test_quoted_pairs_regex_and_paths_spread_to_the_owner():
    assert S.spread_text(f't("{TO}", "gate_run")') == 't("fraud_ops", "gate_run")'
    assert S.spread_text(f"config.table(catalog, '{TO}', 'rule_version')") == "config.table(catalog, 'fraud', 'rule_version')"
    assert S.spread_text(f"FROM {{catalog}}.{TO}\\.feed_event") == "FROM {catalog}.fraud_ops\\.feed_event"
    assert S.spread_text("/Volumes/{catalog}/" + TO + "/scratch/rtm/x") == "/Volumes/{catalog}/fraud_ops/scratch/rtm/x"
    assert S.spread_text("`${CATALOG}`/" + TO + "/t4_source_matrix") == "`${CATALOG}`/fraud_ops/t4_source_matrix"


def test_scratch_and_tile_objects_added_after_the_collapse_go_to_fraud_ops():
    for name in ("t5_plant_rule_version_probe", "t5_plant_rule_version_orphans", "t7_plant_pan_probe",
                 "inference_log_fast_payload", "inference_log_heavy_payload"):
        assert S.spread_text(f"{{catalog}}.{TO}.{name}") == f"{{catalog}}.fraud_ops.{name}", name
    assert S.spread_text(f"{{catalog}}.{TO}.spike_r3_lakebase_auth") == "{catalog}.fraud_ml.spike_r3_lakebase_auth"


def test_an_unknown_object_fails_loudly():
    with pytest.raises(S.Unplaced, match="no schema map"):
        S.spread_text(f"SELECT * FROM {{catalog}}.{TO}.not_a_known_table")


def test_the_go_fins_demo_schema_is_left_as_written():
    text = "bank_pmt.fraud_false_decline_desk.gate_run and bank_pmt.fraud_false_decline_desk"
    assert S.spread_text(text) == text


def test_interpolated_model_names_spread_to_the_ml_schema():
    text = 'name = f"{catalog}.fraud_false_decline_desk.{MODEL}"'
    assert S.spread_file("src/model/batch_score.py", text) == 'name = f"{catalog}.fraud_ml.{MODEL}"'


def test_a_bare_schema_with_no_rule_is_left_for_the_loud_check():
    """No BARE rule for the file: the schema stays in the text, and main() reports the line and exits 2."""
    text = 'x = "fraud_false_decline_desk"'
    out = S.spread_bare("src/not_listed.py", S.spread_text(text), text)
    assert out == text and S.remaining(out) == [(1, text)]


def test_a_stale_bare_rule_is_an_error():
    with pytest.raises(S.Unplaced, match="stale"):
        S.spread_bare("deploy/setup.sh", "nothing here", "nothing here")


def test_a_kept_bundle_target_region_is_not_rewritten():
    text = ("targets:\n  demo:\n    x: 1\n  # The fraud demo's home from 2026-10-21 (Spencer)\n"
            "      chat_gateway_model: ${var.catalog}.fraud_false_decline_desk.fraud-chat\n"
            "  # The governed bank (fins_governed_bank): new\n  governed:\n"
            "    y: ${var.catalog}.fraud_false_decline_desk.fraud-chat\n")
    out = S.spread_file("databricks.yml", text)
    assert "  # The fraud demo's home" in out and out.count("${var.catalog}.fraud_false_decline_desk.fraud-chat") == 1
    assert "    y: ${var.catalog}.fraud_ops.fraud-chat" in out  # the governed block after the kept region is spread
