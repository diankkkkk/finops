"""T7 false positives on go/fins-demo (10/28): writers that put 13+ digit runs into catalog text."""
import re
from pathlib import Path

from src.gates import t4_live_check as L

ROOT = Path(__file__).resolve().parents[2]
LONG_RUN = re.compile(r"(?<![0-9])[0-9]{13,19}(?![0-9])")


def test_t4l_mismatch_text_carries_no_long_digit_run():
    t4 = [{"scope": "T3PXTRV", "n_good": 10, "n_fraud": 2, "fdr_baseline": 0.12802054554651932, "fdr_inhouse": 0.07852445620452157,
           "catch_baseline": 0.8318240620957309, "catch_inhouse": 0.8745148771021992}]
    sm = [{"scope": "segment", "segment_code": "T3PXTRV", "score_source": s, "n_good": 10, "n_fraud": 2,
           "false_decline_rate": 0.0004837929366231253, "fraud_catch": 0.001451378809869376} for s in ("network_di", "issuer_inhouse")]
    out = L.trace_mismatches(t4, sm)
    assert out and not [m for m in out if LONG_RUN.search(m)], out


def test_read_segment_metrics_rounds_its_doubles():
    sql = (ROOT / "src/schema/functions/read_segment_metrics.sql").read_text()
    for col in ("false_decline_rate", "fraud_catch", "approval_rate", "t_star"):
        assert f"ROUND(m.{col}, 6) AS {col}" in sql


def test_reset_stores_the_jobs_run_id_grouped():
    assert "reset_job_run_id=t7safe.run_ref(args.reset_job_run_id)" in (ROOT / "src/demo/reset.py").read_text()


def test_an_mlflow_trace_id_is_stripped_whole_and_nothing_else():
    from src.gates import t7_pan_scan as T
    rules = T.STRIP_ALWAYS[("fraud_ops", "routing_proposal", "mlflow_trace_id")]
    (pattern, repl, _, _), = rules
    assert re.fullmatch(pattern, "tr-21d" + "0" * 3 + "12345678901234" + "a" * 12)
    assert not re.fullmatch(pattern, "4111111111111111")  # a bare PAN is not a trace id


def test_the_copy_check_mlflow_run_id_is_stripped_and_a_pan_elsewhere_still_scans():
    from src.gates import t7_pan_scan as T
    (pattern, repl, _, _), = T.STRIP_ALWAYS[("fraud_ops", "routing_proposal", "copy_check")]
    run_id = "9ee4" + "6364044141939302" + "a82e074b6fbf"  # the 11/06 value, split so this file has no long run
    check = '{"passed":true,"mlflow_run_id":"' + run_id + '","note":"card ' + "4111" + "111111111111" + '"}'
    stripped = re.sub(pattern, repl, check)
    assert run_id not in stripped and '"mlflow_run_id":"run"' in stripped
    assert re.search(T.RUN_RE, stripped)  # a PAN in any other text of the column is still found
    assert re.sub(pattern, repl, '"mlflow_run_id":"' + "4111" + "111111111111" + '"') != '"mlflow_run_id":"run"'


def test_the_segment_metrics_mlflow_run_id_is_stripped_only_as_a_whole_32_hex_value():
    from src.gates import t7_pan_scan as T
    (pattern, repl, _, _), = T.STRIP_ALWAYS[("fraud", "segment_metrics", "mlflow_run_id")]
    run_id = "a1" + "2345678901234567" + "bcdef012345678"  # 32 hex with a 16-digit run, split so this file has no long run
    assert len(run_id) == 32
    assert re.sub(pattern, repl, run_id) == repl
    pan = "4111" + "111111111111"
    for value in (pan, run_id + " " + pan, "x" + run_id):  # a PAN, or anything that is not wholly one run id, still scans
        assert re.sub(pattern, repl, value) == value


def test_start_run_stores_the_jobs_run_id_grouped():
    # demo_run.reset_job_run_id held the raw Jobs run id for each RUNS gate run (governed bank, 68faa4b, 11/04).
    assert '"job": t7safe.run_ref(args.job_run_id)' in (ROOT / "src/demo/start_run.py").read_text()
