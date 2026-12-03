"""The step timing of the kit's approval transaction (review finding 10). The kit calls LakebaseApprovalExecutor.transact
for every transaction (approve, run approve, run join), so its line is named for what it times, and carries the subject
(the proposal) when the approve call site has set one. The approve-specific steps are timed at their call sites only."""

import asyncio
import logging

from fraud_false_decline_demo.backend.live import approval_state as A


class _Conn:
    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


def _executor() -> A.LakebaseApprovalExecutor:
    return A.LakebaseApprovalExecutor(connect=_Conn, segment_codes=[])


async def _operation(state):
    return "done"


def test_the_transaction_line_is_named_for_what_it_times(caplog):
    caplog.set_level(logging.INFO, logger="fraud-false-decline-demo")
    assert asyncio.run(_executor().transact(_operation)) == "done"
    [line] = [r.getMessage() for r in caplog.records if "Lakebase approval transaction" in r.getMessage()]
    assert line.startswith("Lakebase approval transaction: ") and line.endswith(" ms")
    assert "approve" not in line


def test_the_transaction_line_carries_the_subject_when_the_call_site_set_one(caplog):
    caplog.set_level(logging.INFO, logger="fraud-false-decline-demo")
    with A.approval_subject("prop-20261105-2"):
        asyncio.run(_executor().transact(_operation))
    [line] = [r.getMessage() for r in caplog.records if "Lakebase approval transaction" in r.getMessage()]
    assert line.startswith("Lakebase approval transaction prop-20261105-2: ") and line.endswith(" ms")


def test_the_subject_does_not_leak_past_its_call_site(caplog):
    caplog.set_level(logging.INFO, logger="fraud-false-decline-demo")
    with A.approval_subject("prop-1"):
        pass
    asyncio.run(_executor().transact(_operation))
    lines = [r.getMessage() for r in caplog.records if "Lakebase approval transaction" in r.getMessage()]
    assert lines and "prop-1" not in lines[-1]
