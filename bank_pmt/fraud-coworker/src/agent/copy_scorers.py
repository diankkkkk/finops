"""Copy scorers for the proposal card (FR-8, NFR-8). Run with mlflow.genai.evaluate at draft time; a card
that fails any of them is not persisted and the trail records copy_check_failed.

Each check takes the draft_routing_proposal output (title, card, numbers, replay_rows, replay) and
returns (passed, rationale). The @scorer wrappers are what mlflow.genai.evaluate runs.
"""
import re

from src.agent import card as C

FIRST_PERSON = re.compile(r"\bI\b|\bI'(?:m|ve|ll|d)\b|\b(?:we|we're|we've|our|ours|us|me|my|mine)\b", re.IGNORECASE)
# Voice standard kill list for desk surfaces, plus N2 (no enum names, no standalone "DI").
KILL_LIST = ("Databricks", "Lakebase", "Unity Catalog", "MLflow", "Model Serving", "AI Gateway", "LangGraph", "Genie",
             "agent", "governed", "signals", "weights", "contributions", "disposition", "heuristic", "calibrated",
             "illustrative", "network_di", "issuer_inhouse", "plaid", "ews", r"\bDI\b")
EM_DASH = "—"
NUMBER = re.compile(r"\$?\d+(?:,\d{3})*(?:\.\d+)?%?")
MONEY = ("fraud_loss_current", "fraud_loss_proposed", "fraud_loss_delta", "avg_ticket", "revenue_kept", "avg_fraud_amount")


def texts(draft):
    card = draft["card"]
    return [draft["title"], *(card[r] for r in C.RAILS), *card.get("rail_labels", {}).values()]


def _first_person_hits(text):
    return [m.group(0) for m in FIRST_PERSON.finditer(text) if m.group(0).lower() != "i" or m.group(0) == "I"]


def check_no_first_person(draft):
    hits = [h for t in texts(draft) for h in _first_person_hits(t)]
    return not hits, f"first person: {hits}" if hits else "no first person"


def check_no_kill_list_terms(draft):
    hits = [k for k in KILL_LIST for t in texts(draft)
            if re.search(k if k.startswith("\\b") else rf"\b{re.escape(k)}", t, re.IGNORECASE)]
    return not hits, f"kill list terms: {sorted(set(hits))}" if hits else "no kill list terms"


def check_no_em_dash(draft):
    bad = [t for t in texts(draft) if EM_DASH in t]
    return not bad, f"{len(bad)} strings with an em dash" if bad else "no em dash"


def _allowed_numbers(draft):
    n = draft["numbers"]
    allowed = {C.count(n[k]) for k, v in n.items() if isinstance(v, int) and not isinstance(v, bool)}
    allowed |= {C.usd(n[k]) for k in MONEY if n.get(k) is not None}
    allowed |= {str(n["ratio"]), C.threshold(n["decline_threshold"]), "2%"}
    # The pattern line prints both network false-decline rates beside the ratio (10/23: a bare 46.7x read as unbelievable).
    allowed |= {C.pct(n[k]) for k in ("fdr_routing_segments", "fdr_other_segments") if n.get(k) is not None}
    # Left-out segments print counts from the metrics tool output (read_segment_metrics), not the replay.
    allowed |= {C.count(v) for item in n.get("left_out") or [] for v in item.values()
                if isinstance(v, int) and not isinstance(v, bool)}
    allowed |= {tok for item in n.get("left_out") or [] for tok in NUMBER.findall(C.cohort_label([item["segment_code"]]))}
    codes = [r["segment_code"] for r in draft["proposed_rows"]]
    allowed |= set(NUMBER.findall(C.cohort_label(codes)))
    return allowed


def check_numbers_match_replay(draft):
    """Every figure printed on the card is a tool-output field, and those fields equal the replay's ALL row."""
    total = next(r for r in draft["replay_rows"] if r["segment_code"] == "ALL")
    n = draft["numbers"]
    off = [k for k, v in total.items() if k != "segment_code" and n.get(k) != v]
    r = draft["replay"]
    pairs = {"approvals_recovered": "net_good_declines_avoided", "fraud_caught_baseline": "fraud_caught_current",
             "fraud_caught_proposed": "fraud_caught_proposed", "fraud_loss_delta": "fraud_loss_delta",
             "avg_ticket": "avg_ticket", "revenue_kept": "revenue_kept", "avg_fraud_amount": "avg_fraud_amount"}
    off += [f"replay.{a}" for a, b in pairs.items() if r[a] != total[b]]
    off += [f"proposed_rows.{p['segment_code']}" for p in draft["proposed_rows"]
            if p["decline_threshold"] != n["decline_threshold"] or p["review_threshold"] != C.review_threshold(n["decline_threshold"])]
    allowed = _allowed_numbers(draft)
    printed = [tok for t in texts(draft) for tok in NUMBER.findall(t)]
    off += [f"printed {tok}" for tok in printed if tok not in allowed]
    must = {C.count(total["net_good_declines_avoided"]), C.usd(total["revenue_kept"]), str(n["ratio"]),
            C.threshold(n["decline_threshold"])}
    off += [f"missing {m}" for m in sorted(must - set(printed))]
    return not off, f"mismatched: {off}" if off else f"{len(printed)} printed figures all trace to the replay"


def check_drafted_for_review_once(draft):
    k = sum(t.lower().count("drafted for your review") for t in texts(draft))
    return k == 1 and draft["card"]["footer"] == C.FOOTER, f"'drafted for your review' appears {k} times"


def check_assumes_interchange_line(draft):
    ok = draft["card"]["revenue_kept"].endswith(C.INTERCHANGE_LINE)
    return ok, "revenue row ends with the interchange line" if ok else "revenue row lacks the interchange line"


CHECKS = {"no_first_person": check_no_first_person, "no_kill_list_terms": check_no_kill_list_terms,
          "no_em_dash": check_no_em_dash, "numbers_match_replay": check_numbers_match_replay,
          "drafted_for_review_once": check_drafted_for_review_once,
          "assumes_interchange_line": check_assumes_interchange_line}


def check_card(draft):
    """{name: {"passed": bool, "rationale": str}} for the six checks."""
    return {name: dict(zip(("passed", "rationale"), fn(draft))) for name, fn in CHECKS.items()}


def _scorer(name, fn):
    from mlflow.entities import Feedback
    from mlflow.genai.scorers import scorer

    def score(outputs):
        passed, why = fn(outputs)
        return Feedback(value=passed, rationale=why)
    score.__name__ = name
    return scorer(name=name)(score)


def scorers():
    return [_scorer(name, fn) for name, fn in CHECKS.items()]


def evaluate_card(draft):
    """mlflow.genai.evaluate over the one card; returns check_card's shape plus the evaluation run id."""
    import mlflow

    result = mlflow.genai.evaluate(data=[{"inputs": {"proposal": draft["title"]}, "outputs": draft}], scorers=scorers())
    checks = check_card(draft)
    return {"checks": checks, "passed": all(c["passed"] for c in checks.values()), "mlflow_run_id": result.run_id}
