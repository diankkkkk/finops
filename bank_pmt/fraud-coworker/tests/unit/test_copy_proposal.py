"""Per-presenter runs, slice 1b: a run's proposal copy (src/agent/copy_proposal.py)."""
import json
from datetime import UTC, datetime

import pytest

from src.agent import copy_proposal as c
from src.agent.run_agent import canonical, proposal_digest

RUN = "1711f4ac-44ab-4a44-b6c1-b50a0a43cdea"
SOURCE = {
    "proposal_id": "prop-20261103-2", "created_at": "2026-11-03T01:12:00Z", "proposed_by": "agent-sp",
    "proposed_by_name": "fraud-demo-agent-sp", "agent_run_id": "job-1", "thread_id": "prop-20261103-2",
    "mlflow_trace_id": "tr-x", "segment_codes": json.dumps(["T3MXTRV", "T3OXTRV"]),
    "current_rows": canonical([{"segment_code": "T3MXTRV", "version_number": "1"}]),
    "proposed_rows": canonical([{"segment_code": "T3MXTRV", "version_number": "2"}]),
    "replay": canonical({"revenue_kept": 76868.6}), "card": "{}", "evidence_refs": json.dumps(["t4:job-9"]),
    "trail": canonical([{"seq": 1, "event": "proposal_recorded"}]), "proposal_digest": "d" * 64, "copy_check": "{}",
}


def test_copy_has_its_own_id_run_and_a_digest_over_its_own_content():
    row = c.copy_record(SOURCE, RUN, datetime(2026, 11, 3, 18, 0, tzinfo=UTC))
    assert row["proposal_id"] == "prop-20261103-2-r1711f4ac" and row["thread_id"] == row["proposal_id"]
    assert row["run_id"] == RUN and row["proposed_by"] == "agent-sp"
    evidence = json.loads(row["evidence_refs"])
    assert evidence == ["t4:job-9", "copy_of:prop-20261103-2"]
    assert row["proposal_digest"] == proposal_digest(row["proposal_id"], ["T3MXTRV", "T3OXTRV"],
                                                     json.loads(SOURCE["current_rows"]), json.loads(SOURCE["proposed_rows"]),
                                                     json.loads(SOURCE["replay"]), evidence)
    assert row["proposal_digest"] != SOURCE["proposal_digest"]
    assert json.loads(row["trail"])[-1]["event"] == "proposal_copied_for_run"


def test_a_copy_of_a_copy_keeps_one_copy_of_ref():
    first = c.copy_record(SOURCE, RUN, datetime(2026, 11, 3, tzinfo=UTC))
    again = c.copy_record({**first, "proposal_id": "prop-20261103-3"}, RUN, datetime(2026, 11, 3, tzinfo=UTC))
    assert [e for e in json.loads(again["evidence_refs"]) if e.startswith("copy_of:")] == ["copy_of:prop-20261103-3"]


def test_only_proposal_ids_are_copied():
    with pytest.raises(ValueError):
        c.copy_id("routing-1", RUN)
