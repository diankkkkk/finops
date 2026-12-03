"""AC-25, Phase B half (NFR-7, NFR-8): the voice and integrity checks of app/tests/test_reveal_toggle.py
(test_live_payloads_voice_and_integrity), run on the deployed app's live payloads instead of fakes.

The constants are read from the app's own contract and test module (AST, no app import: the root
environment has no FastAPI), so the two halves cannot drift apart.
"""
import ast
import json
import re

import pytest
import requests

from tests.gates.conftest import REPO
from tests.gates.test_gate2_app_live import deployed_app_name

APP = REPO / "app"
EM_DASH = "—"


def module_constants(path, *names):
    values = {}
    for node in ast.parse(path.read_text()).body:
        target = node.target if isinstance(node, ast.AnnAssign) else (node.targets[0] if isinstance(node, ast.Assign) else None)
        if isinstance(target, ast.Name) and target.id in names and node.value is not None:
            values[target.id] = node.value
    return values


_contract = module_constants(APP / "src/fraud_false_decline_demo/backend/contract.py", "DISCLAIMER", "VENDOR_SOURCES")
DISCLAIMER = ast.literal_eval(_contract["DISCLAIMER"])
VENDOR_SOURCES = tuple(ast.literal_eval(_contract["VENDOR_SOURCES"]))
_voice = module_constants(APP / "tests/test_reveal_toggle.py", "PRODUCT_NAMES", "FIRST_PERSON")
PRODUCT_NAMES = ast.literal_eval(_voice["PRODUCT_NAMES"])
PATTERN = re.compile("|".join(n.replace(" ", "[ _]") for n in PRODUCT_NAMES), re.IGNORECASE)
FIRST_PERSON = re.compile(ast.literal_eval(_voice["FIRST_PERSON"].args[0]), re.IGNORECASE)


def first_person(text):
    return [m.group(0) for m in FIRST_PERSON.finditer(text) if m.group(0).lower() != "i" or m.group(0) == "I"]


def card_text(p):
    return [p["title"], p["finding"], p["replay"]["window"], *(t[k] for t in p["trail"] for k in ("event", "source"))]


@pytest.fixture(scope="module")
def bodies(ws):
    app = ws.apps.get(deployed_app_name())
    headers = ws.config.authenticate()

    def get(path):
        r = requests.get(app.url.rstrip("/") + path, headers=headers, timeout=60, allow_redirects=False)
        assert r.status_code == 200, f"{path}: {r.status_code} {r.text[:300]}"
        return r.json()

    out = {"feed": get("/api/feed"), "comparison": get("/api/comparison"), "proposals": get("/api/proposals"),
           "routing": get("/api/routing"), "source_matrix": get("/api/source-matrix")}
    items = out["feed"]["items"]
    assert items, "the live feed is empty: start the feed (POST /api/feed/start) or send one injected authorization"
    out["auth"] = get(f"/api/auth/{items[0]['request']['authorization_id']}")
    return out


def test_live_payloads_voice_and_integrity(bodies):
    assert bodies["feed"]["data_mode"] == "live"
    texts = {k: json.dumps(v, ensure_ascii=False) for k, v in bodies.items()}

    assert [k for k, t in texts.items() if EM_DASH in t] == []
    hits = {k: sorted({m.group(0) for m in PATTERN.finditer(t)}) for k, t in texts.items()}
    assert {k: h for k, h in hits.items() if h} == {}

    proposals = bodies["proposals"]["proposals"]
    assert proposals, "no proposal yet: press Run now (AC-11) before this check"
    for p in proposals:
        found = [w for s in card_text(p) for w in first_person(s)]
        assert found == [], (p["proposal_id"], p["status"], found)

    responses = [*(i["response"] for i in bodies["feed"]["items"]), bodies["auth"]["response"]]
    for r in responses:
        assert {s["source"]: s["simulated"] for s in r["scores"]} == {s: s in VENDOR_SOURCES for s in (*VENDOR_SOURCES, "issuer_inhouse")}
        assert r["disclaimer"] == DISCLAIMER
    assert "Score and recommendation only" in DISCLAIMER and "simulated" in DISCLAIMER
