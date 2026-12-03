#!/usr/bin/env python3
"""
Specialist agents + NBA decision engine (PDR Epic B, Epic C).

Five specialist agents produce candidate actions with scores; the NBA decision
engine ranks them, applies six guardrails, selects the winner and emits a
reasoning trace.

Ranking is deliberately RULES-BASED (PDR Q6/N8): deterministic, inspectable and
reliable on stage. LLM-judged orchestration is a Phase 2 stretch.

Agents that need language understanding call Foundation Model APIs; the rest are
rules over the C360 profile and the eligibility matrix.
"""

import json
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from db import schema_fqn, tfqn
from db import CATALOG, SCHEMA_PREFIX as SP, api, esc, sql

FAST_MODEL = "databricks-claude-haiku-4-5"      # per-utterance, latency-sensitive
SMART_MODEL = "databricks-claude-sonnet-5"      # NBA phrasing + operator Q&A
# Do NOT downgrade SMART_MODEL to Haiku for the coverage agent. Tested: Haiku is
# ~1.6x faster and finds the right clauses, but it (a) said "I can help you change
# the bank account" where THF 7.1 forbids doing it on-call, and (b) inflated
# confidence (0.92 vs Sonnet's correct 0.70 on a cover-shortfall answer), which
# would push weak answers past CONFIDENCE_FLOOR. Accuracy on compliance-sensitive
# wording is worth the extra second here.

# --- card volume tuning -------------------------------------------------
# Resolution cards: raised from 0.45 after review -- sub-0.65 cards were hedges
# and empathy filler with no citable fact, which made the console noisy.
CONFIDENCE_FLOOR = 0.70
# Products are scored by PROPENSITY, not answer confidence -- a different scale
# that tops out lower. Holding them to the resolution bar suppressed genuine
# recommendations (and with them the vulnerability warning, which needs a product
# card to attach to). Keep this floor tuned to the propensity distribution.
PRODUCT_FLOOR = 0.55
# Soft budget per call for resolution/product cards. Risk prompts are exempt.
CARDS_PER_CALL_BUDGET = 5
# Only re-engage the coverage agent after this many turns, unless the customer
# asked a direct question. Stops consecutive turns on one topic each producing
# a near-duplicate card.
COVERAGE_COOLDOWN_TURNS = 3

VS_ENDPOINT = "callcentre-vs"
DOC_INDEX = f"{tfqn('rag', 'policy_documents_index')}"
PROD_INDEX = f"{tfqn('rag', 'product_catalog_index')}"


# ------------------------------------------------------------------ FM helper

def llm(prompt, model=FAST_MODEL, max_tokens=400, temperature=0.0, system=None):
    """Call a Foundation Model serving endpoint.

    Some newer models reject the temperature parameter, so we retry without it
    rather than special-casing model names.
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {"messages": messages, "max_tokens": max_tokens,
               "temperature": temperature}
    try:
        res = api("POST", f"/serving-endpoints/{model}/invocations", payload,
                  timeout=120)
    except Exception as exc:
        if "temperature" not in str(exc):
            raise
        payload.pop("temperature")
        res = api("POST", f"/serving-endpoints/{model}/invocations", payload,
                  timeout=120)

    content = res["choices"][0]["message"]["content"]
    # Newer models return content as a list of typed blocks rather than a string.
    if isinstance(content, list):
        content = "".join(
            b.get("text", "") for b in content
            if isinstance(b, dict) and b.get("type", "text") == "text")
    return str(content).strip()


def llm_json(prompt, model=FAST_MODEL, max_tokens=400, system=None):
    """Call an FM and parse a JSON object out of the response."""
    raw = llm(prompt, model=model, max_tokens=max_tokens, system=system)
    # Models sometimes wrap JSON in fences despite instructions.
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


_VS_AVAILABLE = None      # None = untested, True/False once known

# Terms that identify a clause topic, used by the SQL fallback. Keeps retrieval
# working while a Vector Search index is still provisioning -- the demo should
# never be blocked on infrastructure warm-up.
_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "do", "does", "did", "i", "my",
    "me", "we", "you", "your", "it", "its", "this", "that", "and", "or", "but",
    "if", "for", "to", "of", "in", "on", "at", "as", "with", "have", "has", "had",
    "be", "been", "can", "could", "will", "would", "should", "what", "how", "am",
    "so", "just", "about", "there", "they", "them", "he", "she", "his", "her",
    "not", "no", "yes", "ok", "okay", "well", "right", "thanks", "thank", "please",
}


def _sql_retrieve(query_text, k=3, doc_type=None):
    """Keyword retrieval over the clause table -- Vector Search fallback.

    Scores clauses by how many distinct query terms they contain, preferring
    longer terms. Crude next to embeddings, but the corpus is small and
    clause-scoped so it lands on the right clause for the demo's questions.
    """
    words = re.findall(r"[a-zA-Z]{3,}", query_text.lower())
    terms = [w for w in dict.fromkeys(words) if w not in _STOPWORDS][:12]
    if not terms:
        return []

    scores = " + ".join(
        f"(CASE WHEN lower(content) LIKE '%{t}%' THEN {min(len(t), 9)} ELSE 0 END)"
        for t in terms
    )
    where = f"({scores}) > 0"
    if doc_type:
        where += f" AND doc_type = {esc(doc_type)}"

    rows = sql(f"""
        SELECT doc_id, clause_id, doc_title, content, ({scores}) AS score
        FROM {tfqn('rag', 'policy_documents')}
        WHERE {where}
        ORDER BY score DESC, length(content) ASC
        LIMIT {k}
    """)
    return [{
        "doc_id": r[0], "clause_id": r[1], "doc_title": r[2],
        "content": r[3], "score": float(r[4]),
    } for r in rows]


def vs_query(index, columns, query_text, k=3, doc_type=None):
    """Query a Vector Search index, falling back to SQL keyword retrieval.

    The fallback exists because a delta-sync index can take a long time to
    provision; the pipeline and app behave identically either way, only the
    retrieval quality differs.

    doc_type restricts results to one corpus ("policy_wording" for anything the
    customer will hear, "claims_playbook" for internal handler guidance). Mixing
    them is how you end up quoting an internal compliance playbook at a customer.
    """
    global _VS_AVAILABLE

    if _VS_AVAILABLE is not False:
        payload = {
            "columns": columns,
            "query_text": query_text,
            "num_results": k,
        }
        if doc_type:
            payload["filters_json"] = json.dumps({"doc_type": doc_type})
        try:
            res = api("POST", f"/api/2.0/vector-search/indexes/{index}/query",
                      payload, timeout=90)
            data = res.get("result", {}).get("data_array", []) or []
            _VS_AVAILABLE = True
            return [dict(zip(columns + ["score"], row)) for row in data]
        except Exception as exc:
            if _VS_AVAILABLE is None:
                print(f"      [vector search unavailable, using SQL retrieval: "
                      f"{str(exc)[:90]}]")
            _VS_AVAILABLE = False

    # Product index has no SQL fallback -- propensity reads the eligibility
    # matrix directly, so only the document index needs one.
    if "policy_documents" not in index:
        return []
    return _sql_retrieve(query_text, k=k, doc_type=doc_type)


# ------------------------------------------------------------------ agent 1

INTENT_SYSTEM = """You analyse single utterances from a UK home-insurance claims call.
Return ONLY a JSON object, no prose:
{"is_question": bool, "intent": str, "urgency": "low"|"medium"|"high", "entities": {"claim_reference": str|null, "policy_number": str|null, "postcode": str|null, "amounts": [str], "dates": [str]}}
intent must be one of: claim_status, coverage_query, product_enquiry, payment_query,
complaint, identity_verification, fraud_related, hardship_disclosure, smalltalk, other.
is_question is true only when the CUSTOMER is asking something that needs an answer."""


def agent_intent(utterance):
    """Intent classifier + question detection (US-B2, US-B4)."""
    if utterance["speaker"] != "customer":
        return {"is_question": False, "intent": "operator_turn", "urgency": "low",
                "entities": {}}
    out = llm_json(
        f'Utterance: "{utterance["text"]}"',
        model=FAST_MODEL, max_tokens=300, system=INTENT_SYSTEM)
    return {
        "is_question": bool(out.get("is_question")),
        "intent": out.get("intent", "other"),
        "urgency": out.get("urgency", "low"),
        "entities": out.get("entities", {}) or {},
    }


# ------------------------------------------------------------------ agent 2

SENTIMENT_SYSTEM = """You score sentiment for one utterance in a UK insurance claims call.
Return ONLY JSON: {"sentiment": "positive"|"neutral"|"negative", "score": float between -1 and 1, "escalation_risk": "low"|"medium"|"high"}"""


def agent_csat(utterance, rolling):
    """CSAT / sentiment / escalation-risk agent (US-B1, US-C7)."""
    if utterance["speaker"] != "customer":
        return {"sentiment": "neutral", "score": 0.0, "escalation_risk": "low"}
    out = llm_json(
        f'Recent context: {rolling[-220:]}\n\nCurrent utterance: "{utterance["text"]}"',
        model=FAST_MODEL, max_tokens=200, system=SENTIMENT_SYSTEM)
    try:
        score = float(out.get("score", 0.0))
    except (TypeError, ValueError):
        score = 0.0
    return {
        "sentiment": out.get("sentiment", "neutral"),
        "score": max(-1.0, min(1.0, score)),
        "escalation_risk": out.get("escalation_risk", "low"),
    }


# ------------------------------------------------------------------ agent 3

RISK_SYSTEM = """You detect risk signals in a single utterance from a UK home-insurance
claims call. Return ONLY JSON:
{"vulnerability": bool, "vulnerability_reason": str|null, "vulnerability_driver": "health"|"life_events"|"resilience"|"capability"|null,
 "fraud": bool, "fraud_reason": str|null, "fraud_category": "payment_account"|"narrative_inconsistency"|"proof_provenance"|"behavioural_pressure"|null}

Vulnerability indicators (FCA FG21/1): job loss, reduced income, arrears on any bill,
worry about affording a premium or direct debit, reliance on a settlement for essentials,
recent bereavement affecting the customer now, illness, caring responsibilities, evident
distress, apologising for "making a fuss".

Fraud indicators: requesting a change of settlement bank account (especially early or
repeatedly), timeline inconsistencies on material facts, absent proof of ownership for
high-value items, sustained pressure to expedite payment.

Financial hardship is a VULNERABILITY signal, not fraud. Only set fraud when there is a
specific fraud indicator above.

Do NOT set vulnerability for:
- describing an inherited or gifted item ("my late mother's ring") -- that is provenance,
  not an active bereavement disclosure;
- urgency about money with no disclosure of a reason ("I need this money this week").
  Pressure alone is a fraud indicator, not hardship. Hardship means the customer has
  actually told you something about their circumstances.
Set vulnerability only when the customer discloses something about their own situation."""


def agent_risk(utterance):
    """Risk agent -- fraud + vulnerability (US-B3)."""
    if utterance["speaker"] != "customer":
        return {"vulnerability": False, "fraud": False}
    out = llm_json(f'Utterance: "{utterance["text"]}"',
                   model=FAST_MODEL, max_tokens=300, system=RISK_SYSTEM)
    return {
        "vulnerability": bool(out.get("vulnerability")),
        "vulnerability_reason": out.get("vulnerability_reason"),
        "vulnerability_driver": out.get("vulnerability_driver"),
        "fraud": bool(out.get("fraud")),
        "fraud_reason": out.get("fraud_reason"),
        "fraud_category": out.get("fraud_category"),
    }


# ------------------------------------------------------------------ agent 4

NBA_SYSTEM = """You write what a UK home-insurance claims handler should say next.

Rules:
- 1-2 sentences, spoken aloud to the customer. Plain English, no jargon.
- Ground every factual statement in the provided policy clause. Never invent cover.
- Never promise a settlement amount, a payment date or a premium outcome.
- If the clause does not answer the question, say what the next step is instead.

Return ONLY JSON: {"action_text": str, "confidence": float 0-1, "clause_used": str}
"clause_used" must be the bare clause identifier only, e.g. "EOW 1.2" or "THF 7.1" --
not the clause text, and not a list."""


def agent_coverage(utterance, intent, profile, docs=None):
    """Coverage & entitlement agent -- RAG over policy wordings (US-C1, US-C2)."""
    # Customer-facing answers must come from policy wordings only -- never from
    # an internal claims playbook. Reuse the retrieval already done during
    # perception when available, so it isn't paid for twice.
    if docs is None:
        docs = vs_query(DOC_INDEX,
                        ["doc_id", "clause_id", "doc_title", "content"],
                        utterance["text"], k=3, doc_type="policy_wording")
    if not docs:
        return None

    top = docs[0]
    context = "\n\n---\n\n".join(d["content"][:650] for d in docs[:2])
    prompt = (
        f"Customer said: \"{utterance['text']}\"\n"
        f"Detected intent: {intent.get('intent')}\n\n"
        f"Customer context:\n"
        f"- policies: {profile.get('policy_summary')}\n"
        f"- open claim: {profile.get('open_claim_summary')}\n"
        f"- cover level: {profile.get('cover_level')}\n\n"
        f"Relevant policy clauses:\n{context}\n"
    )
    out = llm_json(prompt, model=SMART_MODEL, max_tokens=220, system=NBA_SYSTEM)
    if not out.get("action_text"):
        return None

    try:
        conf = float(out.get("confidence", 0.6))
    except (TypeError, ValueError):
        conf = 0.6

    return {
        "agent": "coverage_entitlement",
        "rec_type": "resolution",
        "action_text": out["action_text"],
        "confidence": max(0.0, min(1.0, conf)),
        "source_doc": top["doc_title"],
        "source_clause": out.get("clause_used") or top["clause_id"],
        "raw_score": max(0.0, min(1.0, conf)),
    }


# ------------------------------------------------------------------ agent 5

def agent_propensity(profile, intent, utterance, exclude=None):
    """Propensity agent -- product/offer candidates (US-C3, US-C6).

    Reads the pre-computed eligibility matrix rather than scoring live: the
    matrix already encodes eligibility rules plus propensity signals drawn from
    the customer's own history, so the card can explain *why* they qualify.

    `exclude` drops products already surfaced on this call, so the fatigue rule
    is enforced before a duplicate candidate is even generated.
    """
    # Only pitch when the customer opened the door.
    if intent.get("intent") not in ("product_enquiry", "coverage_query"):
        return []
    exclude = exclude or set()

    rows = sql(f"""
        SELECT product_id, product_name, propensity_score, propensity_signals,
               eligibility_reasons, compliance_sensitive, requires_warning
        FROM {tfqn('rag', 'eligibility_matrix')}
        WHERE customer_id = {esc(profile['customer_id'])} AND eligible = TRUE
        ORDER BY propensity_score DESC LIMIT 3
    """)

    candidates = []
    for r in rows:
        pid, pname, score, signals, elig, sensitive, warn_req = r
        if pid in exclude:
            continue
        try:
            score = float(score)
        except (TypeError, ValueError):
            score = 0.3
        if score < PRODUCT_FLOOR:   # weak fits aren't worth an operator's attention
            continue
        try:
            sig_list = json.loads(signals) if signals else []
        except json.JSONDecodeError:
            sig_list = []

        why = "; ".join(sig_list[:2]) if sig_list else "eligible on current cover"
        candidates.append({
            "agent": "propensity",
            "rec_type": "product",
            "product_id": pid,
            "action_text": f"{pname} — {why}.",
            "confidence": score,
            "source_doc": "product_catalog",
            "source_clause": pid,
            "raw_score": score,
            "compliance_sensitive": str(sensitive).lower() == "true",
        })
    return candidates


# ------------------------------------------------------------------ guardrails

def apply_guardrails(candidate, state, profile):
    """Six guardrails (US-C0a + the context guardrail found during data build).

    Returns (verdict, reason) where verdict is "pass", "warn" or "block".
    """
    fired = []

    # 1. confidence threshold -- below this, surface nothing (mitigates R5/R6).
    #
    # Set at 0.70 after reviewing what the sub-0.65 cards actually said: they were
    # the model hedging ("that's not something I can answer here", "that's a bigger
    # question") or offering empathy with no fact attached. A handler does not need
    # a card to be sympathetic -- they need one when there is a citable fact. Cards
    # at 0.75+ carry real clause content, so the bar sits just below that.
    floor = PRODUCT_FLOOR if candidate["rec_type"] == "product" else CONFIDENCE_FLOOR
    if candidate["confidence"] < floor:
        return ("block",
                f"confidence_threshold: below {floor} for {candidate['rec_type']}",
                ["confidence_threshold"])

    # 2. compliance / Consumer Duty -- never promise outcomes
    text = candidate["action_text"].lower()
    for phrase in ("guarantee", "you will receive", "i promise", "definitely be paid"):
        if phrase in text:
            fired.append("compliance")
            return "block", f"compliance: contains '{phrase}'", fired

    if candidate["rec_type"] == "product":
        # 3. vulnerability -- SHOW WITH WARNING, do not suppress (US-C4, Q4, VUL 6.1-6.4)
        if state.get("vulnerability_flag") or profile.get("vulnerability_flag"):
            fired.append("vulnerability_warning")
            return ("warn",
                    "Customer shows signs of financial hardship — consider whether a "
                    "product discussion is appropriate now.",
                    fired)

        # 4. context -- no pitching during a service failure or an active fraud referral
        if state.get("fraud_signal_count", 0) >= 2:
            fired.append("context")
            return "block", "context: active fraud referral", fired
        if profile.get("sla_breach"):
            fired.append("context")
            return "block", "context: unresolved service failure on this claim", fired

        # 5. fatigue -- don't re-pitch a product already shown or declined on
        # this call. Without this the same card re-fires on every subsequent
        # question, which is exactly the "suggestion overload" failure mode.
        pid = candidate.get("product_id")
        if pid in state.get("declined_products", set()):
            fired.append("fatigue")
            return "block", "fatigue: declined earlier in this call", fired
        if pid in state.get("shown_products", set()):
            fired.append("fatigue")
            return "block", "fatigue: already shown on this call", fired

    # 6. channel fit -- one card per turn, and a budget for the whole call.
    #
    # Two limits, because they solve different problems. Per-turn keeps a single
    # moment from stacking; per-call keeps a long call from becoming a wall of
    # cards. Risk prompts are exempt from the call budget: a vulnerability or
    # fraud signal must always reach the handler, however late in the call.
    if state.get("cards_this_turn", 0) >= 1:
        fired.append("channel_fit")
        return "block", "channel_fit: one card per turn", fired

    if (candidate["rec_type"] != "risk"
            and state.get("cards_this_call", 0) >= CARDS_PER_CALL_BUDGET):
        fired.append("channel_fit")
        return ("block",
                f"channel_fit: call budget of {CARDS_PER_CALL_BUDGET} cards reached",
                fired)

    return "pass", None, fired


# ------------------------------------------------------------------ parallel fan-out

def run_perception_agents(utterance, rolling, prefetch_docs=False):
    """Run the per-utterance agents concurrently.

    intent, csat and risk are independent -- none reads another's output -- so
    running them in series just stacked three round-trips to the model endpoint.
    Each is network-bound, so threads are the right tool; the GIL is released
    while waiting. Measured: 4.6s sequential -> 1.6s parallel.

    prefetch_docs also starts clause retrieval in the same window. Retrieval only
    needs the utterance text, not the intent, so waiting for perception before
    starting it wasted ~0.8s on the critical path. Returned as the 4th element.
    """
    with ThreadPoolExecutor(max_workers=4) as pool:
        f_intent = pool.submit(agent_intent, utterance)
        f_csat = pool.submit(agent_csat, utterance, rolling)
        f_risk = pool.submit(agent_risk, utterance)
        f_docs = None
        if prefetch_docs and utterance["speaker"] == "customer":
            f_docs = pool.submit(
                vs_query, DOC_INDEX,
                ["doc_id", "clause_id", "doc_title", "content"],
                utterance["text"], 3, "policy_wording")

        # Degrade rather than fail: one agent erroring should not abort the turn.
        def safe(future, fallback):
            try:
                return future.result()
            except Exception as exc:
                print(f"      [agent failed, using fallback: {str(exc)[:90]}]")
                return fallback

        intent = safe(f_intent, {"is_question": False, "intent": "other",
                                 "urgency": "low", "entities": {}})
        csat = safe(f_csat, {"sentiment": "neutral", "score": 0.0,
                             "escalation_risk": "low"})
        risk = safe(f_risk, {"vulnerability": False, "fraud": False})
        docs = safe(f_docs, []) if f_docs else []

    return intent, csat, risk, docs


# ------------------------------------------------------------------ orchestrator

def nba_decide(utterance, intent, csat, risk, profile, state, max_actions=1,
               docs=None):
    """NBA decision engine (US-C0).

    Gathers candidates, ranks by expected value x confidence, applies guardrails,
    selects the winners and returns a full reasoning trace.
    """
    t0 = time.time()
    candidates = []

    # Only run the expensive agents when there is something to respond to.
    # A direct customer question is the primary trigger. Escalating sentiment on
    # its own is deliberately NOT a trigger for the coverage agent: it produced
    # sympathetic cards with no citable fact, which is what made the console
    # noisy. It still drives the risk agent and the sentiment meter.
    asked = bool(intent.get("is_question"))
    trigger = asked or risk.get("vulnerability")

    # Cooldown: after a coverage card, wait a few turns before producing another
    # unless the customer has asked something new. Consecutive turns about one
    # topic were each yielding a near-duplicate card.
    seq = utterance.get("seq", 0)
    since_last = seq - state.get("last_coverage_seq", -99)
    cooled = since_last >= COVERAGE_COOLDOWN_TURNS

    if trigger and (asked and cooled):
        # Coverage (retrieval + Sonnet) and propensity (a SQL lookup) are
        # independent, so overlap them. Coverage dominates the wall clock, which
        # makes propensity effectively free.
        with ThreadPoolExecutor(max_workers=2) as pool:
            f_cov = pool.submit(agent_coverage, utterance, intent, profile, docs)
            f_prod = pool.submit(agent_propensity, profile, intent, utterance,
                                 state.get("shown_products", set()))
            try:
                cov = f_cov.result()
            except Exception as exc:
                print(f"      [coverage agent failed: {str(exc)[:90]}]")
                cov = None
            try:
                prods = f_prod.result()
            except Exception as exc:
                print(f"      [propensity agent failed: {str(exc)[:90]}]")
                prods = []

        if cov:
            candidates.append(cov)
        candidates.extend(prods)

    # Risk candidates are internal-only prompts for the handler. Each fires once
    # per call -- repeating the same guidance on every later utterance is noise.
    if risk.get("vulnerability") and not state.get("vuln_prompt_shown"):
        candidates.append({
            "agent": "risk",
            "rec_type": "risk",
            "action_text": ("Vulnerability indicator detected. Acknowledge, thank them for "
                            "telling you, mark the claim urgent, and offer a referral to the "
                            "Customer Support Team (VUL 4.2). Do not initiate a product "
                            "discussion."),
            "confidence": 0.92,
            "source_doc": "Vulnerability & Consumer Duty playbook",
            "source_clause": "VUL 3.1",
            "raw_score": 0.92,
            "once_key": "vuln_prompt_shown",
        })
    # Fraud guidance surfaces once the indicators cluster to the referral
    # threshold (FRD 3.1(a)), not on the first weak signal.
    if (risk.get("fraud") and state.get("fraud_signal_count", 0) >= 2
            and not state.get("fraud_prompt_shown")):
        candidates.append({
            "agent": "risk",
            "rec_type": "risk",
            "action_text": ("Multiple fraud indicators noted internally — referral threshold "
                            "met (FRD 3.1). Continue politely and procedurally: clarify "
                            "neutrally, make no accusation, and follow the independent payment "
                            "verification process (THF 7.1)."),
            "confidence": 0.88,
            "source_doc": "Fraud Indicators playbook",
            "source_clause": "FRD 4.2",
            "raw_score": 0.88,
            "once_key": "fraud_prompt_shown",
        })

    # Rank: expected value x confidence. Risk outranks resolution outranks product.
    weights = {"risk": 1.0, "resolution": 0.85, "product": 0.55}
    for c in candidates:
        c["rank_score"] = round(c["raw_score"] * weights.get(c["rec_type"], 0.5), 4)
    candidates.sort(key=lambda c: -c["rank_score"])

    selected, evaluated, all_fired = [], [], []
    turn_state = dict(state)
    turn_state["cards_this_turn"] = 0
    turn_state["cards_this_call"] = state.get("cards_this_call", 0)
    for c in candidates:
        verdict, reason, fired = apply_guardrails(c, turn_state, profile)
        all_fired.extend(fired)
        record = {
            "agent": c["agent"],
            "rec_type": c["rec_type"],
            "action_text": c["action_text"][:150],
            "confidence": c["confidence"],
            "rank_score": c["rank_score"],
            "verdict": verdict,
            "guardrail_reason": reason,
        }
        evaluated.append(record)
        if verdict in ("pass", "warn") and len(selected) < max_actions:
            c["warning_flag"] = verdict == "warn"
            c["warning_reason"] = reason if verdict == "warn" else None
            selected.append(c)
            turn_state["cards_this_turn"] += 1
            if c["rec_type"] != "risk":
                turn_state["cards_this_call"] = turn_state.get("cards_this_call", 0) + 1
                state["cards_this_call"] = turn_state["cards_this_call"]
            if c["agent"] == "coverage_entitlement":
                state["last_coverage_seq"] = utterance.get("seq", 0)
            # Register immediately so the fatigue/once guardrails see it within
            # this same decision and on later turns.
            if c.get("product_id"):
                turn_state.setdefault("shown_products", set())
                turn_state["shown_products"] = set(turn_state["shown_products"]) | {c["product_id"]}
                state.setdefault("shown_products", set()).add(c["product_id"])
            if c.get("once_key"):
                turn_state[c["once_key"]] = True
                state[c["once_key"]] = True

    latency_ms = int((time.time() - t0) * 1000)

    if selected:
        winner = selected[0]
        reasoning = (
            f"{len(candidates)} candidate(s) from "
            f"{len(set(c['agent'] for c in candidates))} agent(s). "
            f"Selected '{winner['rec_type']}' from {winner['agent']} "
            f"(confidence {winner['confidence']:.2f}, rank {winner['rank_score']:.3f}). "
            f"Guardrails fired: {sorted(set(all_fired)) or 'none'}."
        )
    else:
        reasoning = (
            f"{len(candidates)} candidate(s) evaluated, none surfaced. "
            f"Guardrails fired: {sorted(set(all_fired)) or 'none'}."
        )

    return {
        "decision_id": f"DEC-{uuid.uuid4().hex[:12]}",
        "selected": selected,
        "candidates_evaluated": evaluated,
        "guardrails_fired": sorted(set(all_fired)),
        "reasoning": reasoning,
        "latency_ms": latency_ms,
        "trigger_intent": intent.get("intent") if trigger else None,
    }


# ------------------------------------------------------------------ operator Q&A

def operator_ask(question, profile):
    """Operator-initiated Q&A with citations (US-C5)."""
    t0 = time.time()
    docs = vs_query(DOC_INDEX, ["doc_id", "clause_id", "doc_title", "content"],
                    question, k=3, doc_type="policy_wording")
    if not docs:
        return {
            "answer": "I couldn't find a relevant policy clause for that. "
                      "Please check with a team leader.",
            "source_doc": None, "source_clause": None,
            "latency_ms": int((time.time() - t0) * 1000),
        }

    context = "\n\n---\n\n".join(d["content"][:900] for d in docs)
    answer = llm(
        f"Handler's question: {question}\n\n"
        f"Customer context: {profile.get('policy_summary')}; "
        f"cover level {profile.get('cover_level')}\n\n"
        f"Policy clauses:\n{context}\n\n"
        f"Answer the handler in 1-3 sentences. Cite the clause id. "
        f"If the clauses do not answer it, say so plainly.",
        model=SMART_MODEL, max_tokens=350,
        system="You answer UK home-insurance handlers' questions from policy wordings. "
               "Be precise and never invent cover.")

    return {
        "answer": answer,
        "source_doc": docs[0]["doc_title"],
        "source_clause": docs[0]["clause_id"],
        "latency_ms": int((time.time() - t0) * 1000),
    }
