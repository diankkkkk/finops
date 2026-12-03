"""PRESENTER (src/demo/presenter.py) on the preflight's fake demo: the card reads only GET routes and SQL, prints
each beat's live values with the row it came from, takes its FAIL banner from preflight.run_checks (grants and
Genie skipped), says NOT AVAILABLE instead of a number when a source is missing, flags a beat 4 pick outside the
routed segments, and lists the six Genie close questions word for word from the committed space config."""
import json
from datetime import datetime, timezone

from src.demo import presenter as PC
from tests.unit.test_demo_ops import ROUTED, T4_RUN, FakeProbe

WHEN = datetime(2026, 10, 23, 6, 0, tzinfo=timezone.utc)
HERO_ID = 170100038786


class CardProbe(FakeProbe):
    """The preflight's beat-1-ready fake plus the GET routes and rows the card reads. Records every app call."""

    def __init__(self):
        super().__init__()
        self.calls = []
        self.feed[0]["request"]["authorization_id"] = HERO_ID
        self.auth = {"request": {"authorization_id": HERO_ID, "amount_requested": 842.0, "currency_code": "EUR",
                                 "network_di_score": 812.4, "request_timestamp": "2026-10-20T21:14:00Z"},
                     "response": {"decline_threshold": 700.0, "segment_code": "T3PXTRV"},
                     "context": {"cardholder_name": "Sam K.", "merchant_name": "Hotel Alfama", "merchant_city": "Lisbon",
                                 "account_tier": "platinum", "tenure_days": 3650, "received_at": "2026-10-23T05:59:00Z"}}
        rows = []
        for seg, net, iss in (("T3OXTRV", 0.176, 0.044), ("T3PXTRV", 0.067, 0.101)):
            rows += [{"segment_code": seg, "source": "network_di", "fdr": net, "is_lowest_fdr": net < iss},
                     {"segment_code": seg, "source": "issuer_inhouse", "fdr": iss, "is_lowest_fdr": iss < net}]
        rows.append({"segment_code": "T1ODRET", "source": "ews", "fdr": 0.043, "is_lowest_fdr": True})
        self.matrix = {"t4_run_id": T4_RUN, "source": "fraud_ops.t4_source_matrix", "window": "last 15 days",
                       "matrix_catch": 0.8, "hero_segments": ROUTED, "rows": rows}
        self.cohort = {"t4_run_id": T4_RUN, "sources": [{"score_source": "network_di", "false_decline_rate": 0.121},
                                                        {"score_source": "issuer_inhouse", "false_decline_rate": 0.095}]}
        self.proposals = [{"proposal_id": "prop-20261023-1", "proposal_hash": "abcdef0123456789", "status": "pending_approval",
                           "segment_codes": ["T3OXTRV"], "proposed_rows": [{"decline_threshold": 432.78}],
                           "replay": {"approvals_recovered": 695, "fraud_caught_baseline": 410, "fraud_caught_proposed": 426,
                                      "revenue_kept": 8136.4, "window": "last 15 days"}},
                          {"proposal_id": "prop-20261022-1", "status": "approved"}]
        self.pick_segment = "T3OXTRV"

    def sql(self, statement, **params):
        if "`fraud_ops`.`gate_run`" in statement and "WHERE run_id = :run_id" in statement:
            return [{"gate_id": "T4", "run_id": params["run_id"], "git_sha": "6288b24f" + "0" * 32, "plant": "none",
                     "passed": "true", "run_ts": "2026-10-23T03:00:00Z"}]
        if "`fraud_ops`.`injector_pick`" in statement:
            return [{"pick_id": "pick-1", "authorization_id": 7, "segment_code": self.pick_segment,
                     "picked_at": "2026-10-23 01:05:00"}]
        return super().sql(statement, **params)

    def api(self, method, path, body=None):
        self.calls.append((method, path))
        if path == f"/api/auth/{HERO_ID}":
            return self.auth
        if path == "/api/source-matrix":
            return self.matrix
        if path == "/api/comparison/cohort":
            return self.cohort
        if path == "/api/proposals":
            # The preflight reads the app's pending list; the card reads the full proposals.
            return {"proposals": self.proposals} if self.proposals is not None else super().api(method, path, body)
        return super().api(method, path, body)


def test_the_card_prints_every_beat_with_its_source_and_only_reads():
    p = CardProbe()
    card = PC.gather(p, expect_sha="a" * 40)
    text = PC.render(card, WHEN)
    assert {m for m, _ in p.calls} == {"GET"}  # no POST: Genie and the grants job are not run by the card
    assert "Sam K." in text and "Hotel Alfama" in text and "Lisbon" in text and "EUR 842.00" in text
    assert "Network score: 812" in text and "Decline threshold: 700" in text
    assert f"GET /api/auth/{HERO_ID}" in text
    assert "Each source at 80% fraud catch on validation, segment by segment, then measured on the last 15 days." in text
    assert f"fraud_ops.gate_run T4 {T4_RUN} at 6288b24, plant none, passed true" in text
    assert "| T3OXTRV | 17.6% | 4.4% | Issuer model |" in text and "| T3PXTRV | 6.7% | 10.1% | Network score |" in text
    assert "T1ODRET" not in text  # hero segments only
    assert "network score 12.1%, issuer model 9.5%" in text and "WARNING" not in text
    assert "Segments routed: 1" in text and "Good declines avoided: 695" in text
    assert "Fraud caught: 410 before, 426 after" in text and "Revenue kept (net): USD 8,136.40" in text
    assert "Issuer decline threshold: 433" in text and "GET /api/proposals prop-20261023-1" in text
    assert "In a routed segment: yes" in text


def test_the_banner_is_the_preflight_with_grants_and_genie_skipped():
    p = CardProbe()
    card = PC.gather(p, expect_sha="a" * 40)
    names = {c.name for c in card["checks"]}
    assert "grants equal IaC" not in names and "Genie answers the closing question" not in names
    p2 = CardProbe()
    p2.app_routing = "2"  # routing left at version 2 after a rehearsal approval
    text = PC.render(PC.gather(p2, expect_sha="a" * 40), WHEN)
    assert "PREFLIGHT FAIL" in text and "routing version 1: app routing version 2" in text


def test_a_pick_outside_the_routed_segments_is_flagged():
    p = CardProbe()
    p.pick_segment = "T3MXTRV"
    text = PC.render(PC.gather(p, expect_sha="a" * 40), WHEN)
    assert "In a routed segment: NO: proposal routes ['T3OXTRV']" in text


def test_a_missing_source_prints_not_available_never_a_number():
    p = CardProbe()
    p.proposals = [{"proposal_id": "prop-20261022-1", "status": "approved"}]
    p.matrix = None

    def api(method, path, body=None, _api=p.api):
        if path == "/api/source-matrix":
            raise RuntimeError("404 Not Found")
        return _api(method, path, body)
    p.api = api
    text = PC.render(PC.gather(p, expect_sha="a" * 40), WHEN)
    assert "NOT AVAILABLE: GET /api/source-matrix: RuntimeError: 404 Not Found" in text
    assert "NOT AVAILABLE: 0 pending proposals in the app, need exactly 1" in text
    assert "In a routed segment: NO" in text  # no pending proposal routes anything


def test_close_questions_are_the_first_six_trusted_questions_word_for_word():
    qs = PC.close_questions()
    space = json.loads(PC.SPACE_CONFIG.read_text())
    s = space["serialized_space"]
    s = json.loads(s) if isinstance(s, str) else s
    assert qs == [q["question"][0] for q in s["config"]["sample_questions"]][:6] and len(qs) == 6
    assert qs[0] == "Which score source over-declines which customers?"


def test_scores_use_the_app_display_scale():
    assert PC._score(0.11) == "<1" and PC._score(0) == "0" and PC._score(812.4) == "812"
