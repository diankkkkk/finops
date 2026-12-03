"""FR-8: the templated card and the six copy scorers. The card is rendered from replay_reference output,
so every printed figure traces to a replay field (G3, R10)."""
import copy
import json

import pytest

from src.agent import card as C
from src.agent import copy_scorers as S
from src.agent import replay_reference as rr
from src.common import segments
from tests.unit.test_replay_reference import CUR, END, ROWS, START

HERO = list(segments.HERO_SEGMENTS)
CURRENT = [{"segment_code": c, "deciding_source": "network_di_rules", "decline_threshold": 700.0, "review_threshold": 650.0,
            "static_rules": [{"name": "cnp_high_amount"}], "fraud_rule_id": 2000 + i, "rule_version_id": 3000 + i,
            "version_number": "1", "updated_at": "2026-07-14T00:00:00Z"} for i, c in enumerate(HERO)]


def metric(code, n_good, declined_good):
    return {"metrics_run_id": "m-1", "window_label": "the last 15 days", "segment_code": code, "score_source": "network_di",
            "n_good": n_good, "declined_good": declined_good}


PATTERN = [metric("T3OXTRV", 1000, 180), metric("T3MXTRV", 500, 95), metric("T1PDGRO", 20000, 900),
           metric("T2ODRET", 10000, 600), {**metric("T3OXTRV", 1000, 10), "score_source": "issuer_inhouse"}]


@pytest.fixture
def draft():
    replay = rr.replay(ROWS, CUR, HERO, "issuer_inhouse", 612.37, 612.37, START, END)
    out = C.draft_routing_proposal(json.dumps(PATTERN), json.dumps(replay), json.dumps(CURRENT), "issuer_inhouse", 612.37)
    return json.loads(out)


def test_card_passes_all_six_scorers(draft):
    results = S.check_card(draft)
    assert list(results) == ["no_first_person", "no_kill_list_terms", "no_em_dash", "numbers_match_replay",
                             "drafted_for_review_once", "assumes_interchange_line"]
    assert all(r["passed"] for r in results.values()), results


def test_card_copy_and_numbers(draft):
    card, total = draft["card"], draft["replay_rows"][-1]
    label = "5+ year cardholders on cross-border travel"
    assert draft["title"] == f"Route {label} to the issuer model"
    ratio = round((275 / 1500) / (1500 / 30000), 1)
    assert draft["numbers"]["ratio"] == ratio == 3.7
    assert card["the_pattern"] == (f"Today's routing declines 18.3% of good customers among {label}, 3.7x the rate "
                                   "for everyone else (5.0%, all card tiers, last 15 days).")
    assert card["the_change"].endswith("issuer model, with a decline threshold of 612.37.")
    assert card["replay"].startswith(f"{total['net_good_declines_avoided']} fewer good customers declined (")
    assert card["before_you_approve"] == "Applies to new authorizations in three segments only. Reversible by approving a new version."
    assert card["revenue_kept"].endswith("Assumes a 2% interchange rate.")
    assert "average recovered ticket" in card["revenue_kept"]  # S14-S16: the figure is net of the fraud-loss change
    assert "net of the fraud-loss change." in card["revenue_kept"]
    assert card["footer"] == "Drafted for your review. Nothing changes until a person approves."
    assert card["rail_labels"]["replay"] == "Replay, last 15 days"


def test_proposed_rows_and_app_replay(draft):
    rows = draft["proposed_rows"]
    assert [r["segment_code"] for r in rows] == HERO
    for r, c in zip(rows, CURRENT):
        assert (r["deciding_source"], r["decline_threshold"], r["review_threshold"], r["static_rules"]) == ("issuer_inhouse", 612.37, 562.37, [])  # review band (Rev 3 §4)
        assert r["fraud_rule_id"] == c["fraud_rule_id"] and r["version_number"] == "2"
        assert r["rule_version_id"] == c["fraud_rule_id"] * 1000 + 2 < 10**12
    total = draft["replay_rows"][-1]
    assert draft["replay"] == {"window": "the last 15 days", "approvals_recovered": total["net_good_declines_avoided"],
                               "fraud_caught_baseline": total["fraud_caught_current"],
                               "fraud_caught_proposed": total["fraud_caught_proposed"],
                               "fraud_loss_delta": total["fraud_loss_delta"], "avg_fraud_amount": total["avg_fraud_amount"],
                               "avg_ticket": total["avg_ticket"], "interchange_rate": 0.02,
                               "revenue_kept": total["revenue_kept"], "representative": True}


def test_app_replay_validates_against_the_app_model(draft):
    models = pytest.importorskip("fraud_false_decline_demo.backend.models", exc_type=ImportError)
    models.Replay.model_validate(draft["replay"])
    for r in draft["proposed_rows"]:
        models.RoutingRow.model_validate(r)


def _plant(draft, path, value):
    d = copy.deepcopy(draft)
    target = d
    for k in path[:-1]:
        target = target[k]
    target[path[-1]] = value(target[path[-1]]) if callable(value) else value
    return d


@pytest.mark.parametrize("check,path,value", [
    ("no_first_person", ("card", "the_pattern"), lambda s: "We found that " + s),
    ("no_first_person", ("title",), lambda s: s + ", I think"),
    ("no_kill_list_terms", ("card", "the_change"), lambda s: s + " Drafted by the agent."),
    ("no_kill_list_terms", ("card", "replay"), lambda s: s.replace("Fraud", "network_di fraud")),
    ("no_kill_list_terms", ("card", "the_pattern"), lambda s: s + " The DI score is high."),
    ("no_em_dash", ("card", "replay"), lambda s: s.replace(". ", " — ", 1)),
    ("numbers_match_replay", ("card", "replay"), lambda s: "1,999" + s[s.index(" "):]),
    ("numbers_match_replay", ("numbers", "net_good_declines_avoided"), lambda v: v + 1),
    ("numbers_match_replay", ("replay", "revenue_kept"), lambda v: v + 0.01),
    ("numbers_match_replay", ("card", "the_change"), lambda s: s.replace("612.37", "600")),
    ("drafted_for_review_once", ("card", "the_change"), lambda s: s + " Drafted for your review."),
    ("drafted_for_review_once", ("card", "footer"), "Nothing changes until a person approves."),
    ("assumes_interchange_line", ("card", "revenue_kept"), lambda s: s.replace(" Assumes a 2% interchange rate.", "")),
])
def test_each_scorer_catches_its_plant(draft, check, path, value):
    results = S.check_card(_plant(draft, path, value))
    assert not results[check]["passed"], results[check]


def test_mlflow_scorers_wrap_the_same_checks(draft):
    pytest.importorskip("mlflow.genai")
    scorers = S.scorers()
    assert [s.name for s in scorers] == list(S.CHECKS)
    bad = _plant(draft, ("card", "replay"), lambda s: s.replace(". ", " — ", 1))
    em = next(s for s in scorers if s.name == "no_em_dash")
    assert em(outputs=draft).value is True and em(outputs=bad).value is False


def test_card_says_why_a_hero_segment_was_left_out():
    # One routed segment, two left out, with the counts from the metrics tool output.
    def row(code, source, n_good, dg, n_fraud, df):
        return {**metric(code, n_good, dg), "score_source": source, "n_fraud": n_fraud, "declined_fraud": df,
                "is_hero_segment": code.startswith("T3")}
    pattern = [row("T3MXTRV", "network_di", 5128, 898, 67, 63), row("T3MXTRV", "issuer_inhouse", 5128, 228, 67, 62),
               row("T3OXTRV", "network_di", 10346, 1757, 443, 410), row("T3OXTRV", "issuer_inhouse", 10346, 1062, 443, 426),
               row("T3PXTRV", "network_di", 19107, 1274, 303, 271), row("T3PXTRV", "issuer_inhouse", 19107, 1921, 303, 281),
               row("T1PDGRO", "network_di", 1_000_000, 2400, 5000, 4000)]
    replay = rr.replay(ROWS, CUR, ["T3OXTRV"], "issuer_inhouse", 612.37, 612.37, START, END)
    current = [r for r in CURRENT if r["segment_code"] == "T3OXTRV"]
    d = json.loads(C.draft_routing_proposal(json.dumps(pattern), json.dumps(replay), json.dumps(current),
                                            "issuer_inhouse", 612.37))
    card = d["card"]
    assert card["the_pattern"].endswith(
        " Left out: 5+ year cardholders on cross-border mobile travel, where the issuer model caught 62 of 67 frauds "
        "and the network score 63. Left out: 5+ year cardholders on cross-border in-store travel, where the issuer "
        "model would decline 1,921 good customers and the network score 1,274.")
    assert card["the_change"].startswith("Route the one segment for ")
    assert card["before_you_approve"] == "Applies to new authorizations in one segment only. Reversible by approving a new version."
    assert [x["reason"] for x in d["numbers"]["left_out"]] == ["issuer_catches_less_fraud", "issuer_declines_more_good"]
    results = S.check_card(d)
    assert all(r["passed"] for r in results.values()), results
    # A count on the left-out line that the metrics did not return fails the number check.
    planted = copy.deepcopy(d)
    planted["card"]["the_pattern"] = planted["card"]["the_pattern"].replace("62 of 67", "61 of 67")
    assert not S.check_card(planted)["numbers_match_replay"]["passed"]


def test_small_rates_print_with_enough_precision_to_reproduce_the_ratio():
    # Live audit 10/24 P1-3: "12.2% ... 46.7x the rate for everyone else (0.3%)" divides to 40.7.
    from src.agent import card as C
    assert C.pct(0.1283) == "12.8%" and C.pct(0.0026) == "0.26%" and C.pct(0.0) == "0.0%" and C.pct(0.05) == "5.0%"
    fdr_in, fdr_rest = 0.1220, 0.002612
    ratio = round(fdr_in / fdr_rest, 1)
    shown = float(C.pct(fdr_in).rstrip("%")) / float(C.pct(fdr_rest).rstrip("%"))
    assert abs(shown - ratio) / ratio < 0.01, (shown, ratio)


def test_a_large_ratio_prints_whole_and_reproduces_from_the_printed_rates():
    """Rev 3 §4 (live audit: 12.2% / 0.26% = 46.9, the card said 46.7x): the printed ratio follows from the printed rates."""
    from src.agent import card as C

    for fdr_in, fdr_rest in ((0.12171, 0.002606), (0.183, 0.050), (0.30, 0.0059)):
        rows = [{"score_source": "network_di", "segment_code": "IN", "declined_good": fdr_in * 1e6, "n_good": 1e6},
                {"score_source": "network_di", "segment_code": "OUT", "declined_good": fdr_rest * 1e6, "n_good": 1e6}]
        ratio, a, b = C.pattern_ratio(rows, ["IN"])
        shown = float(C.pct(a).rstrip("%")) / float(C.pct(b).rstrip("%"))
        assert ratio == (int(round(shown)) if shown >= 10 else round(shown, 1)), (ratio, C.pct(a), C.pct(b), shown)
