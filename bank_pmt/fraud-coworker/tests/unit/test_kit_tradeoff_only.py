"""certify.sh accepts a failed kit run only when the failure is the recorded T1 trade-off alone (scripts/kit_tradeoff_only.py)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("kit_tradeoff_only", ROOT / "scripts/kit_tradeoff_only.py")
K = importlib.util.module_from_spec(spec)
spec.loader.exec_module(K)

README = "- Requested level: `deployed`. Level reached: `none`. Decision: `failed`.\n- Failed checks: {}.\n"


def manifest(*failed):
    return {"checks": {"gate.t1.real": {"result": "failed" if "gate.t1.real" in failed else "passed"},
                       "gate.runs.real": {"result": "failed" if "gate.runs.real" in failed else "passed"},
                       "gate.t7.real": {"result": "passed"}}}


def test_the_t1_trade_off_alone_is_accepted():
    assert K.verdict(README.format("`static.manifest`"), manifest("gate.t1.real"))[0]


def test_any_other_kit_failure_is_not():
    # 11/04 f83b52e: clean-tree failed beside the manifest; certify.sh printed PASS over the kit's exit 1 before this.
    assert not K.verdict(README.format("`static.clean-tree`, `static.manifest`"), manifest("gate.t1.real"))[0]
    assert not K.verdict(README.format("`static.manifest`"), manifest("gate.t1.real", "gate.runs.real"))[0]
    assert not K.verdict(README.format("`static.docs`"), manifest())[0]
    assert not K.verdict("no verdict line\n", manifest("gate.t1.real"))[0]


def test_certify_fails_on_a_kit_failure_it_does_not_accept():
    sh = (ROOT / "scripts/certify.sh").read_text()
    assert 'if scripts/kit_live.sh "$SHA"' in sh and 'scripts/kit_tradeoff_only.py "$EVIDENCE"' in sh
    assert '[ "${PIPESTATUS[0]}" = 0 ] || fail=1' in sh
