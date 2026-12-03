"""scripts/walk_live.py (lane AC A4) on its pure parts: the hero case comes from the inject-next response, the
walk covers beats 1 to 3 on that case, the banned-text check catches the copy rules, and nothing in the script
can approve. Playwright is imported only inside main(), so these run without a browser."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "walk_live.py"
# The app's own recorded InjectOut body (written by app/scripts/dump_ui_snapshot.py from the FastAPI route).
UI_SNAPSHOT = ROOT / "app" / "src" / "fraud_false_decline_demo" / "ui" / "test" / "api-snapshot.json"


@pytest.fixture(scope="module")
def walk():
    spec = importlib.util.spec_from_file_location("walk_live", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def inject():
    return json.loads(UI_SNAPSHOT.read_text())["POST /api/feed/inject-next approved"]["body"]


def test_hero_case_comes_from_the_inject_response(walk, inject):
    case = walk.hero_case(inject)
    assert case["authorization_id"] == inject["item"]["request"]["authorization_id"]
    assert case["segment_code"] == inject["item"]["response"]["segment_code"]
    assert case["picked_at"] == inject["picked_at"] and case["pick_id"] == inject["pick_id"]
    walked = walk.paths(case)
    assert [n for n, _, _ in walked] == ["1-feed", "1-detail", "2-comparison", "3-proposals"]
    assert ("1-detail", f"/auth/{case['authorization_id']}") in [(n, p) for n, p, _ in walked]
    assert ("2-comparison", f"/comparison?segment={case['segment_code']}") in [(n, p) for n, p, _ in walked]


def test_no_mock_authorization_id_in_the_walk(walk):
    # Every id in a walked path is filled from the case; the old walker's fixed mock id is gone.
    src = SCRIPT.read_text()
    assert "4100231" not in src and "4113982" not in src
    assert all("{" in p for n, p, _ in walk.BEATS if n == "1-detail")


def test_banned_text_catches_the_copy_rules(walk):
    assert walk.banned("Decided by Network score, routing v1. Issuer model 141.") == []
    assert walk.banned("network_di said so \u2014 then DI") == ["DI", "network_di", "\u2014"]
    assert walk.banned("Plaid and Mastercard") == ["Mastercard", "Plaid"]


def test_the_walk_never_approves():
    src = SCRIPT.read_text()
    for control in ("/approve", "Approve routing change", "Confirm and approve", "confirm-approve", "proposal-primary",
                    "/api/routing"):
        assert control not in src, control
