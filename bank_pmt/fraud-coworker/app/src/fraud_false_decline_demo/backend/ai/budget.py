"""Model spend per person for the app's AI surfaces (lane G9), on the kit's gateway mechanics.

The case note (G2) and the analyst chat (G3) meter their real tokens into one shared SpendLedger, so a signed-in
user has one budget across both. The operator is the kit's budget_key of the call's actor: the signed-in user's
email, or 'fleet' when there is none.

The ceiling is per person per UTC day: FRAUD_DEMO_AI_BUDGET_TOKENS tokens, reset at 00:00 UTC. The day is part of the
ledger key, so a new day is a new budget and yesterday's tokens do not count against today.

A person at the ceiling can ask for more. The request and the approval are the kit's budget module (fins_coworker.budgets)
on the durable fraud_ops.ai_budget_events log (ai/budget_store.py). An approved request raises that person's ceiling for the day.
The ceiling is read from the log and cached for a few seconds, so a raise reaches the chat and the case note without a
redeploy. If the log cannot be read, the ceiling stays at the base: a raise is never invented, and a person stays halted.

The ledger is the enforcer and lives in this process. It is seeded at startup from today's rows of fraud_ops.ai_spend
(spend_store.attach), and every metered call is handed to a writer that appends its row after the response has gone.
Before each model call the operator's spend is read against the ceiling; a spent budget refuses the call, with a
plain message, never a silent stop.
"""
from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from fins_coworker.budgets import (
    BudgetError,
    BudgetPolicy,
    BudgetRequest,
    BudgetStore,
    approve_budget,
    ceiling_for,
    fold_requests,
    request_budget,
)
from fins_coworker.mechanics.gateway import SpendLedger, budget_key

from ..core._config import logger

BUDGET_ENV = "FRAUD_DEMO_AI_BUDGET_TOKENS"
DEFAULT_BUDGET_TOKENS = 200_000
IN_PROCESS = "in process only"
GRANT_CACHE_SECONDS = 5.0


def utc_day() -> str:
    return datetime.now(UTC).date().isoformat()


@dataclass(frozen=True)
class SpendRow:
    """One metered call, as fraud_ops.ai_spend records it. `day` is the UTC day the budget counts it against."""

    day: str
    at: str
    analyst: str
    feature: str
    endpoint: str
    tokens: int
    ref: str


class SpendSink(Protocol):
    def record(self, row: SpendRow) -> None: ...


class OperatorBudget:
    """A SpendLedger plus one token ceiling per person per UTC day, and the day's totals for every person."""

    def __init__(self, ceiling: int = DEFAULT_BUDGET_TOKENS, ledger: SpendLedger | None = None, *,
                 today: Callable[[], str] = utc_day, clock: Callable[[], float] = time.monotonic):
        self.ceiling, self.ledger = int(ceiling), ledger or SpendLedger()
        self.writer: SpendSink | None = None
        self.persistence = IN_PROCESS
        self._today = today
        self._clock = clock
        self._lock = threading.Lock()
        self._day_totals: dict[str, int] = {}
        self._day_by_person: dict[str, dict[str, int]] = {}
        self.store: BudgetStore | None = None
        self._approvers_group = ""
        self._grant_cache: dict[tuple[str, str], tuple[float, int]] = {}

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> OperatorBudget:
        env = os.environ if env is None else env
        return cls(int(env.get(BUDGET_ENV) or DEFAULT_BUDGET_TOKENS))

    def _window(self, actor: Mapping[str, Any] | None, day: str) -> dict[str, Any]:
        a = dict(actor or {})
        return {**a, "budget_analyst": f"{budget_key(a)}|{day}"}

    def today(self) -> str:
        return self._today()

    def used(self, actor: Mapping[str, Any] | None) -> int:
        """Tokens this person has spent today."""
        return self.ledger.per_user(self._window(actor, self._today())["budget_analyst"])

    def attach_store(self, store: BudgetStore, *, approvers_group: str) -> None:
        """Live mode: the durable request and approval log, and the group whose members may approve."""
        self.store = store
        self._approvers_group = approvers_group
        self._grant_cache.clear()

    def policy(self) -> BudgetPolicy:
        """The kit policy: the base ceiling; approvers are the approvers group on the caller's own groups; a second
        person approves every raise, so a requester can't approve their own (four-eyes, kit ADR 0008)."""
        group = self._approvers_group

        def is_approver(identity: Mapping[str, Any]) -> bool:
            return bool(group) and group in set(identity.get("groups") or ())

        return BudgetPolicy(base_tokens=self.ceiling, is_approver=is_approver, allow_self_approval=False)

    def ceiling_of(self, actor: Mapping[str, Any] | None) -> int:
        """This person's ceiling today: the base, plus any approved raises in the durable log."""
        if self.store is None:
            return self.ceiling
        person, day = budget_key(dict(actor or {})), self._today()
        now = self._clock()
        cached = self._grant_cache.get((person, day))
        if cached is not None and now - cached[0] < GRANT_CACHE_SECONDS:
            return cached[1]
        try:
            value = ceiling_for(self.store, self.policy(), person, day)
        except Exception as e:  # the log is not readable: stay at the base, never a raise nobody approved
            logger.warning("ai budget: raises not read (%s); the ceiling stays at the base", type(e).__name__)
            value = self.ceiling
        self._grant_cache[(person, day)] = (now, value)
        return value

    def spent(self, actor: Mapping[str, Any] | None) -> bool:
        return self.used(actor) >= self.ceiling_of(actor)

    def request_more(self, actor: Mapping[str, Any] | None, tokens: int, reason: str,
                     now: datetime | None = None) -> tuple[BudgetRequest, bool]:
        """The person asks for more tokens today. Returns (request, deduplicated). Refused when no store is attached."""
        if self.store is None:
            raise BudgetError("unavailable", "the budget record is not attached in this process")
        person = budget_key(dict(actor or {}))
        when = now or datetime.now(UTC)
        return request_budget(self.store, self.policy(), principal=person, budget_window=self._today(),
                              tokens=tokens, reason=reason, requested_by=person, now=when)

    def approve_request(self, request_id: str, approver: Mapping[str, Any], reason: str,
                        now: datetime | None = None) -> tuple[BudgetRequest, bool]:
        """An approver approves a pending request for today. Returns (request, already_decided)."""
        if self.store is None:
            raise BudgetError("unavailable", "the budget record is not attached in this process")
        when = now or datetime.now(UTC)
        window = self._today()
        settled, already = approve_budget(self.store, self.policy(), request_id=request_id,
                                          budget_window=window, approver=approver, reason=reason, now=when)
        with self._lock:
            self._grant_cache.pop((settled.principal, window), None)
        return settled, already

    def requests_today(self, now: datetime | None = None) -> list[BudgetRequest]:
        """Every request in today's window, pending or decided, oldest first (for the approvers' panel)."""
        if self.store is None:
            return []
        when = now or datetime.now(UTC)
        folded = fold_requests(self.store.events(self._today()), when)
        return sorted(folded.values(), key=lambda r: r.requested_at)

    def people_today(self) -> dict[str, int]:
        """Tokens each person has spent today, in this process and in the rows restored at start."""
        with self._lock:
            return dict(self._day_by_person.get(self._today(), {}))

    def used_today(self) -> int:
        """Tokens every person has spent today, in this process and in the rows restored at start."""
        with self._lock:
            return self._day_totals.get(self._today(), 0)

    def meter(self, response: Any, actor: Mapping[str, Any] | None, *, feature: str = "", endpoint: str = "",
              ref: str = "") -> int:
        """Add one call's real tokens to the ledger and hand its row to the writer. Returns the tokens added."""
        a = dict(actor or {})
        day = self._today()
        tokens = self.ledger.meter(response, self._window(a, day))
        if not tokens:
            return 0
        with self._lock:
            self._day_totals[day] = self._day_totals.get(day, 0) + tokens
            who = budget_key(a)
            by_person = self._day_by_person.setdefault(day, {})
            by_person[who] = by_person.get(who, 0) + tokens
        if self.writer is not None:
            at = datetime.now(UTC).isoformat(timespec="seconds")
            self.writer.record(SpendRow(day=day, at=at, analyst=budget_key(a), feature=feature or str(a.get("run", "")),
                                        endpoint=endpoint, tokens=tokens, ref=ref))
        return tokens

    def restore(self, day: str, rows: Iterable[tuple[str, int]]) -> int:
        """Seed one day's totals from the stored rows, one (person, tokens) pair per person. Call once, before serving.
        Nothing is written back: the rows already exist."""
        restored = [(who, int(tokens)) for who, tokens in rows if int(tokens) > 0]
        total = 0
        for who, tokens in restored:
            self.ledger.meter({"usage": {"total_tokens": tokens}}, {"budget_analyst": f"{who}|{day}"})
            total += tokens
        with self._lock:
            self._day_totals[day] = self._day_totals.get(day, 0) + total
            by_person = self._day_by_person.setdefault(day, {})
            for who, tokens in restored:
                by_person[who] = by_person.get(who, 0) + tokens
        return total


_shared: OperatorBudget | None = None
_lock = threading.Lock()


def shared_budget(env: Mapping[str, str] | None = None) -> OperatorBudget:
    """The one budget the live note and chat share in this process."""
    global _shared
    with _lock:
        if _shared is None:
            _shared = OperatorBudget.from_env(env)
        return _shared
