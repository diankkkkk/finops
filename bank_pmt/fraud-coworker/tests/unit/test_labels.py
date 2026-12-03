"""Training label rule (src/features/labels.py), evaluated as SQL in sqlite: the same CASE the Spark job runs."""
import sqlite3
from pathlib import Path

import pytest
import yaml

from src.features import labels

ROOT = Path(__file__).resolve().parents[2]
FILE_CFG = yaml.safe_load((ROOT / "src" / "data" / "config" / "generator.yml").read_text())
CFG = dict(FILE_CFG, label_mode="chargeback")  # the chargeback rule, whatever the file currently selects
CUTOFF = int(CFG["splits"]["validation"][1])


def run(cfg, rows):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE a (split TEXT, auth_status TEXT, cb_filed_day INTEGER, is_fraud INTEGER)")
    db.executemany("INSERT INTO a VALUES (?, ?, ?, ?)", rows)
    sql = labels.label_sql(cfg).replace("false", "0")  # sqlite has no boolean literal
    return [bool(r[0]) for r in db.execute(f"SELECT {sql} FROM a")]


def test_config_selects_a_valid_mode():
    assert labels.mode(FILE_CFG) in labels.MODES
    assert labels.mode(CFG) == "chargeback"
    assert labels.cutoff_day(CFG) == CUTOFF + int(CFG["chargebacks"]["label_observation_lag_days"])
    lagged = dict(CFG, chargebacks=dict(CFG["chargebacks"], label_observation_lag_days=7))
    assert labels.cutoff_day(lagged) == CUTOFF + 7


def test_approved_rows_use_chargebacks_filed_by_the_cutoff():
    rows = [("train", "approved", CUTOFF - 5, 1),       # charged back in time: fraud
            ("train", "approved", CUTOFF + 1, 1),       # charged back after the cutoff: not visible yet
            ("train", "approved", None, 0),             # no chargeback: good
            ("train", "approved", CUTOFF, 1)]           # on the cutoff day: visible
    assert run(CFG, rows) == [True, False, False, True]


def test_validation_reads_matured_labels():
    # 10/22: the threshold is set on validation, so validation reads matured labels (ground truth at capture 1.0),
    # not day-75 chargebacks. A day-75 read left most validation fraud unlabeled and T4 failed.
    rows = [("validation", "approved", CUTOFF + 30, 1), ("validation", "approved", None, 1), ("validation", "approved", None, 0)]
    assert run(CFG, rows) == [True, True, False]


def test_declined_referred_and_test_rows_keep_ground_truth():
    rows = [("train", "declined", None, 1), ("train", "referral", None, 1),
            ("test", "approved", None, 1), ("test", "approved", CUTOFF + 50, 0)]
    assert run(CFG, rows) == [True, True, True, False]


def test_status_value_matches_the_generator():
    # Planted failure guard: an earlier draft keyed on 'authorized', which no authorization carries.
    from src.common import routing
    assert "approved" in routing.AUTH_STATUS.values() and "authorized" not in routing.AUTH_STATUS.values()
    assert "'approved'" in labels.label_sql(CFG)


def test_ground_truth_mode_reproduces_gate_1_labels():
    cfg = dict(CFG, label_mode="ground_truth")
    assert labels.label_sql(cfg) == "is_fraud"
    rows = [("train", "approved", CUTOFF + 1, 1), ("train", "approved", None, 0), ("test", "declined", None, 1)]
    assert run(cfg, rows) == [True, False, True]
    assert labels.gate_config(cfg) == {"label_mode": "ground_truth"}


def test_gate_config_records_both_clocks():
    g = labels.gate_config(CFG)
    assert g["label_mode"] == "chargeback" and g["label_train_cutoff_day"] == labels.cutoff_day(CFG)
    assert g["label_t4_as_of_days_after_history_end"] == 120


def test_unknown_mode_fails_closed():
    with pytest.raises(ValueError):
        labels.mode(dict(CFG, label_mode="chargebacks"))
