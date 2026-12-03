"""AC-6: "Show data sources" off shows no product name; on, every rail row carries an Xray tag.

The DOM half runs the vitest suite `ui/test/reveal.test.tsx` (every screen, toggle off, on, off,
plus the approved proposal and navigation), which renders the real route tree on recorded mock
responses. Planted-failure check: rendering the tags CSS-hidden (`xrayOn={false}`) instead of not
at all fails all five cases. The API half guards the text the screens print verbatim (titles,
findings, trail sources): no product name may arrive from the backend either.
"""

import json
import os
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from .conftest import APP_DIR

PRODUCT_NAMES = ["Model Serving", "Lakebase", "MLflow", "Unity Catalog", "AI Gateway"]
PATTERN = re.compile("|".join(n.replace(" ", "[ _]") for n in PRODUCT_NAMES), re.IGNORECASE)
HERO = 4100231


@pytest.mark.timeout(120)
def test_toggle_hides_then_reveals_platform():
    assert shutil.which("bun"), "bun is not on PATH"
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    r = subprocess.run(["bun", "run", "test", "reveal"], cwd=APP_DIR, env=env, capture_output=True, text=True, timeout=110)
    out = r.stdout + r.stderr
    assert r.returncode == 0, out[-3000:]
    assert re.search(r"Tests\s+10 passed", out), out[-1500:]  # + P1-4 source tag (10/24) and the round 3 provenance cases


def test_api_text_names_no_product(client):
    bodies = [
        client.get("/api/feed", params={"limit": 60}),
        client.get(f"/api/auth/{HERO}"),
        client.get("/api/comparison"),
        client.get("/api/proposals"),
        client.post("/api/routing", json={"proposal_id": "prop-0001"}),
    ]
    p = bodies[3].json()["proposals"][0]
    client.post(f"/api/proposals/{p['proposal_id']}/approve", json={"proposal_hash": p["proposal_hash"]})
    bodies.append(client.get("/api/proposals"))
    for resp in bodies:
        hits = sorted({m.group(0) for m in PATTERN.finditer(resp.text)})
        assert not hits, f"{resp.request.method} {resp.request.url.path} names {hits}"


# AC-25 (Phase A half): the voice and integrity rules on live payloads, from the AC-2 fakes. The DOM half on
# live payloads is the deployed app (Phase B); in Phase A the vitest suite renders mock payloads, and AC-2
# pins live to the same shape.
EM_DASH = "—"
# Sentence-level first person: a standalone "I", or we/our/us/me/my/mine in any case.
FIRST_PERSON = re.compile(r"\bI\b|\bI'(?:m|ve|ll|d)\b|\b(?:we|we're|we've|our|ours|us|me|my|mine)\b", re.IGNORECASE)
UI_DIR = APP_DIR / "src/fraud_false_decline_demo/ui"
BACKEND_DIR = APP_DIR / "src/fraud_false_decline_demo/backend"


def _first_person(text: str) -> list[str]:
    # "I" must be the capital letter; the other forms are case-insensitive.
    return [m.group(0) for m in FIRST_PERSON.finditer(text) if m.group(0).lower() != "i" or m.group(0) == "I"]


def _responses(bodies: dict) -> list[dict]:
    return [*(i["response"] for i in bodies["feed"]["items"]), bodies["auth"]["response"], bodies["auth_rescored"]["response"]]


def _card_text(p: dict) -> list[str]:
    """What the proposal card and the trail print verbatim from the record."""
    return [p["title"], p["finding"], p["replay"]["window"], *(t[k] for t in p["trail"] for k in ("event", "source"))]


def test_live_payloads_voice_and_integrity(monkeypatch):
    from fraud_false_decline_demo.backend.app import app
    from fraud_false_decline_demo.backend.contract import DISCLAIMER, VENDOR_SOURCES

    from .test_live_datasource import APPROVER, _call_all, _validated, live_source

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    source, plane, bp = live_source(json_strings=False)
    with TestClient(app) as c:
        app.state.datasource = source
        bodies = {k: _validated(k, v) for k, v in _call_all(c, APPROVER, bp.record.proposal_digest,
                                                           plane.tables.history[0]["authorization_id"]).items()}
    assert bodies["feed"]["data_mode"] == "live"
    texts = {k: json.dumps(v, ensure_ascii=False) for k, v in bodies.items()}

    # Zero em dashes in any live payload, so none can reach a screen from the backend.
    assert [k for k, t in texts.items() if EM_DASH in t] == []

    # No product name in any live payload (the toggle-off screens print these fields verbatim).
    hits = {k: sorted({m.group(0) for m in PATTERN.finditer(t)}) for k, t in texts.items()}
    assert {k: h for k, h in hits.items() if h} == {}

    # No first person on the card or the trail, pending and approved.
    proposals = [*bodies["proposals"]["proposals"], *bodies["proposals_after"]["proposals"], bodies["approve"]["proposal"]]
    assert proposals and {p["status"] for p in proposals} == {"pending_approval", "approved"}
    for p in proposals:
        found = [w for s in _card_text(p) for w in _first_person(s)]
        assert found == [], (p["proposal_id"], p["status"], found)

    # Vendor scores are simulated, the issuer model is not, and every response carries the disclaimer, whose
    # wording keeps the recommendation advisory.
    responses = _responses(bodies)
    assert len(responses) >= 3
    for r in responses:
        assert {s["source"]: s["simulated"] for s in r["scores"]} == {s: s in VENDOR_SOURCES for s in (*VENDOR_SOURCES, "issuer_inhouse")}
        assert r["disclaimer"] == DISCLAIMER
    assert "Score and recommendation only" in DISCLAIMER and "simulated" in DISCLAIMER


def test_ui_and_card_copy_have_no_em_dash():
    """Every UI string and every backend copy source (Python and fixtures), by file. Generated files included:
    an em dash in an OpenAPI description would reach the client too."""
    roots = [(UI_DIR, ("*.ts", "*.tsx", "*.css", "*.json")), (BACKEND_DIR, ("*.py", "*.json"))]
    # kit-ui/ is the kit 1.2.0 console UI vendored verbatim (its CSS comments use em dashes; no rendered content does).
    files = [f for root, globs in roots for g in globs for f in root.rglob(g)
             if "node_modules" not in f.parts and "kit-ui" not in f.parts]
    assert len(files) > 20
    assert [str(f.relative_to(APP_DIR)) for f in files if EM_DASH in f.read_text(encoding="utf-8")] == []


def test_first_person_check_is_not_vacuous():
    assert _first_person("I approved it") == ["I"]
    assert _first_person("We found our pattern") == ["We", "our"]
    assert _first_person("Applies to new authorizations in two segments. Status: pending. Issuer model.") == []
