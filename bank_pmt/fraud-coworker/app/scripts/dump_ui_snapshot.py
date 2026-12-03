"""Record real mock-mode API responses for the frontend tests.

The vitest suite stubs `fetch` with these bodies, so the UI is tested against exactly what the
FastAPI routes return (gate 1 Interface shapes included), not a hand-written copy that can drift.

    uv run python scripts/dump_ui_snapshot.py        # from app/
"""

import json
import os
from pathlib import Path

from fastapi.testclient import TestClient

OUT = Path(__file__).resolve().parents[1] / "src/fraud_false_decline_demo/ui/test/api-snapshot.json"
FIXTURES = Path(__file__).resolve().parents[1] / "src/fraud_false_decline_demo/backend/fixtures"
FEED_LIMIT = 60


def main() -> None:
    os.environ["FRAUD_DEMO_DATA"] = "mock"
    from fraud_false_decline_demo.backend.app import app
    from fraud_false_decline_demo.backend.datasource import MockDataSource

    hero = json.loads((FIXTURES / "meta.json").read_text())["hero_authorization_id"]
    snap: dict = {}
    with TestClient(app) as c:
        def take(key: str, resp) -> dict:
            snap[key] = {"status": resp.status_code, "body": resp.json()}
            return snap[key]["body"]

        take("GET /api/me", c.get("/api/me"))
        take("GET /api/feed", c.get("/api/feed", params={"limit": FEED_LIMIT}))
        take("GET /api/feed/summary", c.get("/api/feed/summary", params={"limit": FEED_LIMIT}))
        take("POST /api/feed/start", c.post("/api/feed/start"))
        take("GET /api/feed streaming", c.get("/api/feed", params={"limit": FEED_LIMIT}))
        take("GET /api/feed/summary streaming", c.get("/api/feed/summary", params={"limit": FEED_LIMIT}))
        take("POST /api/feed/stop", c.post("/api/feed/stop"))
        hero_auth = take("GET /api/auth/hero", c.get(f"/api/auth/{hero}"))
        # G2: the recorded case note on the hero's version 1 response.
        take("GET /api/auth/hero/note", c.get(f"/api/auth/{hero}/note"))
        take("GET /api/cases hero", c.get(f"/api/cases/{hero_auth['response']['segment_code']}"))
        take("GET /api/comparison", c.get("/api/comparison"))
        take("GET /api/comparison/cohort", c.get("/api/comparison/cohort"))
        take("GET /api/comparison/t4", c.get("/api/comparison/t4"))
        take("GET /api/source-matrix", c.get("/api/source-matrix"))
        take("GET /api/routing", c.get("/api/routing"))
        proposals = take("GET /api/proposals", c.get("/api/proposals"))
        p = proposals["proposals"][0]
        take("POST /api/routing", c.post("/api/routing", json={"proposal_id": p["proposal_id"]}))
        take("POST /api/proposals/approve",
             c.post(f"/api/proposals/{p['proposal_id']}/approve", json={"proposal_hash": p["proposal_hash"]}))
        take("GET /api/proposals approved", c.get("/api/proposals"))
        # Gate 3 (CS-3 to CS-8): the coworker shell's reads. Standup and queue before and after the approval are
        # taken on a fresh mock below; the reconstruction of the approval just made, and spend.
        take("GET /api/proposals/reconstruct", c.get(f"/api/proposals/{p['proposal_id']}/reconstruct"))
        take("GET /api/spend", c.get("/api/spend"))
        take("POST /api/feed/inject-next approved", c.post("/api/feed/inject-next"))

        # G1: the Genie space, the recorded closing answer, and a question the mock has no record for.
        space = take("GET /api/genie/space", c.get("/api/genie/space"))
        take("POST /api/genie/ask", c.post("/api/genie/ask", json={"question": space["suggestions"][0]}))
        take("POST /api/genie/ask miss", c.post("/api/genie/ask", json={"question": "What is the weather?"}))

        # G3: the analyst chat's suggestions, each recorded answer, a recorded refusal and a question with no record.
        chat = take("GET /api/chat/suggestions", c.get("/api/chat/suggestions"))
        for i, q in enumerate(chat["suggestions"]):
            take(f"POST /api/chat {i}", c.post("/api/chat", json={"question": q}))
        take("POST /api/chat refusal", c.post("/api/chat", json={"question": "Switch T3PXTRV to the Plaid score."}))
        take("POST /api/chat miss", c.post("/api/chat", json={"question": "What is the weather?"}))

        # FR-13 on a fresh mock with a stepped clock: Run now ends pending (the fixture proposal waits), and
        # the agent attempt ends with the three refusals.
        t = [0.0]
        app.state.datasource = MockDataSource(clock=lambda: t[0])
        take("GET /api/standup", c.get("/api/standup"))
        take("GET /api/queue", c.get("/api/queue"))
        run = take("POST /api/agent/run", c.post("/api/agent/run"))
        take("GET /api/agent/runs/steps running", c.get(f"/api/agent/runs/{run['run_id']}/steps"))
        t[0] = 30.0
        take("GET /api/agent/runs/latest", c.get("/api/agent/runs/latest"))
        take("GET /api/agent/runs/steps done", c.get(f"/api/agent/runs/{run['run_id']}/steps"))
        attempt = take("POST /api/routing/agent-attempt", c.post("/api/routing/agent-attempt"))
        t[0] = 60.0
        take("GET /api/routing/agent-attempt", c.get(f"/api/routing/agent-attempt/{attempt['run_id']}"))

    snap["hero_authorization_id"] = hero
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(snap, indent=1, sort_keys=True) + "\n")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
