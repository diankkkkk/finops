"""G2, "Explain this decline": a short case note from AI Gateway on one authorization's scored response.

The prompt is a plain-words view of the scored response and nothing else: no feed context, no label, no
cardholder, no ids or engineering names. The model has no tools, so it reads and writes nothing. Its note is then
checked in code: every number in it must be a number the view carries, and it may name no vendor brand,
engineering identifier or segment code. A note that fails (a rounding, a percentage, an invented count, a raw
feature name) is rejected whole, and the panel shows the response-only text instead, built by code from the view.

The call runs as the app service principal (`CAN_QUERY` on the endpoint). It is tagged for the gateway's usage
table with the kit's request tags (the signed-in user as the analyst) and its real tokens go to a spend ledger.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol, TypeAlias

from fastapi import Depends, FastAPI, Request
from fins_coworker.mechanics.gateway import TAGS_HEADER, request_tags, tokens_of

from ..contract import ScoringResponse
from ..core._base import LifespanDependency
from ..core._config import logger
from ..live import startup
from ..models import CaseNoteOut, FallbackReason, NoteCitation, NoteSource
from .budget import OperatorBudget, shared_budget

ENDPOINT_ENV = "FRAUD_DEMO_NOTE_ENDPOINT"
# The fast tier: a four to six sentence note over a short view needs no heavy model (the heavy tier took 4.7 s live, 10/22).
DEFAULT_ENDPOINT = "databricks-claude-haiku-5-5"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "case_notes.json"
PROJECT = "fraud-false-decline-demo"
# A note that reaches the cap is cut off, not used.
MAX_TOKENS = 800
# A number on its own: digits inside codes (T3OXTRV, txn_count_1h, a feature hash) are not numbers.
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?!\w)")

SYSTEM_PROMPT = """You write a short case note for a card fraud analyst about one scored authorization.
The user message is a plain-words view of the scoring service's response, as JSON. It is all you know.

Explain in plain words: what happened, what decided it and against which threshold, what each of the four \
scores says, and which factors pushed the issuer model's score up or down.

Rules:
- Use only numbers that appear in the JSON, written as they appear. Do not round them, turn them into \
percentages, or do arithmetic with them. If you are unsure of a number, leave it out.
- Add no numbers of your own: no counts, rates, money or dates.
- Name each score and factor exactly as the JSON names it. Use no other names or codes.
- Say once that the network, consortium and bureau scores are simulated and the data is synthetic.
- Say where the issuer model's features came from, as the JSON says it. Never call the features live, current \
or real time unless the JSON says they are kept current by the real-time stream.
- You recommend nothing and change nothing. The issuer authorization host decides.
- Four to six short sentences. Plain words. No em dashes, no lists, no headings, no markdown."""

# One name per source and per factor, the same words as the case card (ui/lib/contract.ts SOURCE_LABEL and
# FEATURE_LABEL; test_case_note pins them equal). Vendor brands and engineering names never reach the model.
SOURCE_NAME = {"network_di": "Network score", "plaid": "Consortium score", "ews": "Bureau score",
               "issuer_inhouse": "Issuer model"}
DECIDER = {"network_di_rules": "the network score plus static rules", "network_di": "the network score",
           "plaid": "the consortium score", "ews": "the bureau score", "issuer_inhouse": "the issuer model"}
FEATURE_LABEL = {
    "tenure_days": "Tenure", "account_tier_ord": "Card tier", "amount_requested": "Amount", "log_amount": "Amount",
    "mcc_group": "Merchant type", "payment_channel": "Channel", "is_card_present": "Card present",
    "is_cross_border": "Cross-border", "hour_of_day_local": "Local time", "txn_count_10m": "Purchases, last 10 minutes",
    "txn_count_1h": "Purchases, last hour", "txn_count_24h": "Purchases, last 24 hours",
    "amount_sum_24h": "Spend, last 24 hours", "distinct_mcc_24h": "Merchant types, last 24 hours",
    "xb_travel_count_30d": "Cross-border travel, last 30 days", "avg_amount_30d": "Average purchase, last 30 days",
    "amount_to_avg_30d": "Amount against usual", "seconds_since_last_txn": "Last purchase",
    "new_device_7d": "New device this week", "plaid_signal": "Consortium signal", "ews_signal": "Bureau signal",
}
REASON_LABEL = {"XB_TRAVEL": "cross-border travel", "RISK_PATTERN": "risk pattern", "LINK_FRESH": "fresh account link",
                "ACCOUNT_SIGNAL": "account signal", "NEW_ACCOUNT": "new account", "BASELINE": "nothing raised",
                "CNP": "card not present"}
FEATURES_FROM = {"replay": "the authorization's own history, replayed", "batch_seed": "Lakebase, seeded in batch",
                 "missing": "no feature row, so defaults", "rtm": "Lakebase, kept current by the real-time stream"}
DONE = {"approve": "Approved", "decline": "Declined", "review": "Sent to review"}
SIMULATED = "Network, consortium and bureau scores are simulated. The data is synthetic."
# Words that must not reach the analyst: vendor brands, engineering identifiers, segment codes.
BANNED = re.compile(r"\b(?:plaid|ews|network_di\w*|issuer_inhouse)\b|\b[a-z]+(?:_[a-z0-9]+)+\b"
                    r"|\bT[123][POM][XD](?:TRV|GRO|DIG|RET)\b", re.IGNORECASE)


def numbers(text: str) -> list[str]:
    return NUMBER.findall(text)


def score_text(x: float) -> int:
    """The case card's display: every score and threshold on the 0 to 999 scale, as a whole number."""
    return int(round(min(max(float(x), 0.0), 999.0)))


def feature_label(feature: str) -> str:
    return FEATURE_LABEL.get(feature, feature.replace("_", " ").capitalize())


def reason_label(code: str) -> str:
    return REASON_LABEL.get(code, code.replace("_", " ").lower())


def view(r: ScoringResponse) -> dict[str, Any]:
    """The plain-words view the model reads and the note is checked against: display names, whole-number scores,
    no ids, codes, hashes, versions or timings."""
    return {
        "outcome": DONE[r.recommendation],
        "decided_by": DECIDER[r.deciding_source],
        "decline_threshold": score_text(r.decline_threshold),
        "review_threshold": score_text(r.review_threshold),
        "scores": [{"name": SOURCE_NAME[s.source], "score": score_text(s.score), "band": s.score_band,
                    **({} if s.source == "issuer_inhouse" else {"reason": reason_label(s.reason_code)})}
                   for s in r.scores],
        "issuer_model_factors": [{"factor": feature_label(x.feature), "effect": x.direction.replace("_", " ")}
                                 for x in r.inhouse_reasons],
        "issuer_model_features_from": FEATURES_FROM.get(r.feature_source, "not stated"),
        "simulated": SIMULATED,
    }


def _leaves(v: Any, path: str = "") -> list[tuple[str, Any]]:
    if isinstance(v, dict):
        return [x for k, sub in v.items() for x in _leaves(sub, f"{path}.{k}" if path else k)]
    if isinstance(v, list):
        return [x for i, sub in enumerate(v) for x in _leaves(sub, f"{path}[{i}]")]
    return [(path, v)]


def view_numbers(response: ScoringResponse) -> dict[float, str]:
    """Every number the view carries, by value, with the first field it sits in. Numbers inside string fields
    count too, found with the same pattern as the note's."""
    found: dict[float, str] = {}
    for path, v in _leaves(view(response)):
        if isinstance(v, bool) or v is None:
            continue
        vals = [abs(float(v))] if isinstance(v, int | float) else [float(n) for n in numbers(str(v))]
        for x in vals:
            found.setdefault(x, path)
    return found


def check(text: str, response: ScoringResponse) -> tuple[list[NoteCitation], list[str]]:
    """(each number in the note with the view field it came from, the numbers the view does not have).
    Compared by value, so the note's 812 is the view's 812, and 81 or 81% is not."""
    known = view_numbers(response)
    cited, invented = [], []
    for n in numbers(text):
        field = known.get(float(n))
        if field is None:
            invented.append(n)
        elif all(c.number != n for c in cited):
            cited.append(NoteCitation(number=n, field=field))
    return cited, invented


def banned_terms(text: str) -> list[str]:
    return sorted({m.group(0) for m in BANNED.finditer(text)})


def fallback_text(r: ScoringResponse) -> str:
    """The view only, in fixed words. Every number is a view field and every name a display name, so it passes
    `check` and `banned_terms` by construction."""
    v = view(r)
    scores = ", ".join(f"{s['name']} {s['score']} ({s['band']})" for s in v["scores"])
    factors = "; ".join(f"{f['factor']} {f['effect']}" for f in v["issuer_model_factors"])
    return (f"{v['outcome']} on {v['decided_by']}. Decline threshold {v['decline_threshold']}, "
            f"review threshold {v['review_threshold']}. Scores: {scores}. "
            f"Issuer model factors, strongest first: {factors}. {SIMULATED} {r.disclaimer}")


def prompt(response: ScoringResponse) -> list[dict[str, str]]:
    """The two messages sent. The user message is the view of the scored response, and only that."""
    return [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(view(response), sort_keys=True)}]


def _note(response: ScoringResponse, text: str | None, source: NoteSource, model: str | None,
          mode: Literal["mock", "live"], reason: FallbackReason | None = None) -> CaseNoteOut:
    if text is not None:
        text = text.replace(" \u2014 ", ", ").replace("\u2014", ", ").strip()
        cited, invented = check(text, response)
        terms = banned_terms(text)
        if terms:
            logger.info("case note %s rejected: %d engineering or vendor terms", response.authorization_id, len(terms))
        if not invented and not terms:
            return CaseNoteOut(authorization_id=response.authorization_id, text=text, source=source, model=model,
                               citations=cited, rejected_numbers=[], fallback_reason=None, data_mode=mode)
        if invented:
            logger.info("case note %s rejected: %d numbers not in the view", response.authorization_id, len(invented))
        reason = "rejected"
    else:
        invented = []
    fb = fallback_text(response)
    return CaseNoteOut(authorization_id=response.authorization_id, text=fb, source="response only", model=model,
                       citations=check(fb, response)[0], rejected_numbers=invented, fallback_reason=reason,
                       data_mode=mode)


class CaseNotes(Protocol):
    mode: str

    def note(self, response: ScoringResponse, analyst: str | None) -> CaseNoteOut: ...


class MockCaseNotes:
    """Notes recorded from the endpoint (`fixtures/case_notes.json`), checked against the current response the
    same way a live note is. A recording made under another routing version fails the check and falls back."""

    mode = "mock"

    def __init__(self, fixture: Path = FIXTURE):
        doc = json.loads(fixture.read_text())
        self._notes = {n["authorization_id"]: n for n in doc["notes"]}

    def note(self, response: ScoringResponse, analyst: str | None) -> CaseNoteOut:
        n = self._notes.get(response.authorization_id)
        if n is None:
            return _note(response, None, "response only", None, "mock", reason="no_recording")
        return _note(response, n["text"], "mock fixture", n["model"], "mock")


def _text(content: Any) -> str | None:
    """Claude through the gateway answers with a list of content blocks; the note is the text blocks joined. The
    blocks can also arrive serialized as a JSON string (the portfolio agent's first live run, 10/22)."""
    if isinstance(content, str) and content.lstrip().startswith('[{"type"'):
        try:
            content = json.loads(content)
        except ValueError:
            return content
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content
                       if isinstance(b, dict) and b.get("type") in ("text", "output_text")) or None
    return content


class LiveCaseNotes:
    mode = "live"

    CACHE_MAX = 256

    def __init__(self, service_client: Any, endpoint: str, budget: OperatorBudget | None = None):
        self._client, self.endpoint = service_client, endpoint
        self.budget = budget or OperatorBudget.from_env()
        self.ledger = self.budget.ledger
        # A checked model note per (authorization, view): opening the same case again shows the same note at once
        # and spends nothing. A response that changes (a new routing version) is a new key.
        self._cache: dict[tuple[int, str], CaseNoteOut] = {}

    def note(self, response: ScoringResponse, analyst: str | None) -> CaseNoteOut:
        key = (response.authorization_id, json.dumps(view(response), sort_keys=True))
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        out = self._call(response, analyst)
        if out.source == "AI Gateway":
            if len(self._cache) >= self.CACHE_MAX:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = out
        return out

    def _call(self, response: ScoringResponse, analyst: str | None) -> CaseNoteOut:
        actor = {"analyst": analyst, "run": f"case_note.{response.authorization_id}"}
        crid = f"case-note-{response.authorization_id}"
        # The kit's tag set (tier, analyst, run, request), plus the project and feature this repo tags with.
        tags = {**json.loads(request_tags("note", {"client_request_id": crid}, actor)[TAGS_HEADER]),
                "project": PROJECT, "feature": "case_note"}
        if self.budget.spent(actor):  # G9: refuse before the call, with a plain message
            logger.info("case note %s: model budget spent", response.authorization_id)
            return _note(response, None, "response only", self.endpoint, "live", reason="budget_spent")
        # The raw invocations call, because the SDK's query() refuses the `thinking` field. With thinking on, the
        # model spent most of the budget reasoning about a six-sentence note (4.6 s, 800 tokens; off: 1.7 s, 225
        # tokens, live 10/22).
        body = {"messages": prompt(response), "max_tokens": MAX_TOKENS, "thinking": {"type": "disabled"},
                "usage_context": tags, "client_request_id": crid}
        try:
            res = self._client.api_client.do("POST", f"/serving-endpoints/{self.endpoint}/invocations", body=body)
        except Exception as e:  # the SDK's error classes, a timeout: the response-only text stands in
            logger.warning("case note %s: %s", response.authorization_id, type(e).__name__)
            return _note(response, None, "response only", self.endpoint, "live", reason="model_error")
        tokens = self.budget.meter(res, actor, feature="case_note", endpoint=self.endpoint, ref=crid)
        logger.info("case note %s: %d tokens, %s", response.authorization_id, tokens, self.endpoint)
        choices = res.get("choices") or []
        message = choices[0].get("message") if choices else None
        text = _text(message.get("content")) if message else None
        if not text or ((res.get("usage") or {}).get("completion_tokens") or 0) >= MAX_TOKENS:
            return _note(response, None, "response only", self.endpoint, "live", reason="model_error")
        return _note(response, text, "AI Gateway", self.endpoint, "live")


def make_case_notes(mode: str | None = None, env: Mapping[str, str] | None = None) -> CaseNotes:
    env = os.environ if env is None else env
    mode = (mode if mode is not None else env.get("FRAUD_DEMO_DATA", "mock")).strip().lower()
    if mode == "live":
        return LiveCaseNotes(startup.service_client(), env.get(ENDPOINT_ENV) or DEFAULT_ENDPOINT, shared_budget(env))
    return MockCaseNotes()


class _CaseNotesDependency(LifespanDependency):
    @asynccontextmanager
    async def lifespan(self, app: FastAPI) -> AsyncGenerator[None, None]:
        app.state.case_notes = make_case_notes()
        yield

    @staticmethod
    def __call__(request: Request) -> CaseNotes:
        return request.app.state.case_notes


CaseNotesDep: TypeAlias = Annotated[CaseNotes, Depends(_CaseNotesDependency.__call__)]
