"""Rehearsal bot (src/demo/rehearse.py) on the preflight's beat-1-ready fake: a ready demo passes every beat, each
beat has a planted mismatch that fails it, the bot never approves (it only reads until a person does), a dry
run stops at the Approve without injecting, and the report carries every number with its source."""
import copy
import json
from datetime import datetime, timezone

from src.demo import rehearse as R
from tests.unit.test_demo_ops import ROUTED, T4_RUN, T_STAR, FakeProbe

HERO = 174200072492
APPROVER = "spencer.cook@databricks.com"
METRICS = {"fdr_baseline": 0.128021, "fdr_inhouse": 0.073349, "n_good": 25699, "t_star": T_STAR}
REPLAY = {"window": "the last 15 days", "approvals_recovered": 2101, "fraud_caught_baseline": 667,
          "fraud_caught_proposed": 687, "revenue_kept": 65602.42}


class RehearsalProbe(FakeProbe):
    """Beat 1 ready, then the approval and the inject when the test says so. Records every app call."""

    def __init__(self):
        super().__init__()
        self.calls = []
        self.app_pending = [{"proposal_id": "prop-20261023-1", "status": "pending_approval", "segment_codes": ROUTED,
                             "replay": copy.deepcopy(REPLAY)},
                            {"proposal_id": "prop-20261022-1", "status": "approved", "segment_codes": ROUTED}]
        self.pick = {"pick_id": "pick-1", "authorization_id": HERO, "segment_code": "T3PXTRV", "routing_version": "1",
                     "t4_run_id": T4_RUN,
                     "t_star": T_STAR,
                     "response": json.dumps({"segment_code": "T3PXTRV", "recommendation": "decline",
                                             "scores": [{"source": "network_di", "score": 742.6}]}),
                     "context": json.dumps({"cardholder_name": "Avery T.", "is_hero_cohort": True, "is_fraud": False})}
        self.champion = {"run_id": T4_RUN, "passed": "true", "metrics": json.dumps(METRICS), "git_sha": "a" * 40}
        self.auth = {"request": {"authorization_id": HERO, "network_di_score": 742.6},
                     # The pick's live detail before approval: a decline at routing version 1 (preflight's 12th check).
                     "response": {"segment_code": "T3PXTRV", "recommendation": "decline", "routing_version": "1"},
                     "context": {"cardholder_name": "Avery T."}}
        self.matrix = {"t4_run_id": T4_RUN, "hero_segments": ROUTED,
                       "rows": [{"segment_code": "T3PXTRV", "source": "network_di", "fdr": 0.099},
                                {"segment_code": "T3PXTRV", "source": "issuer_inhouse", "fdr": 0.056}]}
        self.cohort = {"t4_run_id": T4_RUN}
        # Demo PRD Rev 3 §4: the dock leads with the routing-segment population, which the bot reads from /api/cases.
        self.population = {"t4_run_id": T4_RUN, "fdr_baseline": 0.12171, "fdr_inhouse": 0.05931}
        self.standup = {"sentences": [
            {"text": "Today's routing declines 12.2% of them, and the issuer model would decline 5.9%.", "source": "population"},
            {"text": "It approves 2,101 more good customers and keeps $65,602.42 in interchange net of the fraud-loss "
                     "change, with fraud caught going from 667 to 687.", "source": "replay"}]}
        self.inject = {"item": {"request": {"authorization_id": HERO},
                                "response": {"recommendation": "approve", "routing_version": "2"}},
                       "picked_at": {"recommendation": "decline", "routing_version": 1}}
        self.reconstruct = {"approver_email": APPROVER, "before_version": "1", "after_version": "2"}

    def sql(self, statement, **params):
        if "`fraud_ops`.`injector_pick`" in statement:
            return [dict(self.pick)]
        if "`fraud_ops`.`gate_run`" in statement and "candidate_version" in statement:
            return [dict(self.champion)] if self.champion else []
        return super().sql(statement, **params)

    def api(self, method, path, body=None):
        self.calls.append((method, path))
        if path == f"/api/auth/{HERO}":
            return self.auth
        if path == "/api/source-matrix":
            return self.matrix
        if path == "/api/comparison/cohort":
            return self.cohort
        if path == "/api/standup":
            return self.standup
        if path.startswith("/api/cases/"):
            return self.population
        if path == "/api/proposals":
            return {"proposals": self.app_pending}
        if path == "/api/feed/inject-next":
            assert method == "POST"
            return self.inject
        if path.endswith("/reconstruct"):
            return self.reconstruct
        return super().api(method, path, body)

    def approve(self):
        """What the person does in the app; the bot never calls this."""
        self.app_pending[0]["status"] = "approved"
        self.app_routing = "2"


def run(p, **kw):
    kw.setdefault("sleep", lambda s: None)
    kw.setdefault("say", lambda m: None)
    return R.run(p, expect_sha="a" * 40, **kw)


def approving_sleep(p):
    """A person approves while the bot polls."""
    def sleep(_s):
        p.approve()
    return sleep


def test_a_ready_demo_passes_every_beat_and_the_bot_never_approves():
    p = RehearsalProbe()
    beats, outcome = run(p, sleep=approving_sleep(p))
    assert outcome == "complete" and all(b.ok for b in beats), [(b.name, b.detail) for b in beats]
    assert [b.name.split(":")[0] for b in beats] == ["Preflight", "Beat 1", "Beat 2", "Beat 3", "Human", "Beat 4"]
    writes = [(m, path) for m, path in p.calls if m != "GET"]
    assert writes == [("POST", "/api/feed/inject-next")]  # the one demo action; no approve route is ever called
    assert not any("approve" in path for _, path in p.calls)


def test_a_dry_run_stops_at_the_approve_without_injecting():
    p = RehearsalProbe()
    said = []
    beats, outcome = run(p, dry_run=True, say=said.append)
    assert outcome == "dry run: stopped at the human Approve on prop-20261023-1"
    assert said == ["waiting for a human Approve on prop-20261023-1 (dry run: not waiting, not injecting)"]
    assert all(m == "GET" for m, _ in p.calls) and all(b.ok for b in beats)


def test_no_approval_within_the_wait_stops_before_beat_4():
    p = RehearsalProbe()
    t = {"now": 0.0}

    def clock():
        t["now"] += 400
        return t["now"]
    beats, outcome = run(p, wait_s=900, clock=clock)
    assert outcome == "stopped: no approval" and not beats[-1].ok and beats[-1].name == "Human: Approve"
    assert ("POST", "/api/feed/inject-next") not in p.calls


def test_a_failed_preflight_stops_before_the_beats():
    p = RehearsalProbe()
    p.app_routing = "2"  # left at version 2 after an earlier rehearsal
    beats, outcome = run(p)
    assert outcome == "stopped: preflight failed" and len(beats) == 1 and "routing version 1" in beats[0].detail


# --- one planted mismatch per beat ---

def _beat(p, n, **kw):
    beats, _ = run(p, sleep=approving_sleep(p), **kw)
    return next(b for b in beats if b.name.startswith(f"Beat {n}"))


def test_beat1_fails_when_the_pick_was_not_declined():
    p = RehearsalProbe()
    p.pick["response"] = json.dumps({**json.loads(p.pick["response"]), "recommendation": "approve"})
    b = _beat(p, 1)
    assert not b.ok and "want decline" in b.detail


def test_beat1_fails_when_the_live_auth_disagrees_with_the_pick():
    p = RehearsalProbe()
    p.auth["request"]["network_di_score"] = 701.0
    b = _beat(p, 1)
    assert not b.ok and "disagrees with the pick" in b.detail


def test_beat2_fails_when_the_matrix_reads_another_t4_run():
    p = RehearsalProbe()
    p.matrix["t4_run_id"] = "job-639_819_569_283_966"  # an older seed's champion row
    b = _beat(p, 2)
    assert not b.ok and "matrix reads job-639" in b.detail


def test_beat3_fails_when_the_dock_says_a_different_number():
    p = RehearsalProbe()
    p.standup["sentences"][1]["text"] = p.standup["sentences"][1]["text"].replace("2,101", "2,110")
    b = _beat(p, 3)
    assert not b.ok and "good customers approved 2,101" in b.detail


def test_beat3_fails_when_the_proposal_does_not_trace_to_the_gate_row():
    p = RehearsalProbe()
    p.t_star = 600.0  # the T4 row's t* no longer matches the proposal's threshold
    beats, outcome = run(p)
    assert outcome.startswith("stopped")  # the preflight catches it first
    assert not beats[0].ok and "proposal numbers trace" in beats[0].detail


def test_beat4_fails_when_the_injected_authorization_is_not_approved_at_n_plus_1():
    p = RehearsalProbe()
    p.inject["item"]["response"] = {"recommendation": "decline", "routing_version": "1"}
    b = _beat(p, 4)
    assert not b.ok and "want approve at v2" in b.detail


def test_beat4_fails_when_reconstruction_names_no_approver():
    p = RehearsalProbe()
    p.reconstruct = {"approver_email": None, "after_version": "2"}
    b = _beat(p, 4)
    assert not b.ok and "reconstruct names None" in b.detail


# --- the report ---

def test_the_report_has_every_beat_and_every_number_with_its_source():
    p = RehearsalProbe()
    beats, outcome = run(p, sleep=approving_sleep(p))
    text = R.render(beats, outcome, datetime(2026, 10, 24, 5, 0, tzinfo=timezone.utc), "a" * 40)
    assert text.startswith("# Rehearsal, 2026-10-24 05:00Z") and "Outcome: complete." in text
    for name in ("Preflight", "Beat 1", "Beat 2", "Beat 3", "Human: Approve", "Beat 4"):
        assert f"| {name}" in text
    assert "| good customers approved | 2,101 | proposal replay |" in text
    assert f"| today's false-decline rate | 12.2% | fraud_ops.t4_offline_result {T4_RUN} |" in text  # Rev 3 §4 population
    assert f"| approver | {APPROVER} |" in text and "| recommendation now | approve | POST /api/feed/inject-next |" in text
    assert "—" not in text


def test_reset_runs_the_demo_reset_job_only():
    seen = []

    def runner(cmd, **kw):
        seen.append(cmd)
        return type("R", (), {"returncode": 0, "stdout": "TERMINATED SUCCESS", "stderr": ""})()
    ok, out = R.reset("disputes", "disputes-demo", runner=runner)
    assert ok and seen == [["databricks", "bundle", "run", "demo_reset", "-t", "disputes", "-p", "disputes-demo"]]



def test_continue_after_a_failed_preflight_reads_beats_1_to_3_and_never_injects():
    p = RehearsalProbe()
    p.streaming = False  # the feed run ended
    beats, outcome = run(p, continue_after_preflight=True, sleep=approving_sleep(p))
    assert outcome == "stopped after beat 3: preflight failed (read-only diagnosis)"
    assert [b.ok for b in beats] == [False, True, True, True]
    assert all(m == "GET" for m, _ in p.calls)
