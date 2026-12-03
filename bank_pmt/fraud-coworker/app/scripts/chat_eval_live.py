"""Post the demo's chat questions to a live app and report, per question, the tools used, the source, any fallback,
the tokens and the first 200 characters of the answer. A question passes when it is answered from tools with no
fallback (the answer came from the gateway, at least one tool call ran, the answer is not a refusal, and no fallback
reason is set).

The questions and the screen each one is asked from are `tests/chat_eval_cases.py`, the same as the mock eval.

Usage (the integrator runs this; the test suite does not):
  python scripts/chat_eval_live.py --url https://<app-url> --profile <databricks-profile> [--auth-id 174200072492]
                                   [--only avery,close-6]

The bearer token is the output of `databricks auth token -p <profile>`. Exit status 1 when any question fails.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))

from tests.chat_eval_cases import CASES, render  # noqa: E402

ANSWER_CHARS = 200
TIMEOUT_S = 180


def bearer(profile: str) -> str:
    out = subprocess.run(["databricks", "auth", "token", "-p", profile], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)["access_token"]


def ask(url: str, token: str, question: str, screen: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps({"question": question, "history": [], "context": screen}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/api/chat", data=body, method="POST", headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
        return json.loads(r.read())


def passes(a: dict[str, Any]) -> bool:
    return bool(a["tool_calls"]) and a["source"] == "AI Gateway" and a["fallback_reason"] is None and not a["refused"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--url", required=True, help="the app's base URL")
    ap.add_argument("--profile", required=True, help="databricks CLI profile for the bearer token")
    ap.add_argument("--auth-id", type=int, default=174200072492, help="the authorization id the screen shows (beat 1)")
    ap.add_argument("--only", default="", help="comma-separated case keys to run")
    args = ap.parse_args(argv)
    only = {k for k in args.only.split(",") if k}
    token = bearer(args.profile)
    failed = 0
    for case in CASES:
        if only and case.key not in only:
            continue
        question, screen = render(case, args.auth_id)
        try:
            a = ask(args.url, token, question, screen)
        except urllib.error.HTTPError as e:
            print(f"[FAIL] {case.key}: {question}\n   http {e.code}: {e.reason}")
            failed += 1
            continue
        ok = passes(a)
        failed += 0 if ok else 1
        tools = ", ".join(c["name"] for c in a["tool_calls"]) or "none"
        print(f"[{'PASS' if ok else 'FAIL'}] {case.key}: {question}")
        print(f"   tools: {tools}")
        print(f"   source: {a['source']}  fallback: {a['fallback_reason'] or 'none'}  tokens: {a['tokens']}")
        print(f"   answer: {a['text'][:ANSWER_CHARS]}")
    print(f"{failed} failed" if failed else "all passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
