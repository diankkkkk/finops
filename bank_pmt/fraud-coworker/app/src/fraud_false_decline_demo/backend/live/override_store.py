"""The durable override record, `fraud_ops.routing_override` (kit issue #89, fins_coworker.overrides).

The kit owns what an override means: who decided, the agent's recommendation, the reason, and the time. This module is
the warehouse half of the kit's OverrideStore contract: append one row, read one subject's rows. Rows are written on the
approver's own session (the OBO user), so Unity Catalog refuses a row from anyone the approvers grant does not cover,
and the row names the same person the app checked. Nothing updates or deletes a row; the table is append-only in the
governance DDL (gate2_governance.sql).

An override never writes routing and never approves. This table is the only thing it changes.

Reads return each row as the kit names its columns (override_from_row). A timestamp that comes back without a zone is
read as UTC, the zone the app writes.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import Any

from fins_coworker.overrides import OverrideRecord, override_from_row, override_row

TABLE = "fraud_ops.routing_override"
_ROW = (
    "ARRAY<STRUCT<override_id: STRING, subject_kind: STRING, subject_id: STRING, subject_hash: STRING, "
    "recommendation: STRING, decision: STRING, actor: STRING, reason: STRING, recorded_at: STRING>>"
)
# The rows arrive as one JSON parameter and are read with from_json, as the budget rows are. A serverless INSERT needs
# SELECT on the target as well as MODIFY (gate2_grants.sql).
INSERT_SQL = f"""
INSERT INTO {TABLE} (override_id, subject_kind, subject_id, subject_hash, recommendation, decision, actor, reason,
                     recorded_at)
SELECT r.override_id, r.subject_kind, r.subject_id, r.subject_hash, r.recommendation, r.decision, r.actor, r.reason,
       CAST(r.recorded_at AS TIMESTAMP)
FROM (SELECT inline(from_json(:rows_json, '{_ROW}'))) r
"""
SUBJECT_SQL = f"""
SELECT override_id, subject_kind, subject_id, subject_hash, recommendation, decision, actor, reason,
       CAST(recorded_at AS STRING) AS recorded_at
FROM {TABLE}
WHERE subject_kind = :subject_kind AND subject_id = :subject_id
ORDER BY recorded_at, override_id
LIMIT 100
"""


class WarehouseOverrideStore:
    """The kit's OverrideStore over a session factory. `session` is a callable returning the approver's OBO session with
    `query(name, sql, **params)`, as the budget store uses it."""

    def __init__(self, session: Callable[[], Any]):
        self._session = session

    def append(self, record: OverrideRecord) -> None:
        payload = json.dumps([override_row(record)])
        self._session().query("override_insert", INSERT_SQL, rows_json=payload)

    def records(self, subject_kind: str, subject_id: str) -> Sequence[OverrideRecord]:
        rows = self._session().query("override_subject", SUBJECT_SQL, subject_kind=subject_kind, subject_id=subject_id)
        return [override_from_row(dict(r)) for r in rows]
