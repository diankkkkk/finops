"""Rehearsal bot (SCALE-UP B, 2026-10-24): prove beats 1 to 4 on the live demo after every deploy. The one step it
never takes is the Approve: approval is a person, by design, so the bot stops, prints who it is waiting on, and
polls read-only until a person approves or the wait times out.

Run from a laptop with the CLI profile: scripts/rehearse.sh (after scripts/demo_reset.sh).

Steps:
0. preflight.run_checks (grants and Genie optional): every check must pass before the beats run.
1. Beat 1: the latest fraud_ops.injector_pick row is a good hero-cohort authorization that routing version N declined,
   and the live GET /api/auth/{id} agrees on the authorization, its segment and its network score.
2. Beat 2: GET /api/source-matrix and GET /api/comparison/cohort both name the champion T4 run (the newest
   passing unplanted T4 row in fraud_ops.gate_run whose config has no candidate_version), and that row passed.
3. Beat 3: exactly one pending proposal; its numbers trace to fraud_ops.gate_run (preflight.check_proposal_traces), and
   the dock's GET /api/standup carries the same numbers: the replay's good customers approved, revenue kept and
   fraud caught before and after, and the champion T4's false-decline rates.
4. (Human) waits for the Approve on that proposal, read-only.
5. Beat 4: POST /api/feed/inject-next (a demo action) sends the picked authorization again; the response must be
   recommend approve at routing version N+1, the pick's saved response decline at N, and
   GET /api/proposals/{id}/reconstruct must name the approver and the version step N to N+1.
6. Writes docs/rehearsals/<ts>.md: PASS or FAIL per beat, every number with the row or route it came from.
With --reset-after, runs the demo_reset job at the end (the deployer's job, never the bot's own write).
With --dry-run, stops after the human step is reached: no wait, no inject, no reset. With
--continue-after-preflight, beats 1 to 3 are still read after a failed preflight (diagnosis only: never waits or injects).
"""
import argparse
import json
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.demo import preflight  # noqa: E402

REPORTS = ROOT / "docs" / "rehearsals"
WAIT_S, POLL_S = 900, 10


@dataclass
class Beat:
    name: str
    ok: bool
    detail: str
    numbers: list = field(default_factory=list)  # (label, value, source)


def _json(v):
    return json.loads(v) if isinstance(v, str) else v


def _pct(x):
    return f"{float(x) * 100:.1f}%"


def _count(n):
    return f"{int(n):,}"


def _usd(x):
    return f"${abs(float(x)):,.2f}"


def latest_pick(p):
    rows = p.sql(f"SELECT pick_id, authorization_id, routing_version, response, context, t4_run_id, t_star "
                 f"FROM {p.t('fraud_ops', 'injector_pick')} ORDER BY picked_at DESC LIMIT 1")
    if not rows:
        raise LookupError("no fraud_ops.injector_pick row")
    r = dict(rows[0])
    r["response"], r["context"] = _json(r["response"]), _json(r["context"])
    return r


def champion_t4(p):
    """The newest passing unplanted champion T4 row (no candidate_version in its config), as the app reads it."""
    rows = p.sql(f"SELECT run_id, passed, metrics, git_sha FROM {p.t('fraud_ops', 'gate_run')} WHERE gate_id = 'T4' "
                 "AND plant = 'none' AND passed AND get_json_object(config, '$.candidate_version') IS NULL "
                 "ORDER BY run_ts DESC LIMIT 1")
    if not rows:
        raise LookupError("no passing champion T4 row in fraud_ops.gate_run")
    r = dict(rows[0])
    r["metrics"] = _json(r["metrics"])
    return r


# --- the beats: each returns a Beat ---

def beat1(p, ctx):
    pick = latest_pick(p)
    ctx["pick"] = pick
    resp, c = pick["response"], pick["context"]
    auth_id = int(pick["authorization_id"])
    net = next(s["score"] for s in resp["scores"] if s["source"] == "network_di")
    a = p.api("GET", f"/api/auth/{auth_id}")
    live_net, live_seg = float(a["request"]["network_di_score"]), a["response"]["segment_code"]
    src = f"fraud_ops.injector_pick {pick['pick_id']}"
    numbers = [("authorization", auth_id, src), ("segment", resp["segment_code"], src),
               ("network score", net, src), ("routing version at pick", pick["routing_version"], src),
               ("recommendation at pick", resp["recommendation"], src),
               ("cardholder", c.get("cardholder_name"), f"GET /api/auth/{auth_id}")]
    problems = []
    if resp["recommendation"] != "decline":
        problems.append(f"pick recommendation {resp['recommendation']}, want decline")
    if not c.get("is_hero_cohort") or c.get("is_fraud"):
        problems.append("pick is not a good hero-cohort authorization")
    if int(a["request"]["authorization_id"]) != auth_id or live_seg != resp["segment_code"] or abs(live_net - float(net)) > 1e-6:
        problems.append(f"live auth {a['request']['authorization_id']} {live_seg} {live_net} disagrees with the pick")
    detail = "; ".join(problems) or (f"{c.get('cardholder_name')} {auth_id} in {resp['segment_code']}: network "
                                     f"{net:.1f} declined at routing v{pick['routing_version']}")
    return Beat("Beat 1: a good customer just got declined", not problems, detail, numbers)


def beat2(p, ctx):
    t4 = champion_t4(p)
    ctx["t4"] = t4
    m = p.api("GET", "/api/source-matrix")
    c = p.api("GET", "/api/comparison/cohort")
    hero = [r for r in m["rows"] if r["segment_code"] in m["hero_segments"]]
    numbers = [("champion T4 run", t4["run_id"], "fraud_ops.gate_run"), ("matrix run", m["t4_run_id"], "GET /api/source-matrix"),
               ("tiles run", c.get("t4_run_id"), "GET /api/comparison/cohort")]
    numbers += [(f"{r['segment_code']} {r['source']} FDR", _pct(r["fdr"]), f"GET /api/source-matrix ({m['t4_run_id']})")
                for r in hero if r.get("fdr") is not None and r["source"] in ("network_di", "issuer_inhouse")]
    problems = []
    if m["t4_run_id"] != t4["run_id"]:
        problems.append(f"matrix reads {m['t4_run_id']}, champion T4 is {t4['run_id']}")
    if c.get("t4_run_id") != t4["run_id"]:
        problems.append(f"tiles read {c.get('t4_run_id')}, champion T4 is {t4['run_id']}")
    if not hero:
        problems.append("no hero-segment rows in the matrix")
    return Beat("Beat 2: no single source wins everywhere", not problems,
                "; ".join(problems) or f"matrix and tiles both trace to champion T4 {t4['run_id']}", numbers)


def beat3(p, ctx):
    pend = preflight.pending_in_app(p)
    if len(pend) != 1:
        return Beat("Beat 3: the agent found the pattern", False, f"{len(pend)} pending proposals, need exactly 1")
    prop = ctx["proposal"] = pend[0]
    traced_ok, traced = preflight.check_proposal_traces(p, {"current": preflight.supersede.current_pending(p.store(), p.catalog)[0]})
    r = prop["replay"]
    # Demo PRD Rev 3 §4: the dock leads with the routing-segment population (fraud_ops.t4_offline_result), not the T4 gate row.
    pop = p.api("GET", f"/api/cases/{prop['segment_codes'][0]}")
    expected = {"good customers approved": (_count(r["approvals_recovered"]), "proposal replay"),
                "revenue kept": (_usd(r["revenue_kept"]), "proposal replay"),
                "fraud caught before": (_count(r["fraud_caught_baseline"]), "proposal replay"),
                "fraud caught after": (_count(r["fraud_caught_proposed"]), "proposal replay"),
                "today's false-decline rate": (_pct(pop["fdr_baseline"]), f"fraud_ops.t4_offline_result {pop['t4_run_id']}"),
                "issuer model false-decline rate": (_pct(pop["fdr_inhouse"]), f"fraud_ops.t4_offline_result {pop['t4_run_id']}")}
    s = p.api("GET", "/api/standup")
    said = " ".join(x["text"] for x in s.get("sentences") or s.get("lines") or [])
    missing = [f"{k} {v}" for k, (v, _) in expected.items() if v not in said]
    numbers = [(k, v, src) for k, (v, src) in expected.items()]
    numbers.append(("proposal", prop["proposal_id"], "GET /api/proposals"))
    numbers.append(("segments", ", ".join(prop["segment_codes"]), "GET /api/proposals"))
    problems = ([] if traced_ok else [traced]) + ([f"the dock's brief lacks {', '.join(missing)}"] if missing else [])
    detail = "; ".join(problems) or f"{prop['proposal_id']} on {len(prop['segment_codes'])} segments; {traced}; the dock says the same numbers"
    return Beat("Beat 3: the agent found the pattern", not problems, detail, numbers)


def wait_for_approval(p, proposal_id, *, wait_s=WAIT_S, poll_s=POLL_S, sleep=time.sleep, clock=time.monotonic, say=print):
    """Read-only: polls GET /api/proposals until the proposal is approved. Never approves."""
    say(f"waiting for a human Approve on {proposal_id} (up to {wait_s} s)")
    deadline = clock() + wait_s
    while True:
        props = preflight._items(p.api("GET", "/api/proposals"), "proposals")
        status = next((x["status"] for x in props if x["proposal_id"] == proposal_id), None)
        if status == "approved":
            return True, "approved"
        if status not in ("pending_approval", None) or clock() >= deadline:
            return False, f"status {status} after the wait"
        sleep(poll_s)


def beat4(p, ctx):
    pick, prop = ctx["pick"], ctx["proposal"]
    n = int(pick["routing_version"])
    out = p.api("POST", "/api/feed/inject-next")
    item, saved = out["item"], out["picked_at"]
    rec = p.api("GET", f"/api/proposals/{prop['proposal_id']}/reconstruct")
    src = "POST /api/feed/inject-next"
    numbers = [("authorization", item["request"]["authorization_id"], src),
               ("recommendation now", item["response"]["recommendation"], src),
               ("routing version now", item["response"]["routing_version"], src),
               ("recommendation at pick", saved["recommendation"], src),
               ("approver", rec.get("approver_email"), f"GET /api/proposals/{prop['proposal_id']}/reconstruct"),
               ("versions", f"{rec.get('before_version')} to {rec.get('after_version')}", "reconstruct")]
    problems = []
    if int(item["request"]["authorization_id"]) != int(pick["authorization_id"]):
        problems.append(f"injected {item['request']['authorization_id']}, picked {pick['authorization_id']}")
    if item["response"]["recommendation"] != "approve" or str(item["response"]["routing_version"]) != str(n + 1):
        problems.append(f"now {item['response']['recommendation']} at v{item['response']['routing_version']}, want approve at v{n + 1}")
    if saved["recommendation"] != "decline" or str(saved["routing_version"]) != str(n):
        problems.append(f"saved {saved['recommendation']} at v{saved['routing_version']}, want decline at v{n}")
    if not rec.get("approver_email") or str(rec.get("after_version")) != str(n + 1):
        problems.append(f"reconstruct names {rec.get('approver_email')!r} and version {rec.get('after_version')}")
    detail = "; ".join(problems) or (f"{item['request']['authorization_id']} declined at v{n}, recommended for approval "
                                     f"at v{n + 1}; approved by {rec['approver_email']}")
    return Beat("Beat 4: a person approves", not problems, detail, numbers)


def _safe(name, fn, *a):
    try:
        return fn(*a)
    except Exception as e:  # a beat that cannot run is a FAIL, never a skip
        return Beat(name, False, f"{type(e).__name__}: {e}")


def run(p, *, expect_sha, dry_run=False, wait_s=WAIT_S, skip_genie=True, skip_grants=True, sleep=time.sleep,
        clock=time.monotonic, say=print, continue_after_preflight=False):
    checks = preflight.run_checks(p, expect_sha=expect_sha, skip_grants=skip_grants, skip_genie=skip_genie)
    pre = Beat("Preflight", all(c.ok for c in checks),
               "all checks pass" if all(c.ok for c in checks) else "; ".join(f"{c.name}: {c.detail}" for c in checks if not c.ok))
    beats, ctx = [pre], {}
    if not pre.ok and not continue_after_preflight:
        return beats, "stopped: preflight failed"
    for name, fn in (("Beat 1: a good customer just got declined", beat1), ("Beat 2: no single source wins everywhere", beat2),
                     ("Beat 3: the agent found the pattern", beat3)):
        beats.append(_safe(name, fn, p, ctx))
    if not all(b.ok for b in beats[1:]):
        return beats, "stopped: a beat before the approval failed"
    if not pre.ok:  # diagnosis only: never wait for an approval or inject on a demo that failed its preflight
        return beats, "stopped after beat 3: preflight failed (read-only diagnosis)"
    pid = ctx["proposal"]["proposal_id"]
    if dry_run:
        say(f"waiting for a human Approve on {pid} (dry run: not waiting, not injecting)")
        return beats, f"dry run: stopped at the human Approve on {pid}"
    ok, why = wait_for_approval(p, pid, wait_s=wait_s, sleep=sleep, clock=clock, say=say)
    beats.append(Beat("Human: Approve", ok, f"{pid} {why}"))
    if not ok:
        return beats, "stopped: no approval"
    beats.append(_safe("Beat 4: a person approves", beat4, p, ctx))
    return beats, "complete"


def render(beats, outcome, when, sha):
    lines = [f"# Rehearsal, {when:%Y-%m-%d %H:%M}Z", "", f"Deployed SHA {sha[:7]}. Outcome: {outcome}.", "",
             "| Step | Result | Detail |", "|---|---|---|"]
    lines += [f"| {b.name} | {'PASS' if b.ok else 'FAIL'} | {b.detail} |" for b in beats]
    for b in beats:
        if b.numbers:
            lines += ["", f"## {b.name}", "", "| Value | Number | Source |", "|---|---|---|"]
            lines += [f"| {k} | {v} | {s} |" for k, v, s in b.numbers]
    return "\n".join(lines) + "\n"


def reset(target, profile, runner=subprocess.run):
    r = runner(["databricks", "bundle", "run", "demo_reset", "-t", target, "-p", profile], cwd=ROOT,
               capture_output=True, text=True)
    return r.returncode == 0, (r.stdout or r.stderr or "").strip()[-200:]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", default="disputes")
    ap.add_argument("--profile", default="disputes-demo")
    ap.add_argument("--expect-sha", default=None, help="git SHA the deployed jobs must carry (default: HEAD)")
    ap.add_argument("--dry-run", action="store_true", help="stop at the human Approve: no wait, no inject, no reset")
    ap.add_argument("--wait", type=int, default=WAIT_S, help="seconds to wait for the Approve")
    ap.add_argument("--with-genie", action="store_true", help="include the Genie preflight check")
    ap.add_argument("--reset-after", action="store_true", help="run demo_reset at the end (not with --dry-run)")
    ap.add_argument("--continue-after-preflight", action="store_true",
                    help="read beats 1 to 3 even when the preflight fails (diagnosis; never waits or injects)")
    args = ap.parse_args(argv)
    sha = args.expect_sha or preflight.git_head()
    p = preflight.LiveProbe(args.target, args.profile)
    beats, outcome = run(p, expect_sha=sha, dry_run=args.dry_run, wait_s=args.wait, skip_genie=not args.with_genie,
                         continue_after_preflight=args.continue_after_preflight)
    if args.reset_after and not args.dry_run:
        ok, out = reset(args.target, args.profile)
        beats.append(Beat("demo_reset", ok, out))
    when = datetime.now(timezone.utc)
    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / f"{when:%Y-%m-%dT%H%MZ}{'-dry' if args.dry_run else ''}.md"
    path.write_text(render(beats, outcome, when, sha))
    for b in beats:
        print(f"{'PASS' if b.ok else 'FAIL'}  {b.name}: {b.detail}")
    print(f"\n{outcome}. Report: {path}")
    return 0 if all(b.ok for b in beats) else 1


if __name__ == "__main__":
    sys.exit(main())
