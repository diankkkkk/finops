from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from agent_ledger.backend.models import UseCaseIn
from agent_ledger.backend.services.tracing import get_decisions, list_cases


class FakeLakebase:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def execute(self, query, params=None):
        self.calls.append((query, params))
        return self.rows


def test_trace_selector_requires_a_complete_key_value_pair():
    common = {
        "name": "Process A",
        "source_catalog": "catalog",
        "source_schema": "audit",
    }
    with pytest.raises(ValidationError):
        UseCaseIn(**common, trace_tag_key="producer.process")
    with pytest.raises(ValidationError):
        UseCaseIn(**common, trace_tag_value="retail")

    model = UseCaseIn(
        **common,
        process_path=["Operations", "Account opening", "Retail"],
        trace_tag_key="producer.process",
        trace_tag_value="retail",
    )
    assert model.process_path[-1] == "Retail"


def test_case_projection_keeps_business_and_extraction_state_separate():
    decided_at = datetime(2026, 8, 31, tzinfo=timezone.utc)
    db = FakeLakebase([
        {
            "session_id": "opaque-session-1",
            "use_case_name": "registered-process",
            "display_name": "Retail account opening",
            "process_path": ["Operations", "Onboarding", "Retail"],
            "business_key": "APP-1001",
            "initial_outcome": "refer",
            "current_outcome": "approve",
            "decision_actor": "human",
            "decided_at": decided_at,
            "requires_human": True,
            "human_review_state": "resolved",
            "decision_event_count": 2,
            "status": "COMPLETED",
            "retry_count": 0,
        }
    ])

    case = list_cases(db)[0]

    assert case.business_key == "APP-1001"
    assert case.initial_outcome == "refer"
    assert case.current_outcome == "approve"
    assert case.human_review_state == "resolved"
    assert case.status == "COMPLETED"
    assert "agent_decisions" in db.calls[0][0]


def test_decision_history_preserves_event_order_and_attributes():
    db = FakeLakebase([
        {
            "session_id": "opaque-session-1",
            "event_seq": 1,
            "actor": "agent",
            "outcome": "refer",
            "confidence": 0.82,
            "supersedes": None,
            "attributes": {"business_key": "APP-1001", "requires_human": "true"},
            "decided_at": None,
        },
        {
            "session_id": "opaque-session-1",
            "event_seq": 2,
            "actor": "human",
            "outcome": "approve",
            "confidence": None,
            "supersedes": 1,
            "attributes": {},
            "decided_at": None,
        },
    ])

    events = get_decisions("opaque-session-1", db)

    assert [event.event_seq for event in events] == [1, 2]
    assert events[1].supersedes == 1
    assert events[0].attributes["requires_human"] == "true"
