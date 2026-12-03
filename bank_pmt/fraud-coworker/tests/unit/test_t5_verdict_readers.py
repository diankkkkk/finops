"""Review H4: an app press (gate_t5_press) writes T5 rows in fraud_ops.gate_run with trigger "app" that judge the agent
SP alone. Every reader that takes a T5 row as the gate's verdict must filter on trigger "gate"."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_t5_verdict_readers_filter_on_the_gate_trigger():
    planted = (ROOT / "tests" / "gates" / "test_planted_failures.py").read_text()
    assert "get_json_object(config, '$.trigger') = 'gate'" in planted
    t5 = (ROOT / "tests" / "gates" / "test_gate2_t5.py").read_text()
    latest = t5[t5.index("def latest_t5"):t5.index("\ndef ", t5.index("def latest_t5") + 1)]
    assert "get_json_object(config, '$.trigger') = 'gate'" in latest
