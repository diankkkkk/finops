#!/usr/bin/env python3
"""Ask the same question of the governed and the ungoverned Genie Agent, and print both answers.

This is the demo's central claim reduced to a script, and it is the thing to run before any
demonstration. If the governed agent stops answering on an ultimate basis, or stops saying which basis
it used, the ontology has regressed and the Maturity Ladder will not land.

    python3 scripts/ab_test.py                          # the central question, both agents
    python3 scripts/ab_test.py --question "..."         # any question
    python3 scripts/ab_test.py --agent Actuarial        # one agent only

Uses the Genie Conversation API, which is per-Agent. `databricks genie ask` talks to Genie One and
cannot target a specific Agent, so it is not usable for the A/B contrast.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time

# Deployment-specific values come from the environment; nothing is hard-coded.
#   DATABRICKS_PROFILE   CLI profile (optional; falls back to the CLI's own resolution)
#   DEMO_CATALOG / DEMO_SCHEMA   the provisioned catalog and schema
PROFILE_ARGS = ["--profile", os.environ["DATABRICKS_PROFILE"]] if os.environ.get("DATABRICKS_PROFILE") else []


def _env(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        sys.exit(f"{name} is not set (the provisioned catalog/schema for this deployment).")
    return value


def _q(name: str) -> str:
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"


FQ = f"{_q(_env('DEMO_CATALOG'))}.{_q(_env('DEMO_SCHEMA'))}"

CENTRAL_QUESTION = (
    "What was our loss ratio for Commercial General Liability, accident year 2025?"
)
POLL_SECONDS = 5
MAX_WAIT_SECONDS = 180


def sh(args: list[str]) -> str:
    return subprocess.run(args, capture_output=True, text=True).stdout


def api(method: str, path: str, body: dict | None = None):
    cmd = ["databricks", "api", method, path, *PROFILE_ARGS]
    if body is not None:
        cmd += ["--json", json.dumps(body)]
    out = sh(cmd)
    try:
        return json.loads(out or "{}")
    except json.JSONDecodeError:
        return {"error": out[:400]}


def agents() -> list[dict]:
    out = sh(["databricks", "experimental", "aitools", "tools", "query",
              f"SELECT agent_title, agent_kind, space_id FROM {FQ}.ontology_genie_agents "
              f"ORDER BY agent_kind DESC, agent_title", *PROFILE_ARGS])
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        sys.exit(f"Could not read the agent registry. Has notebook 07 run?\n{out[:400]}")


def ask(space_id: str, question: str) -> dict:
    """Start a conversation and poll to completion. Returns the final message."""
    started = api("post", f"/api/2.0/genie/spaces/{space_id}/start-conversation",
                  {"content": question})
    conv = started.get("conversation_id") or (started.get("conversation") or {}).get("id")
    msg = started.get("message_id") or (started.get("message") or {}).get("id")
    if not conv or not msg:
        return {"error": f"could not start conversation: {json.dumps(started)[:300]}"}

    deadline = time.time() + MAX_WAIT_SECONDS
    while time.time() < deadline:
        m = api("get", f"/api/2.0/genie/spaces/{space_id}/conversations/{conv}/messages/{msg}")
        status = m.get("status")
        if status in ("COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"):
            return m
        time.sleep(POLL_SECONDS)
    return {"error": f"timed out after {MAX_WAIT_SECONDS}s"}


def render(message: dict) -> tuple[str, str, str]:
    """Pull (prose, sql, result-preview) out of a completed message."""
    if message.get("error"):
        return f"ERROR: {message['error']}", "", ""
    prose_parts, sql, preview = [], "", ""
    for att in (message.get("attachments") or []):
        if txt := (att.get("text") or {}).get("content"):
            prose_parts.append(txt)
        q = att.get("query") or {}
        if q.get("query"):
            sql = q["query"]
        if q.get("description"):
            prose_parts.append(q["description"])
    if c := message.get("content"):
        if not prose_parts:
            prose_parts.append(c)
    return ("\n".join(prose_parts).strip() or "(no prose returned)", sql, preview)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--question", default=CENTRAL_QUESTION)
    ap.add_argument("--agent", help="substring of an agent title; default asks governed + raw")
    args = ap.parse_args()

    registry = agents()
    if args.agent:
        targets = [a for a in registry if args.agent.lower() in a["agent_title"].lower()]
    else:
        # The contrast: the Actuarial agent versus the ungoverned control.
        targets = [a for a in registry
                   if a["agent_kind"] == "raw" or "Actuarial" in a["agent_title"]]
        targets.sort(key=lambda a: a["agent_kind"])      # governed first, raw second

    if not targets:
        sys.exit("No matching agents.")

    print("=" * 78)
    print(f"QUESTION: {args.question}")
    print("=" * 78)

    for a in targets:
        label = "GOVERNED (ontology-backed)" if a["agent_kind"] == "governed" else "RAW (no semantics)"
        print(f"\n{'-' * 78}\n{label} — {a['agent_title']}\n{'-' * 78}")
        prose, sql, _ = render(ask(a["space_id"], args.question))
        print(prose)
        if sql:
            print("\n  SQL it generated:")
            for line in sql.splitlines():
                print(f"    {line}")

    print(f"\n{'=' * 78}")
    print("What to look for: the governed agent should answer on an ULTIMATE basis and SAY SO,")
    print("because General Liability is long-tail. The raw agent has no IBNR available at all,")
    print("so it cannot reach the right number from that schema by any query.")
    print("=" * 78)
    return 0


if __name__ == "__main__":
    sys.exit(main())
