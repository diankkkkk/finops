"""Demo preflight (DEMO-OPS, 2026-10-22): read-only checks that every beat is ready. Run from a laptop with
the CLI profile: scripts/preflight.sh (after scripts/demo_reset.sh, or before the call).

Prints a PASS/FAIL table and exits non-zero on any FAIL. Nothing here writes: the grants check runs
verify_grants_gate2 (apply_grants.py --verify-only), and the Genie check asks the closing question as you.

Checks:
- app: RUNNING, its active deployment SUCCEEDED and newer than the last bundle deploy (else the app code is
  older than the bundle files), and the deployed jobs carry the expected git SHA (`--git-sha`, AC-23).
- data_mode live (/api/me); routing version 1 in the app (/api/routing) and in fraud.rule_version.
- exactly one pending proposal in the app, current by src/agent/supersede.py (its routing and its replay equal
  today's), with its T4 evidence the latest passing unplanted T4 row in fraud_ops.gate_run and its threshold that
  run's t*, and its card's revenue kept equal to fraud.replay_routing now.
- a current demo run exists (the latest fraud_ops.demo_run started_at; Reset the demo writes it) and the pending proposal
  was drafted in it (created_at at or after that start), so the screens show it.
- the injector pick is in a segment that proposal routes (beat 4).
- the feed is streaming, declines are 15 to 30% of the last 60 rows, and a hero-cohort false decline is there.
- Genie answers the closing question with rows; the scoring endpoint is READY; grants equal the IaC files.
"""
import argparse
import json
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.agent import supersede  # noqa: E402

CLOSING_QUESTION = "Which approved transactions came back as fraud chargebacks, and which score source would have caught them?"
FEED_ROWS, DECLINE_LOW, DECLINE_HIGH = 60, 0.15, 0.30
def _stamp(v):
    """A comparable UTC timestamp string from a datetime or an ISO string (seconds precision)."""
    return str(v).replace("T", " ").rstrip("Z")[:19]


SHA_JOB = "gate_t5"  # any job with --git-sha ${bundle.git.commit}; gate_t5 is deployed on every gate 2 target


@dataclass
class Check:
    name: str
    ok: bool
    detail: str


def _items(body, key):
    return body if isinstance(body, list) else (body or {}).get(key) or (body or {}).get("items") or []


def _ms(ts):
    """Epoch milliseconds from an ISO string or epoch milliseconds."""
    if isinstance(ts, (int, float)):
        return int(ts)
    return int(datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp() * 1000)


# --- the checks: each takes the probe and returns (ok, detail) ---

def check_app(p, expect_sha):
    app = p.app()
    state = (app.get("app_status") or {}).get("state")
    dep = app.get("active_deployment") or {}
    if state != "RUNNING" or (dep.get("status") or {}).get("state") != "SUCCEEDED":
        return False, f"app {state}, deployment {(dep.get('status') or {}).get('state')}"
    deployed_ms, bundle_ms = _ms(dep["create_time"]), _ms(p.bundle_deployed_at())
    if deployed_ms < bundle_ms:
        return False, (f"app deployment {dep['create_time']} is older than the last bundle deploy; "
                       "run `databricks bundle run demo_app`")
    sha = p.deployed_sha()
    if expect_sha and sha != expect_sha:
        return False, f"deployed jobs carry {sha[:7]}, expected {expect_sha[:7]}"
    return True, f"RUNNING, deployment {dep['create_time']}, jobs at {sha[:7]}"


def check_data_mode(p):
    mode = p.api("GET", "/api/me").get("data_mode")
    return mode == "live", f"data_mode {mode}"


def check_routing_v1(p):
    app_version = str(p.api("GET", "/api/routing").get("routing_version"))
    rows = p.sql(f"SELECT version_number, count(*) AS n FROM {p.t('fraud', 'rule_version')} "
                 "WHERE rule_version_status = 'active' GROUP BY version_number")
    uc = {str(r["version_number"]): int(r["n"]) for r in rows}
    ok = app_version == "1" and set(uc) == {"1"}
    return ok, f"app routing version {app_version}, UC active versions {uc}"


def check_demo_run(p, ctx):
    """The screens show the current demo run only (fraud_ops.demo_run): the pending proposal must be drafted in it."""
    rows = p.sql(f"SELECT max(started_at) AS started_at FROM {p.t('fraud_ops', 'demo_run')} WHERE presenter IS NULL")
    started = rows[0]["started_at"] if rows else None
    if not started:
        return False, "no fraud_ops.demo_run row: run Reset the demo (scripts/demo_reset.sh) first"
    current = ctx.get("current") or []
    if len(current) != 1:
        older = [s["proposal_id"] for s in ctx.get("superseded") or [] if "drafted in an earlier demo run" in s["reasons"]]
        if older:
            return False, f"{older[0]} was drafted before the current demo run started at {_stamp(started)}"
        return False, "no single current pending proposal to place in the run"
    if _stamp(current[0]["created_at"]) < _stamp(started):
        return False, f"{current[0]['proposal_id']} was drafted before the current demo run started at {_stamp(started)}"
    return True, f"demo run started {_stamp(started)}; {current[0]['proposal_id']} was drafted in it"


def pending_in_app(p):
    return [x for x in _items(p.api("GET", "/api/proposals"), "proposals") if x.get("status") == "pending_approval"]


def check_one_pending(p, ctx):
    shown = pending_in_app(p)
    current, superseded = supersede.current_pending(p.store(), p.catalog)
    ctx["current"], ctx["superseded"] = current, superseded
    if len(shown) != 1 or len(current) != 1 or shown[0]["proposal_id"] != current[0]["proposal_id"]:
        return False, (f"app lists {[x['proposal_id'] for x in shown]} pending; current {[c['proposal_id'] for c in current]}; "
                       f"superseded {superseded}")
    return True, f"{current[0]['proposal_id']} routes {supersede._json(current[0]['segment_codes'])}"


def check_proposal_traces(p, ctx):
    if len(ctx.get("current") or []) != 1:
        return False, "no single current pending proposal"
    prop = ctx["current"][0]
    refs = dict(r.split(":", 1) for r in supersede._json(prop["evidence_refs"]))
    # Champion runs only, as segment_metrics.t4_sql and injector_pick.t_star_sql read (52ed0dc): a newer passing
    # candidate T4 run (config candidate_version) is not the evidence a proposal cites.
    gate = p.sql(f"SELECT run_id FROM {p.t('fraud_ops', 'gate_run')} WHERE gate_id = 'T4' AND plant = 'none' AND passed "
                 "AND get_json_object(config, '$.candidate_version') IS NULL ORDER BY run_ts DESC LIMIT 1")
    if not gate or refs.get("t4") != gate[0]["run_id"]:
        return False, f"proposal T4 evidence {refs.get('t4')}, latest passing T4 gate row {gate[0]['run_id'] if gate else None}"
    star = p.sql(f"SELECT t_star FROM {p.t('fraud_ops', 't4_offline_result')} WHERE run_id = :run_id AND plant = 'none' "
                 "AND scope = 'hero' AND split = 'test' LIMIT 1", run_id=gate[0]["run_id"])
    thresholds = {float(r["decline_threshold"]) for r in supersede._json(prop["proposed_rows"])}
    if not star or thresholds != {float(star[0]["t_star"])}:
        return False, f"proposed threshold {thresholds}, T4 t* {star[0]['t_star'] if star else None}"
    card = supersede._json(prop["card"])
    window = p.store().query(supersede.sql(p.catalog)["hero_window"])[0]
    fresh = {r["segment_code"]: r for r in p.store().query(supersede.sql(p.catalog)["replay"],
                                                            **supersede.replay_args(prop, window))}
    shown, now = float(card["numbers"]["revenue_kept"]), float(fresh["ALL"]["revenue_kept"])
    if abs(shown - now) > supersede.TOLERANCE:
        return False, f"card revenue kept {shown}, fraud.replay_routing now {now}"
    return True, f"T4 {refs['t4']}, t* {thresholds.pop()}, revenue kept {shown} equals the replay"


def check_injector_pick(p, ctx):
    if len(ctx.get("current") or []) != 1:
        return False, "no single current pending proposal"
    routed = supersede._json(ctx["current"][0]["segment_codes"])
    pick = p.sql(f"SELECT pick_id, authorization_id, get_json_object(response, '$.segment_code') AS segment_code "
                 f"FROM {p.t('fraud_ops', 'injector_pick')} ORDER BY picked_at DESC LIMIT 1")
    if not pick:
        return False, "no injector pick"
    seg = pick[0]["segment_code"]
    ctx["pick_id"] = pick[0]["authorization_id"]
    return seg in routed, f"pick {pick[0]['authorization_id']} in {seg}; proposal routes {sorted(routed)}"


def check_pick_detail(p, ctx):
    """Beat 1: the hero's detail page (the app's newest row for it, or a rescore under live routing) must read a
    decline at routing version 1. A left over injected version 2 row showed "approved" (live audit 10/24, P0-1)."""
    auth = ctx.get("pick_id")
    if auth is None:  # the pick check stopped early (no single current proposal): read the pick itself
        pick = p.sql(f"SELECT authorization_id FROM {p.t('fraud_ops', 'injector_pick')} ORDER BY picked_at DESC LIMIT 1")
        if not pick:
            return False, "no injector pick to open"
        auth = pick[0]["authorization_id"]
    r = (p.api("GET", f"/api/auth/{auth}") or {}).get("response") or {}
    rec, ver = r.get("recommendation"), str(r.get("routing_version"))
    ok = rec == "decline" and ver == "1"
    return ok, (f"pick {auth} detail reads {rec} at routing version {ver}"
                + ("" if ok else "; run scripts/demo_reset.sh (it deletes old injected rows)"))


def feed_rows(p, wait_s, sleep=time.sleep, clock=time.monotonic):
    end = clock() + wait_s
    while True:
        body = p.api("GET", f"/api/feed?limit={FEED_ROWS}")
        items = body.get("items") or []
        if len(items) >= FEED_ROWS or clock() >= end:
            return body, items
        sleep(10)


def check_feed(p, ctx, wait_s=0):
    body, items = feed_rows(p, wait_s)
    ctx["feed"] = items
    if not body.get("streaming"):
        return False, "feed is not streaming; press Start the feed on the Feed screen, or run scripts/demo_reset.sh"
    if len(items) < FEED_ROWS:
        return False, f"feed has {len(items)} rows, need {FEED_ROWS}"
    share = sum(x["response"]["recommendation"] == "decline" for x in items) / len(items)
    ok = DECLINE_LOW <= share <= DECLINE_HIGH
    return ok, f"declines {share:.0%} of the last {len(items)} rows (want {DECLINE_LOW:.0%} to {DECLINE_HIGH:.0%})"


def check_hero_false_decline(p, ctx):
    items = ctx.get("feed") or []
    heroes = [x for x in items if x["context"]["is_hero_cohort"] and not x["context"]["is_fraud"]
              and x["response"]["recommendation"] == "decline"]
    return bool(heroes), (f"{len(heroes)} hero-cohort false declines, newest {heroes[0]['request']['authorization_id']}"
                          if heroes else "no hero-cohort false decline in the last rows")


def check_genie(p, question=CLOSING_QUESTION):
    space = p.api("GET", "/api/genie/space")
    if question not in (space.get("suggestions") or []):
        return False, "the closing question is not a suggestion in the Genie space"
    answer = p.api("POST", "/api/genie/ask", {"question": question})
    rows = sum(int(q.get("row_count") or 0) for q in answer.get("queries") or [])
    ok = answer.get("source") == "Genie space" and bool(answer.get("text")) and rows > 0
    return ok, f"source {answer.get('source')}, {len(answer.get('queries') or [])} queries, {rows} rows"


def check_endpoint(p):
    ep = p.endpoint()
    ready, update = (ep.get("state") or {}).get("ready"), (ep.get("state") or {}).get("config_update")
    return ready == "READY" and update in (None, "NOT_UPDATING"), f"ready {ready}, config update {update}"


def check_grants(p):
    state, output = p.run_verify_grants()
    return state == "SUCCESS" and "GRANTS_OK" in output, f"verify_grants_gate2 {state}: {output.strip()[-160:]}"


def run_checks(p, *, expect_sha, wait_feed_s=0, skip_grants=False, skip_genie=False):
    ctx = {}
    plan = [("app running at the expected SHA", lambda: check_app(p, expect_sha)),
            ("data mode live", lambda: check_data_mode(p)),
            ("routing version 1", lambda: check_routing_v1(p)),
            ("exactly one pending proposal, current", lambda: check_one_pending(p, ctx)),
            ("demo run current; the pending proposal is in it", lambda: check_demo_run(p, ctx)),
            ("proposal numbers trace to fraud_ops.gate_run", lambda: check_proposal_traces(p, ctx)),
            ("injector pick in a routed segment", lambda: check_injector_pick(p, ctx)),
            ("injector pick detail reads the beat 1 decline", lambda: check_pick_detail(p, ctx)),
            ("feed streaming, declines 15 to 30%", lambda: check_feed(p, ctx, wait_feed_s)),
            ("hero false decline in the feed", lambda: check_hero_false_decline(p, ctx)),
            ("scoring endpoint ready", lambda: check_endpoint(p))]
    if not skip_genie:
        plan.append(("Genie answers the closing question", lambda: check_genie(p)))
    if not skip_grants:
        plan.append(("grants equal IaC", lambda: check_grants(p)))
    out = []
    for name, fn in plan:
        try:
            ok, detail = fn()
        except Exception as e:  # a check that cannot run is a FAIL, never a skip
            ok, detail = False, f"{type(e).__name__}: {e}"
        out.append(Check(name, bool(ok), detail))
    return out


def render(checks):
    width = max(len(c.name) for c in checks)
    lines = [f"{'CHECK'.ljust(width)}  RESULT  DETAIL"]
    lines += [f"{c.name.ljust(width)}  {'PASS' if c.ok else 'FAIL'}    {c.detail}" for c in checks]
    failed = sum(not c.ok for c in checks)
    lines.append(f"\n{len(checks) - failed} PASS, {failed} FAIL")
    return "\n".join(lines)


# --- the live probe: the CLI profile's identity, read only ---

class WarehouseStore:
    """`query(sql, **params)` on the SQL warehouse through the Statement Execution API, as you."""

    def __init__(self, w, warehouse_id):
        self.w, self.warehouse_id = w, warehouse_id

    def query(self, statement, **params):
        from databricks.sdk.service.sql import StatementParameterListItem, StatementState
        args = [StatementParameterListItem(name=k, value=None if v is None else str(v)) for k, v in params.items()]
        r = self.w.statement_execution.execute_statement(statement=statement, warehouse_id=self.warehouse_id,
                                                         parameters=args or None, wait_timeout="50s")
        while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(2)
            r = self.w.statement_execution.get_statement(r.statement_id)
        if r.status.state != StatementState.SUCCEEDED:
            raise RuntimeError(f"SQL {r.status.state}: {r.status.error.message if r.status.error else ''}")
        cols = [c.name for c in r.manifest.schema.columns]
        return [dict(zip(cols, row)) for row in (r.result.data_array or [])] if r.result else []


class LiveProbe:
    def __init__(self, target, profile):
        from databricks.sdk import WorkspaceClient
        self.target, self.profile = target, profile
        self.summary = json.loads(subprocess.run(
            ["databricks", "bundle", "summary", "-t", target, "-p", profile, "-o", "json"],
            cwd=ROOT, capture_output=True, text=True, check=True).stdout)
        v = {k: x.get("value", x.get("default")) for k, x in self.summary["variables"].items()}
        self.catalog, self.vars = v["catalog"], v
        self.w = WorkspaceClient(profile=profile)
        self._store = WarehouseStore(self.w, v["sql_warehouse_id"])
        self._app = None

    def t(self, schema, name):
        return f"`{self.catalog}`.`{schema}`.`{name}`"

    def store(self):
        return self._store

    def sql(self, statement, **params):
        return self._store.query(statement, **params)

    def app(self):
        if self._app is None:
            self._app = self.w.apps.get(self.vars["app_name"]).as_dict()
        return self._app

    def bundle_deployed_at(self):
        state = self.summary["workspace"]["state_path"]
        raw = self.w.workspace.download(f"{state}/deployment.json").read()
        return json.loads(raw)["timestamp"]

    def _job(self, key):
        return self.w.jobs.get(int(self.summary["resources"]["jobs"][key]["id"]))

    def deployed_sha(self):
        for task in self._job(SHA_JOB).settings.tasks:
            params = (task.spark_python_task.parameters if task.spark_python_task else None) or []
            if "--git-sha" in params:
                return params[params.index("--git-sha") + 1]
        raise RuntimeError(f"{SHA_JOB} has no --git-sha task parameter")

    def api(self, method, path, body=None):
        import requests
        headers = self.w.config.authenticate()
        r = requests.request(method, self.app()["url"].rstrip("/") + path, headers=headers, json=body, timeout=180)
        r.raise_for_status()
        return r.json()

    def endpoint(self):
        return self.w.serving_endpoints.get(self.vars["scoring_endpoint_name"]).as_dict()

    def run_verify_grants(self):
        run = self.w.jobs.run_now_and_wait(job_id=int(self.summary["resources"]["jobs"]["verify_grants_gate2"]["id"]))
        task = run.tasks[0]
        out = self.w.jobs.get_run_output(task.run_id)
        return (run.state.result_state.value if run.state.result_state else str(run.state.life_cycle_state)), \
            (out.logs or out.error or "")


def git_head():
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", default="disputes")
    ap.add_argument("--profile", default="disputes-demo")
    ap.add_argument("--expect-sha", default=None, help="git SHA the deployed jobs must carry (default: HEAD)")
    ap.add_argument("--wait-feed", type=int, default=0, help="seconds to wait for 60 feed rows")
    ap.add_argument("--skip-grants", action="store_true", help="skip verify_grants_gate2 (a serverless run, minutes)")
    ap.add_argument("--skip-genie", action="store_true")
    args = ap.parse_args(argv)
    checks = run_checks(LiveProbe(args.target, args.profile), expect_sha=args.expect_sha or git_head(),
                        wait_feed_s=args.wait_feed, skip_grants=args.skip_grants, skip_genie=args.skip_genie)
    print(f"Fraud demo preflight {datetime.now(timezone.utc):%Y-%m-%d %H:%M}Z, target {args.target}\n")
    print(render(checks))
    return 0 if all(c.ok for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
