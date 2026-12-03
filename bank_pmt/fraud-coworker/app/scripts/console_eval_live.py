"""Live check for the dock's agent console. Run by the integrator against a deployed app. Not run here.

    python scripts/console_eval_live.py --url https://<app-url> --profile <databricks-cli-profile>

(1) GETs the ghost completion for five partial inputs and prints each.
(2) Streams six demo questions from /api/console/ask and prints the plan steps, the tools, and the first 200 characters
    of the answer. A question passes when it was answered from tools with no refusal.

The bearer token comes from `databricks auth token --profile`. Nothing here writes; it only reads the console routes.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import urllib.parse
import urllib.request

PARTIALS = ["Why was", "Which score", "How many good", "What would the", "How has the"]
QUESTIONS = [
    "Why was Avery T. declined?",
    "What does the pending change do?",
    "What changed in routing, and who approved it?",
    "Which score source over-declines which customers?",
    "How many good customers did the approved change stop declining, and did we still catch the fraud?",
    "How has the false decline rate for the hero cohort trended week by week?",
]


def token(profile: str) -> str:
    out = subprocess.run(["databricks", "auth", "token", "--profile", profile], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)["access_token"]


def get(url: str, params: dict[str, str], bearer: str, timeout: float = 30.0) -> bytes:
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}", headers={"Authorization": f"Bearer {bearer}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (the integrator's own app URL)
        return r.read()


def frames(raw: bytes) -> list[tuple[str, dict]]:
    out = []
    for block in raw.decode().split("\n\n"):
        event, data = None, None
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        if event and data is not None:
            out.append((event, data))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True, help="the deployed app's base URL")
    ap.add_argument("--profile", required=True, help="a Databricks CLI profile for the analyst")
    args = ap.parse_args()
    base = args.url.rstrip("/")
    bearer = token(args.profile)

    print("== ghost completions ==")
    for partial in PARTIALS:
        body = json.loads(get(f"{base}/api/console/ghost", {"q": partial, "context": "{}"}, bearer))
        print(f"{partial!r} -> {body.get('completion', '')!r}")

    print("\n== demo questions ==")
    failed = 0
    for q in QUESTIONS:
        events = frames(get(f"{base}/api/console/ask", {"q": q, "context": "{}"}, bearer, timeout=120))
        steps = [d.get("label") or d.get("tool") for e, d in events if e == "plan_step" and d.get("phase") == "running"]
        final = next((d for e, d in reversed(events) if e == "done"), {})
        tools = [c["name"] for c in final.get("tool_calls", []) if c.get("ok")]
        refused = bool(final.get("refused")) or final.get("fallback_reason") is not None
        ok = bool(tools) and not refused
        failed += 0 if ok else 1
        print(f"\nQ: {q}\n  plan: {steps}\n  tools: {tools}\n  answer: {str(final.get('answer', ''))[:200]!r}")
        print(f"  {'PASS' if ok else 'FAIL'}: answered from tools, no refusal")
    print(f"\n{len(QUESTIONS) - failed}/{len(QUESTIONS)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
