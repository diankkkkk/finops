"""The person's own AI budget and the approvers' panel, on the kit's budget module (issue #82).

Each function takes the process budget and the caller's identity. The approver check is the kit's: the caller's groups,
read fresh from their own /Me by the route, must include the approvers group, and the approver can't be the requester
(four-eyes): a second person in the approvers group approves every raise. Every dollar figure is at the kit's
illustrative price, labelled as not a quote.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from fins_coworker.budgets import BudgetError, BudgetRequest
from fins_coworker.mechanics.gateway import (
    ILLUSTRATIVE_DEFAULT_PRICE_PER_1K,
    ILLUSTRATIVE_PRICE_LABEL,
    ILLUSTRATIVE_PRICE_TABLE,
    usd_from_tokens,
)

from .budget import OperatorBudget


def _request_out(req: BudgetRequest, *, deduplicated: bool = False) -> dict[str, Any]:
    out = req.to_dict()
    out["deduplicated"] = deduplicated
    return out


def _usd(tokens: int) -> float:
    return round(usd_from_tokens(tokens, "claude", ILLUSTRATIVE_PRICE_TABLE, ILLUSTRATIVE_DEFAULT_PRICE_PER_1K), 4)


def is_approver(groups: Iterable[str], approvers_group: str) -> bool:
    return bool(approvers_group) and approvers_group in set(groups)


def status(budget: OperatorBudget, person: str, *, now: datetime | None = None) -> dict[str, Any]:
    """The person's ceiling, use and requests today. Read only."""
    when = now or datetime.now(UTC)
    actor = {"analyst": person}
    ceiling, used = budget.ceiling_of(actor), budget.used(actor)
    mine = [r for r in budget.requests_today(when) if r.principal == person]
    pending = next((r for r in reversed(mine) if r.status == "pending"), None)
    return {
        "person": person,
        "budget_window": budget.today(),
        "base_ceiling": budget.ceiling,
        "ceiling": ceiling,
        "granted_today": max(0, ceiling - budget.ceiling),
        "used": used,
        "halted": used >= ceiling,
        "pending": _request_out(pending) if pending else None,
        "latest": _request_out(mine[-1]) if mine else None,
        "usd": _usd(used),
        "ceiling_usd": _usd(ceiling),
        "price_label": ILLUSTRATIVE_PRICE_LABEL,
        "persistence": budget.persistence,
        "record_attached": budget.store is not None,
    }


def request_more(budget: OperatorBudget, person: str, tokens: int, reason: str, *,
                 now: datetime | None = None) -> dict[str, Any]:
    req, deduplicated = budget.request_more({"analyst": person}, tokens, reason, now=now)
    return _request_out(req, deduplicated=deduplicated)


def approve(budget: OperatorBudget, *, approver_email: str, groups: Iterable[str], approvers_group: str,
            request_id: str, reason: str, now: datetime | None = None) -> dict[str, Any]:
    """Refused for anyone outside the approvers group on their own groups. Returns the settled request, with
    already_decided=True when an earlier approval holds."""
    identity = {"email": approver_email, "groups": sorted(set(groups))}
    if not is_approver(identity["groups"], approvers_group):
        raise BudgetError("not-approver", "only an approver can approve a budget request")
    req, already = budget.approve_request(request_id, identity, reason, now=now)
    out = _request_out(req)
    out["already_decided"] = already
    return out


def admin(budget: OperatorBudget, *, groups: Iterable[str], approvers_group: str,
          now: datetime | None = None) -> dict[str, Any]:
    """Every person with spend or a request today, their ceiling, and the requests. Approvers only."""
    if not is_approver(groups, approvers_group):
        raise BudgetError("not-approver", "only an approver can see the budgets panel")
    when = now or datetime.now(UTC)
    requests = budget.requests_today(when)
    spend = budget.people_today()
    people = sorted(set(spend) | {r.principal for r in requests})
    rows = []
    for person in people:
        actor = {"analyst": person}
        spent = spend.get(person, 0)
        ceiling = budget.ceiling_of(actor)
        rows.append({
            "principal": person,
            "spent_tokens": spent,
            "ceiling_tokens": ceiling,
            "spent_usd": _usd(spent),
            "ceiling_usd": _usd(ceiling),
            "halted": spent >= ceiling,
            "is_fleet": False,
        })
    return {
        "budget_window": budget.today(),
        "rows": rows,
        "requests": [_request_out(r) for r in requests],
        "price_label": ILLUSTRATIVE_PRICE_LABEL,
    }
