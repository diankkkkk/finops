"""The durable AI-budget request and approval log, `fraud_ops.ai_budget_events` (issue #82, fins-coworker-kit budgets).

The kit owns the logic: fins_coworker.budgets decides what a request, an approval and a ceiling mean. This module is the
warehouse half of the kit's BudgetStore contract: append one row, read one day's rows. Rows are written by the app
service principal, after the app has checked the caller's own groups (the approvers' group for an approval). Nothing
updates or deletes a row; the table is append-only in the governance DDL.

Reads return each row as the kit names its columns (budget_event_from_row). A timestamp that comes back without a zone
is read as UTC, the zone the app writes.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from fins_coworker.budgets import BudgetError, BudgetEvent, budget_event_from_row, budget_event_row

TABLE = "fraud_ops.ai_budget_events"
_ROW = (
    "ARRAY<STRUCT<event_id: STRING, kind: STRING, request_id: STRING, principal: STRING, budget_window: STRING, "
    "event_at: STRING, actor: STRING, tokens: BIGINT, reason: STRING, expires_at: STRING, self_approved: BOOLEAN>>"
)
# The rows arrive as one JSON parameter and are read with from_json, as the spend rows are. A serverless INSERT
# needs SELECT on the target as well as MODIFY (gate2_grants.sql).
INSERT_SQL = f"""
INSERT INTO {TABLE} (event_id, kind, request_id, principal, budget_window, `at`, actor, tokens, reason, expires_at,
                     self_approved)
SELECT r.event_id, r.kind, r.request_id, r.principal, r.budget_window, CAST(r.event_at AS TIMESTAMP), r.actor,
       r.tokens, r.reason, CAST(r.expires_at AS TIMESTAMP), r.self_approved
FROM (SELECT inline(from_json(:rows_json, '{_ROW}'))) r
"""
DAY_SQL = f"""
SELECT event_id, kind, request_id, principal, budget_window, `at`, actor, tokens, reason, expires_at, self_approved
FROM {TABLE}
WHERE budget_window = :day
ORDER BY `at`, event_id
"""


def _utc(value: Any) -> Any:
    """A timestamp as an aware datetime. Strings are parsed; a naive value is UTC, the zone the app writes."""
    if value is None or value == "":
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


class WarehouseBudgetStore:
    """The kit's BudgetStore over the app's warehouse session. `session` is a callable returning a session with
    `query(name, sql, **params)`, as spend_store uses it (the app service principal)."""

    def __init__(self, session: Callable[[], Any]):
        self._session = session

    def append(self, event: BudgetEvent) -> None:
        record = budget_event_row(event)
        record["event_at"] = record.pop("at")
        payload = json.dumps([record])
        try:
            self._session().query("ai_budget_insert", INSERT_SQL, rows_json=payload)
        except Exception as e:  # the table is missing, the warehouse is down: a refusal the person can read, not a 500
            raise BudgetError("unavailable", f"the budget record could not be written ({type(e).__name__})") from e

    def events(self, budget_window: str) -> Sequence[BudgetEvent]:
        try:
            rows = self._session().query("ai_budget_day", DAY_SQL, day=budget_window)
        except Exception as e:  # the same refusal as a failed write
            raise BudgetError("unavailable", f"the budget record could not be read ({type(e).__name__})") from e
        out: list[BudgetEvent] = []
        for raw in rows:
            row = dict(raw)
            row["at"] = _utc(row.get("at"))
            row["expires_at"] = _utc(row.get("expires_at"))
            out.append(budget_event_from_row(row))
        return out
