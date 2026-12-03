"""Refused approvals say why in one fixed word (403 approval_denied with `reason`), never the kit's text. Each reason is
read from the kit exception's type and where the caller stood; the kit's wording is pinned here against the vendored wheel.
my_run answers no run when Unity Catalog refuses the caller's own read of run_request, instead of a 500."""

import re

import pytest
from fins_coworker import (
    ApprovalDeniedError,
    ApprovalExpiredError,
    ProposalValidationError,
)

from fraud_false_decline_demo.backend import datasource as D

REASONS = ("not_an_approver", "auditor_hat", "not_your_run", "same_person", "expired", "stale_proposal", "refused")
APPROVE_BODY = {"proposal_hash": "0" * 64}


@pytest.mark.parametrize("reason", REASONS)
def test_the_approve_route_answers_the_reason_and_no_kit_text(client, monkeypatch, reason):
    c = client
    ds = c.app.state.datasource

    def refused(proposal_id, proposal_hash_, approver):
        raise D.ApprovalDenied(reason)

    monkeypatch.setattr(ds, "approve", refused)
    r = c.post("/api/proposals/prop-20261105-2/approve", json=APPROVE_BODY)
    assert r.status_code == 403
    assert r.json() == {"error": "approval_denied", "reason": reason}


def test_a_refusal_reason_must_come_from_the_fixed_set():
    assert D.ApprovalDenied("not_your_run").reason == "not_your_run"
    assert str(D.ApprovalDenied("auditor_hat")) == "auditor_hat"
    with pytest.raises(ValueError):
        D.ApprovalDenied("the approvers roster says no")


@pytest.mark.parametrize("error, live, auditor, reason", [
    # the live record: the roster refuses APPROVE (kit authorize -> "approver lacks approve capability")
    (ApprovalDeniedError("approver lacks approve capability"), True, False, "not_an_approver"),
    (ApprovalDeniedError("execution principal lacks approve capability"), True, False, "not_an_approver"),
    # a run: the same kit text is the run's hat (auditor) or a person who is not in the run at all
    (ApprovalDeniedError("approver lacks approve capability"), False, True, "auditor_hat"),
    (ApprovalDeniedError("approver lacks approve capability"), False, False, "not_your_run"),
    # the kit's proposer-is-approver check
    (ApprovalDeniedError("proposer and approver must be distinct attested principals"), True, False, "same_person"),
    # a proposal past its window, and a proposal that does not match its registry-bound digest
    (ApprovalExpiredError("proposal has expired"), True, False, "expired"),
    (ProposalValidationError("proposal content does not match its registry-bound digest"), True, False, "stale_proposal"),
    # anything else the kit says (an attestation failure, a non-exact envelope): the fallback
    (ApprovalDeniedError("approval is not bound to the exact proposal envelope"), True, False, "refused"),
    (ApprovalDeniedError("approver identity could not be attested"), True, False, "refused"),
])
def test_each_kit_refusal_maps_to_its_reason(error, live, auditor, reason):
    assert D._kit_refusal(error, live=live, auditor=auditor) == reason


def test_the_kit_wording_the_mapping_reads_is_still_the_pinned_wording():
    """The mapping reads the kit's text for the roster and distinct-person refusals; this fails if a kit bump changes them."""
    import inspect

    from fins_coworker import approvals

    source = inspect.getsource(approvals)
    assert 'f"{role} lacks {capability.value} capability"' in source
    assert "proposer and approver must be distinct attested principals" in source


class _Refusing:
    def query(self, tag, sql, **params):
        raise RuntimeError("[INSUFFICIENT_PERMISSIONS] User does not have SELECT on Table fraud_ops.run_request")


class _Broken:
    def query(self, tag, sql, **params):
        raise ConnectionError("warehouse down")


def _live_with(session, monkeypatch):
    ds = D.LiveDataSource.__new__(D.LiveDataSource)
    ds._cache, ds._ikey = D.ReadCache(D.WINDOWS), "caller-token-key"  # my_run reads through the per-caller cache
    monkeypatch.setattr(ds, "_obo", lambda: session)
    return ds


def test_my_run_is_no_run_when_unity_catalog_refuses_the_own_read(monkeypatch):
    run = _live_with(_Refusing(), monkeypatch).my_run("marc.leprince@databricks.com")
    assert run.state == "none"


def test_my_run_still_raises_any_other_failure(monkeypatch):
    with pytest.raises(ConnectionError):
        _live_with(_Broken(), monkeypatch).my_run("spencer.cook@databricks.com")



# Every ApprovalDeniedError the vendored kit raises (fins_coworker/approvals.py, fins_coworker_kit-1.3.0). Templates are
# copied verbatim from the kit's source with the kit's own line number; the test renders them with sample values.
KIT_DENIAL_TEMPLATES = (
    ("{role} identity could not be attested", 400, "refused"),
    ("{role} authorization could not be established", 408, "refused"),
    ("{role} lacks {capability.value} capability", 410, "capability"),
    ("proposer and approver must be distinct attested principals", 524, "same_person"),
    ("approval cannot predate the proposal", 527, "refused"),
    ("approval has an invalid type", 532, "refused"),
    ("approval is not bound to the exact proposal envelope", 547, "refused"),
    ("proposer and approver must be distinct attested principals", 549, "same_person"),
    ("approval timestamp is outside the proposal execution window", 551, "expired"),
    ("execution identity must match a distinct attested approver", 562, "refused"),
    ("quorum must be 1 or 2", 653, "refused"),
    ("quorum lock is for another proposal", 656, "refused"),
    ("quorum of {quorum} is below the locked quorum of {lock.quorum}", 658, "refused"),
    ("quorum of {quorum} needs {quorum} different approvers", 665, "refused"),
    ("execution identity must be one of the approvers", 669, "refused"),
    ("approval was not issued by this tile's approval store", 677, "refused"),
    ("approval was not issued by this tile's approval store", 679, "refused"),
)


def _render(template: str) -> str:
    return (template.replace("{role}", "approver").replace("{capability.value}", "approve")
            .replace("{lock.quorum}", "3").replace("{quorum}", "2"))


def test_the_kit_still_raises_exactly_the_denials_listed_here():
    """A kit bump that adds a raise site fails here, so the new message gets a reason before it ships."""
    import inspect

    from fins_coworker import approvals

    source = inspect.getsource(approvals)
    assert len(re.findall(r"raise ApprovalDeniedError\(", source)) == len(KIT_DENIAL_TEMPLATES) == 17
    for template, _line, _reason in KIT_DENIAL_TEMPLATES:
        assert template in source, template  # the kit's f-string text, verbatim


@pytest.mark.parametrize("template, line, reason", KIT_DENIAL_TEMPLATES)
def test_each_kit_denial_maps_to_its_reason(template, line, reason):
    """The reason for each kit message (approvals.py:line). Capability refusals depend on where the caller stood."""
    message = _render(template)
    if reason == "capability":
        for role in ("approver", "execution principal", "co-approver"):
            error = ApprovalDeniedError(f"{role} lacks approve capability")
            assert D._kit_refusal(error, live=True) == "not_an_approver", f"approvals.py:{line}"
            assert D._kit_refusal(error, live=False, auditor=True) == "auditor_hat", f"approvals.py:{line}"
            assert D._kit_refusal(error, live=False) == "not_your_run", f"approvals.py:{line}"
    else:
        assert D._kit_refusal(ApprovalDeniedError(message), live=True) == reason, f"approvals.py:{line}: {message}"


# ProposalValidationError (the kit's proposal checks, fins_coworker/approvals.py 1.3.0). Only a digest or envelope
# mismatch means the approved proposal went stale; malformed content and an undeclared tool are refused.
@pytest.mark.parametrize("message", [
    "proposal content does not match its registry-bound digest",  # approvals.py:509, the registry-bound digest
])
def test_a_digest_mismatch_is_a_stale_proposal(message):
    assert D._kit_refusal(ProposalValidationError(message), live=True) == "stale_proposal"


@pytest.mark.parametrize("message", [
    "payload contains a non-finite number",  # :67
    "payload contains a non-JSON value",  # :78
    "proposed_at must be timezone-aware",  # :98
    "payload does not match declared 'string' schema",  # :125
    "payload has missing or unexpected fields",  # :138
    "tool 'send_wire' is not declared",  # :418
    "approval requires an idempotent consequential tool with approve capability",  # :427
    "proposal has an invalid type",  # :501
    "registry lookup failed; approval halted",  # :420
])
def test_malformed_proposal_content_is_refused(message):
    assert D._kit_refusal(ProposalValidationError(message), live=True) == "refused"


def test_a_proposer_without_capability_is_refused_not_an_approver():
    assert D._kit_refusal(ApprovalDeniedError("proposer lacks approve capability"), live=True) == "refused"
