"""Unit tests for the human-disposition rules (``kyc.core.disposition``) and the writer's contract.

A review produces a machine verdict; a person then disposes of it. These lock what a person MAY conclude,
what their conclusion means for the verdict that stands, and the one thing no signature may authorise.

Run: ``python3 -m pytest modules/kyc/tests/test_kyc_disposition.py``.
"""
from __future__ import annotations

import pytest

from kyc.core.disposition import (CONCUR, DISPOSITION_OUTCOMES, OVERRIDE, REQUEST_INFO, REROUTE,
                                  SENIOR_APPROVAL, concludes_review, override_refusal, reopens_diligence,
                                  resulting_verdict)


# ── which verdict stands afterwards ───────────────────────────────────────────────
def test_concurring_leaves_the_machine_verdict_in_place():
    """Agreeing with a decision does not restate it. Requiring the reviewer to retype the verdict invites a
    transcription error on the one value that matters."""
    assert resulting_verdict(outcome=CONCUR, system_decision="review", human_decision=None) == "review"


def test_an_override_replaces_the_verdict_with_the_one_stated():
    assert resulting_verdict(outcome=OVERRIDE, system_decision="review", human_decision="clear") == "clear"


def test_an_override_that_states_no_verdict_is_refused():
    """An override that does not say what it overrides TO is not a decision. Defaulting it — to reject, say
    — would let an unstated intention decide a customer's outcome."""
    with pytest.raises(ValueError, match="must state the verdict"):
        resulting_verdict(outcome=OVERRIDE, system_decision="review", human_decision=None)


def test_an_override_to_a_verdict_outside_the_contract_is_refused():
    """The human speaks the same vocabulary the machine writes. 'approved' is not a cdd_decision, and
    accepting it would put a value in the record no downstream reader understands."""
    with pytest.raises(ValueError, match="must state the verdict"):
        resulting_verdict(outcome=OVERRIDE, system_decision="review", human_decision="approved")


def test_a_senior_approval_does_not_change_the_verdict_it_signs():
    """A second signature confirms a decision already reached; it is not a fresh decision."""
    assert resulting_verdict(outcome=SENIOR_APPROVAL, system_decision="clear",
                             human_decision=None) == "clear"


def test_an_unknown_outcome_is_refused():
    with pytest.raises(ValueError, match="disposition outcome must be one of"):
        resulting_verdict(outcome="approve", system_decision="review", human_decision=None)


def test_disposing_of_a_verdict_outside_the_contract_is_refused():
    with pytest.raises(ValueError, match="machine verdict being disposed of"):
        resulting_verdict(outcome=CONCUR, system_decision="onboard", human_decision=None)


# ── which outcomes CLOSE the review ──────────────────────────────────────────────
def test_concur_override_and_senior_approval_conclude_the_review():
    for outcome in (CONCUR, OVERRIDE, SENIOR_APPROVAL):
        assert concludes_review(outcome) is True, outcome


def test_a_reroute_leaves_the_review_open():
    """A reroute changes hands; nobody has concluded anything. Marking it complete would drop the case out
    of every queue with no decision recorded — and a completed case looks handled, so the loss is silent."""
    assert concludes_review(REROUTE) is False


def test_asking_for_more_evidence_leaves_the_review_open():
    """The reviewer has said the file is not yet decidable. Treating that as a conclusion would close a case
    on the strength of somebody saying they could not close it."""
    assert concludes_review(REQUEST_INFO) is False


def test_only_a_request_for_information_sends_the_case_back_to_the_agent():
    """Two outcomes leave the review open and they mean different things: a reroute moves the case between
    PEOPLE, so there is nothing more for the agent to do, while a request for information says the EVIDENCE
    is insufficient — which only more diligence can answer. Collapsing them would either re-run the agent
    for a case that just changed hands, or fail to re-run it for one that needs it."""
    assert reopens_diligence(REQUEST_INFO) is True
    for outcome in (CONCUR, OVERRIDE, REROUTE, SENIOR_APPROVAL):
        assert reopens_diligence(outcome) is False, outcome


def test_every_contract_outcome_states_whether_it_reopens_the_diligence():
    for outcome in DISPOSITION_OUTCOMES:
        assert isinstance(reopens_diligence(outcome), bool)


def test_asking_for_more_evidence_does_not_restate_the_verdict():
    """A request for information is not an override. The machine's verdict stands until the agent's NEXT
    review produces its own — recorded as its own row, so both passes are in the audit trail."""
    assert resulting_verdict(outcome=REQUEST_INFO, system_decision="review",
                             human_decision=None) == "review"


def test_every_contract_outcome_has_a_stated_lifecycle_effect():
    """A new outcome added to the contract must be classified deliberately as concluding or not. Without
    this, one added later defaults to whatever the implementation happens to do."""
    for outcome in DISPOSITION_OUTCOMES:
        assert isinstance(concludes_review(outcome), bool)


# ── the one thing no signature may authorise ──────────────────────────────────────
def test_a_statutory_prohibition_cannot_be_overridden_to_clear():
    """AMLR forbids the relationship with a confirmed sanctioned party. The reviewer is not exercising
    discretion the law grants them — they would be overruling the law — so this is refused however senior
    they are."""
    refusal = override_refusal(system_decision="fail", human_decision="clear",
                               statutory_block="confirmed active sanctions match")
    assert refusal and "cannot be overridden" in refusal


def test_a_statutory_prohibition_may_still_be_concurred_with():
    """Signing off the prohibited case is the normal path: the reviewer confirms the machine was right."""
    assert override_refusal(system_decision="fail", human_decision="fail",
                            statutory_block="confirmed active sanctions match") is None
    assert override_refusal(system_decision="fail", human_decision=None,
                            statutory_block="confirmed active sanctions match") is None


def test_a_fail_with_no_statutory_block_is_a_reviewer_s_to_change():
    """Not every fail is prohibited by statute. A verdict reached on judgement can be revisited on
    judgement — otherwise every adverse decision becomes permanent by accident."""
    assert override_refusal(system_decision="fail", human_decision="clear",
                            statutory_block=None) is None


def test_a_reviewer_may_always_be_more_conservative():
    """Rejecting a customer the machine cleared needs no permission — the control is one-directional, the
    same property the compliance gate has."""
    assert override_refusal(system_decision="clear", human_decision="fail",
                            statutory_block=None) is None


def test_a_statutory_block_on_a_non_fail_verdict_fails_loud():
    """The caller's inputs contradict each other: a prohibition must have produced a fail. Quietly allowing
    it would mean deciding a case on evidence nobody can reconstruct."""
    with pytest.raises(ValueError, match="inconsistent case"):
        override_refusal(system_decision="clear", human_decision="clear",
                         statutory_block="confirmed active sanctions match")


# ── the writer's own refusals, before any I/O ─────────────────────────────────────
class _ExplodingWarehouse:
    """Any query means a guard did not fire first — the test fails loud rather than silently passing."""
    def __getattr__(self, name):
        raise AssertionError(f"the warehouse was touched (.{name}) — a guard did not fire first")


def _write(**kwargs):
    from kyc.persist_live import write_disposition_live
    defaults = {"catalog": "cat", "warehouse_id": "w1", "cdd_id": "CDD-1", "outcome": CONCUR,
                "reviewer": "reviewer@bank.example", "rationale": "Checked the pack; agree.",
                "workspace_client": _ExplodingWarehouse()}
    return write_disposition_live(**{**defaults, **kwargs})


def test_a_disposition_without_a_rationale_is_refused_before_any_write():
    """A disposition with no stated reason cannot be reviewed by anybody afterwards, which is the purpose of
    recording it."""
    with pytest.raises(ValueError, match="rationale required"):
        _write(rationale="   ")


def test_a_disposition_without_a_reviewer_is_refused_before_any_write():
    """An unattributed sign-off is not a sign-off (AMLR Art. 77)."""
    with pytest.raises(ValueError, match="reviewer required"):
        _write(reviewer="")


def test_a_disposition_with_no_verdict_to_dispose_of_is_refused():
    with pytest.raises(ValueError, match="cdd_id required"):
        _write(cdd_id="")


def test_the_writer_never_puts_a_person_into_the_machine_s_routing_column():
    """``cdd_records.reviewer`` is MACHINE routing metadata — which escalation queue the gate sent the case
    to — and its contract comment says so explicitly. The human sign-off belongs exclusively to
    ``cdd_dispositions.reviewed_by``.

    Writing a person's name there does two kinds of damage at once: it destroys the routing fact (an
    auditor can no longer see which queue handled the case) and it puts a human's judgement into the
    machine's row, which is exactly the mixing rule 7 exists to prevent. Asserted against the SOURCE
    because the alternative is a live warehouse: the UPDATE this writer issues must not mention the
    column at all."""
    import inspect

    from kyc.persist_live import write_disposition_live

    src = inspect.getsource(write_disposition_live)
    update = src[src.index("UPDATE"):]
    assert "reviewer" not in update.split("WHERE")[0], (
        "the status UPDATE assigns cdd_records.reviewer — that column is the gate's routing target, not "
        "the person who signed off; the human belongs on cdd_dispositions.reviewed_by")


def test_a_case_already_concluded_cannot_be_concluded_again():
    """Two reviewers opening the same case both read it as undecided and both signed it.

    Nothing in the record then says which of two contradictory conclusions stands, and which of two
    disagreeing humans is right is not a question code can answer — so the second is refused rather than
    merged. Tested on the RULE rather than on the writer's source text, because a rule that reads correctly
    and computes the wrong answer is exactly the failure this is guarding against.
    """
    from kyc.core.disposition import duplicate_conclusion_refusal

    # No prior conclusion — nothing to duplicate.
    assert duplicate_conclusion_refusal(outcome="concur", prior_outcome=None, prior_reviewer=None,
                                        reviewer="a@bank.example") is None

    for outcome in ("concur", "override"):
        for prior in ("concur", "override"):
            refusal = duplicate_conclusion_refusal(outcome=outcome, prior_outcome=prior,
                                                   prior_reviewer="first@bank.example",
                                                   reviewer="second@bank.example")
            assert refusal and prior in refusal, (
                f"a {outcome!r} on a verdict already concluded as {prior!r} was allowed — two decisions on "
                f"one verdict with nothing to say which stands")

    # A reroute and a request for evidence conclude nothing, so several may follow one another — and they may
    # follow a conclusion too, which is how a closed case is re-opened for more work.
    for outcome in ("reroute", "request_info"):
        assert duplicate_conclusion_refusal(outcome=outcome, prior_outcome="concur",
                                            prior_reviewer="first@bank.example",
                                            reviewer="second@bank.example") is None, (
            f"{outcome!r} concludes nothing, so it cannot be a duplicate conclusion")


def test_a_senior_signature_is_allowed_on_top_of_a_first_line_conclusion():
    """Four-eyes review REQUIRES a second signature, so the duplicate guard must not refuse one.

    This is the regression the guard introduced on its first attempt: counting senior_approval as a
    conclusion like any other meant the MLRO signing a case an analyst had concurred was refused as a
    duplicate — the control the second signature exists for could never be satisfied (AMLR Art. 42).
    """
    from kyc.core.disposition import duplicate_conclusion_refusal

    for prior in ("concur", "override"):
        assert duplicate_conclusion_refusal(outcome="senior_approval", prior_outcome=prior,
                                            prior_reviewer="analyst@bank.example",
                                            reviewer="mlro@bank.example") is None, (
            f"a senior signature on a verdict concluded by somebody else was refused — no case could ever "
            f"satisfy the four-eyes control it needs (prior outcome {prior!r})")


def test_a_senior_signature_must_come_from_a_second_person():
    """A four-eyes control one person can satisfy twice has the form of the control and none of its substance.

    Identity is compared case-insensitively on the trimmed string, because one person typing their address
    two ways is one person, and treating them as two defeats the control with a keystroke.
    """
    from kyc.core.disposition import duplicate_conclusion_refusal

    for same in ("analyst@bank.example", "Analyst@Bank.Example", "  analyst@bank.example  "):
        refusal = duplicate_conclusion_refusal(outcome="senior_approval", prior_outcome="concur",
                                               prior_reviewer="analyst@bank.example", reviewer=same)
        assert refusal and "second person" in refusal, (
            f"{same!r} signed off their own conclusion as the senior approver — one person satisfied a "
            f"two-person control")

    # And a senior signature cannot follow another senior signature: the control asks for a second pair of
    # eyes, not an unbounded queue of them.
    assert duplicate_conclusion_refusal(outcome="senior_approval", prior_outcome="senior_approval",
                                        prior_reviewer="mlro@bank.example",
                                        reviewer="other@bank.example"), (
        "a third signature was allowed — nothing then says which senior sign-off is the one that counts")


def test_a_case_cannot_be_cleared_while_mandatory_diligence_is_missing():
    """The CDD minimum is not a matter of judgement — a reviewer cannot decide that absent work was done.

    A reviewer's discretion is over what evidence MEANS: a name resembling a designation, a PEP relationship,
    a source of wealth that reads thin. Whether the diligence happened at all is a fact, and a case missing
    one of AMLR Arts. 20-24's minimum has nothing for a person to judge. Clearing it records diligence that
    never happened.
    """
    from kyc.core.disposition import unevidenced_clear_refusal

    gaps = ["identity has not been verified (no passed verification of an identity document)"]

    refusal = unevidenced_clear_refusal(human_decision="clear", missing_diligence=gaps)
    assert refusal and "identity has not been verified" in refusal, (
        "a case with no verified identity was cleared — no relationship may begin before verification "
        "(AMLR Art. 23)")

    # Every OTHER conclusion stays open. The reviewer may reject, hold the case in review, or send it back —
    # refusing those would leave a case with missing evidence undisposable, which is worse than the defect.
    for verdict in ("review", "fail", None):
        assert unevidenced_clear_refusal(human_decision=verdict, missing_diligence=gaps) is None, (
            f"a {verdict!r} was refused for missing evidence — only a CLEAR begins a relationship")

    # A fully evidenced file clears. The way past the refusal is to obtain the evidence, which only works if
    # having it is enough.
    assert unevidenced_clear_refusal(human_decision="clear", missing_diligence=[]) is None
    assert unevidenced_clear_refusal(human_decision="clear", missing_diligence=["", "  "]) is None, (
        "a blank gap string refused a clear — an empty reason is not a missing fact")


def test_each_refusal_is_its_own_type_so_the_endpoint_can_answer_differently():
    """The three refusals ask the reviewer for three different things, so they cannot share one status code.

    Already-decided (409) means somebody else concluded it. Four-eyes (409) means the case is NOT decided and
    needs a colleague. Missing diligence (422) means the submission cannot be recorded as made. None may be a
    ValueError, which the endpoint maps to "correct your input" — a case a colleague decided is not the
    reviewer's mistake.
    """
    from kyc.core.disposition import AlreadyDisposed, FourEyesRefusal, MandatoryDiligenceMissing

    for exc in (AlreadyDisposed, FourEyesRefusal, MandatoryDiligenceMissing):
        assert issubclass(exc, Exception) and not issubclass(exc, ValueError), (
            f"{exc.__name__} must not be a ValueError — the endpoint maps ValueError to 422 with "
            f"'correct your input', which misstates why each of these was refused")
    assert len({AlreadyDisposed, FourEyesRefusal, MandatoryDiligenceMissing}) == 3


def test_the_endpoint_answers_each_refusal_with_the_status_that_describes_it():
    """The three refusals must not collapse into one status code, or the screen tells the reviewer the wrong
    thing to do: correct your input, wait for a colleague, and fetch a colleague are different instructions.
    """
    import inspect

    from kyc.app import reviews

    src = inspect.getsource(reviews.decide_review)
    for name, code in (("AlreadyDisposed", "409"), ("FourEyesRefusal", "409"),
                       ("MandatoryDiligenceMissing", "422")):
        assert f"except {name}" in src, f"the endpoint does not distinguish {name}"
        at = src.index(f"except {name}")
        assert code in src[at:at + 500], f"{name} is not answered with {code}"
    # And each must be caught BEFORE the generic ValueError handler, or the specific status is unreachable.
    assert src.index("except ValueError") > max(
        src.index("except AlreadyDisposed"), src.index("except FourEyesRefusal"),
        src.index("except MandatoryDiligenceMissing")), (
        "a specific refusal is handled after `except ValueError`, so its status code can never be sent")


def test_the_slow_agent_resume_runs_in_the_background_not_in_the_request():
    """A request_info resume re-runs the whole agent — minutes of model calls. Waited for inside the HTTP
    request it 502s at the gateway's ~60s limit, and a 502 tells the reviewer nothing was recorded when the
    decision already stands. So the governed WRITE stays in the request (its result is the reply), and only
    the trace-only resume is deferred to a background task.
    """
    import inspect

    from kyc.app import reviews

    src = inspect.getsource(reviews.decide_review)
    # The resume must be handed to a background task, never awaited in the request.
    assert "background.add_task(_resume_review_graph" in src, (
        "the slow agent resume is not deferred to the background — a request_info decision will 502")
    assert "await _resume_review_graph" not in src, (
        "the resume is still awaited inside the request, so it will hit the gateway timeout")
    # The governed write must NOT be backgrounded — its result is what the reviewer's reply carries, and it
    # must be true before the response returns.
    assert "await asyncio.to_thread(\n            write_disposition_live" in src or \
           "write_disposition_live," in src[:src.index("background.add_task")], (
        "the governed write must complete IN the request, before the reply — only the resume is deferred")
    # The endpoint must accept a BackgroundTasks parameter for FastAPI to inject one.
    assert "BackgroundTasks" in inspect.signature(reviews.decide_review).parameters.__str__() or \
           "background" in inspect.signature(reviews.decide_review).parameters, (
        "decide_review takes no BackgroundTasks parameter, so it cannot schedule background work")


def test_the_writer_checks_the_cdd_minimum_on_the_verdict_that_will_stand():
    """A concur on a machine 'clear' onboards the customer exactly as an override to 'clear' does.

    Keyed on the OUTCOME word rather than on the resulting verdict, the check would guard the rarer path
    (override) and leave the commoner one (concur) open — so the condition must read the verdict that stands.

    Asserted on the source because the alternative is a live warehouse: what must hold is that the refusal is
    reached from ``verdict_now``, and only for a clear.
    """
    import inspect

    from kyc.persist_live import write_disposition_live

    src = inspect.getsource(write_disposition_live)
    assert 'if verdict_now == "clear":' in src, (
        "the CDD-minimum check does not key on the verdict that will STAND, so a concur on a machine clear "
        "bypasses it entirely")
    at = src.index('if verdict_now == "clear":')
    guard = src[at:at + 900]
    assert "missing_mandatory_diligence" in guard and "unevidenced_clear_refusal" in guard, (
        "the clear branch does not read the facts and apply the refusal")
    assert "MandatoryDiligenceMissing" in guard, "the refusal is not raised as its own type"
    # After the statutory rule, so a sanctioned party is refused for the right reason.
    assert src.index("override_refusal(") < at, (
        "the CDD-minimum check runs before the statutory rule, so a sanctioned customer would be told their "
        "paperwork is incomplete rather than that the law forbids the relationship")


def test_the_minimum_is_the_cdd_floor_and_not_the_gate_s_whole_block_list():
    """Refusing every reason the gate blocks on would delete the reviewer's job.

    A PEP hit, adverse media, a thin source of wealth, a wealth-lane sign-off: all are judgements a human is
    there to make. The refusal covers only whether the work was PERFORMED — identity, address, the mandatory
    screens, the risk score, and a legal entity's ownership.
    """
    import inspect

    from kyc.persist_live import missing_mandatory_diligence

    src = inspect.getsource(missing_mandatory_diligence)
    for fact in ("customer_identity_verifications", "documents", "screening_checks",
                 "customer_risk_profiles", "beneficial_owners"):
        assert fact in src, f"the CDD minimum does not read {fact}, so that part of it is never checked"
    # It must read the mandatory battery from policy rather than listing screens itself, or the two drift.
    assert "MANDATORY_SCREEN_TYPES" in src, (
        "the screen battery is named locally instead of read from policy — a battery change would then be "
        "enforced by the gate and not by this refusal")
    # And it must NOT refuse on a judgement.
    for judgement in ("match_status", "'hit'", "source_of_wealth", "risk_classification"):
        assert judgement not in src, (
            f"{judgement} appears in the CDD-minimum check — that is a judgement the reviewer is there to "
            f"make, and refusing it removes their discretion entirely")


def test_the_ownership_minimum_reads_the_subject_type_and_fails_closed_without_it():
    """Beneficial ownership is a company's minimum, not a person's — and an UNKNOWN type is neither.

    Demanding owners of a natural person would refuse a clear that is perfectly evidenced; assuming a person
    when the type is unknown would clear an unowned company with no ownership check at all. So the type is
    read from the verdict row's own snapshot (``customer_type_reviewed``, the only place it exists for an
    applicant not yet in the customer master), and an absent one is a GAP rather than a pass.
    """
    import inspect

    from kyc.persist_live import missing_mandatory_diligence, write_disposition_live

    src = inspect.getsource(missing_mandatory_diligence)
    assert 'customer_type == "legal_entity"' in src, (
        "the ownership minimum does not key on the subject type, so it applies to natural persons too")
    assert "elif customer_type is None:" in src, (
        "an unknown subject type is treated as 'not a company' — an unowned entity would clear with no "
        "ownership check performed at all (fail-open)")
    # It must not be re-derived from the segment: a corporate lane holds individuals. Checked on the CODE
    # rather than the whole source, since the comments explain exactly this and would match either way.
    code = "\n".join(ln for ln in src.splitlines() if not ln.lstrip().startswith("#"))
    assert "segment" not in code, (
        "the ownership minimum reads the segment — a director onboarded alongside their company is in the "
        "corporate lane and is still a natural person")

    caller = inspect.getsource(write_disposition_live)
    assert "customer_type_reviewed" in caller, (
        "the writer does not pass the verdict's own subject-type snapshot, so the check cannot know whether "
        "ownership was required")


def test_the_current_cdd_view_exposes_the_verdict_that_actually_stands():
    """A customer a reviewer cleared must read as cleared to everything downstream.

    ``cdd_decision`` is the machine's as-found verdict and is never rewritten, so a human-cleared customer
    still reads 'review' there. A refresh cohort filtering on it matches neither the cleared branch nor the
    open one, and the customer drops out of every later sanctions sweep — silently, because a missing row
    looks like nothing to do.
    """
    from pathlib import Path

    views = Path(__file__).resolve().parents[3] / "data_model" / "ddl" / "99_views.py"
    sql = views.read_text()
    at = sql.index("v_cdd_current")
    body = sql[at:at + 2000]
    assert "effective_decision" in body, (
        "v_cdd_current does not expose the verdict that stands, so no downstream reader can ask for it")
    assert "cdd_dispositions" in body, "the view never joins the human's conclusion"
    assert "coalesce(d.human_decision, c.cdd_decision)" in body, (
        "effective_decision is not the human's verdict falling back to the machine's")
    # The machine's verdict must survive alongside it — rule 7, and an auditor is entitled to see it.
    assert "EXCEPT(rn)" in body, "the view no longer carries the record's own columns"

    dispatch = (Path(__file__).resolve().parents[1] / "notebooks" / "refresh_dispatch.py").read_text()
    assert "cc.effective_decision='clear'" in dispatch, (
        "the list-change cohort still filters on the machine verdict, so a human-cleared customer is never "
        "re-screened when a designation lands on them")


def test_only_a_concluding_outcome_closes_the_case():
    """A reroute and a request for information conclude NOTHING, so neither may mark the case complete.

    This is the difference between a case that comes back and one that is closed. A reviewer sending a file
    back for more evidence, or handing it to a colleague, is still owed a decision — marked complete, the
    request would be answered by a case nobody looks at again and the agent would never be asked to do the
    work.

    Asserted on the source because the alternative is a live warehouse: what must hold is that the status
    UPDATE is GUARDED by whether the outcome concludes, rather than issued unconditionally.
    """
    import inspect

    from kyc.core.disposition import DISPOSITION_OUTCOMES, concludes_review
    from kyc.persist_live import write_disposition_live

    src = inspect.getsource(write_disposition_live)
    before_update = src[:src.index("UPDATE")]
    assert "if concludes" in before_update, (
        "the status UPDATE is not guarded by whether the outcome concludes the review, so a reroute or a "
        "request for more evidence would close a case that is still owed a decision")

    # And the vocabulary still separates them — making every outcome concluding would satisfy the guard above
    # while destroying the property it protects.
    assert not concludes_review("reroute"), "a reroute concludes nothing: the case changed hands"
    assert not concludes_review("request_info"), "a request for more evidence concludes nothing"
    assert any(concludes_review(o) for o in DISPOSITION_OUTCOMES), (
        "no outcome concludes a review — nothing could ever be closed")


# ── the human review node: a pause, never an authority ────────────────────────────
def test_the_review_node_records_what_was_submitted_without_deciding_anything():
    """The node's job is to SUSPEND and record. The prior art this pattern comes from turned
    ``approved=False`` into ``reject`` inside the node — an unstated intention deciding a customer's
    outcome. Ours must hand the submission on untouched and let the resolver refuse what it cannot act on."""
    import inspect

    from kyc.agent import review

    src = inspect.getsource(review.human_review)
    # no outcome vocabulary is produced here
    for verdict in ('"reject"', "'reject'", '"clear"', "'clear'", '"fail"', "'fail'"):
        assert verdict not in src, (
            f"the review node names {verdict} — it must not derive a verdict; resolve_verdict and "
            f"kyc.core.disposition decide what stands")
    assert "interrupt(" in src, "the review node must suspend the graph, not run through"


def test_a_case_cannot_route_itself_away_from_a_human():
    """Whether a person is required is the GATE's judgement, carried on state by the caller. If the router
    read the agent's own recommendation, a review could conclude 'onboard' and thereby skip the oversight
    that exists to check that conclusion."""
    import inspect

    from kyc.agent import chat_graph, headless_graph

    for router in (headless_graph._route_after_conclude, chat_graph._route_after_record):
        src = inspect.getsource(router)
        # The docstring explains WHY the recommendation is not read, so the word legitimately appears there.
        # Assert on the executable body only — comments describing a rule must not be able to break it.
        body = src.split('"""')[-1]
        assert "awaiting_human_review" in body, f"{router.__name__} does not read the gate's flag"
        assert "recommendation" not in body, (
            f"{router.__name__} reads the agent's own recommendation — a case must not be able to decide "
            f"whether it needs a reviewer")


def test_the_escalated_entry_point_needs_findings_not_just_a_flag():
    """A case entering the review path directly skips the diligence, which is right only when the diligence
    ALREADY RAN. Keyed on the findings being present as well as the flag, so a fresh case with the flag set
    by mistake still gets reviewed rather than being handed to a person with an empty file."""
    import inspect

    from kyc.agent import headless_graph

    src = inspect.getsource(headless_graph.build_batch_cdd_graph)
    assert "set_conditional_entry_point" in src
    assert "analyst_findings" in src, (
        "the escalated entry point does not check that findings exist — an empty case could be routed "
        "straight to a reviewer with nothing to read")


def test_an_escalated_case_enters_at_the_briefing_not_at_the_bare_pause():
    """The case pack is part of the review path, not a by-product of the review that preceded it. A case
    entering straight at the pause would reach a reviewer with no briefing at all — which is exactly the
    batch-reviewed customer, since its verdict is written long after its review's graph ended."""
    import inspect

    from kyc.agent import headless_graph

    src = inspect.getsource(headless_graph.build_batch_cdd_graph)
    entry = src[src.index("set_conditional_entry_point"):src.index("add_conditional_edges")]
    assert "assemble_case_pack" in entry
    assert '"human_review": "human_review"' not in entry, (
        "an escalated case enters directly at the pause, so its reviewer gets no briefing")


# ── the briefing: a reading aid that degrades loudly, never evidence ───────────────
def test_the_briefing_says_so_when_it_could_not_be_written():
    """A reviewer seeing no summary cannot tell an unremarkable case from a failed one, and those call for
    opposite reactions. So the failure is stated in the field the reviewer reads, not left as an empty
    string — and the case stays fully reviewable either way, because the facts come from the record."""
    from kyc.agent.review import make_assemble_case_pack

    class _Failing:
        def invoke(self, _messages):
            raise RuntimeError("endpoint unavailable")

    out = make_assemble_case_pack(_Failing())({"messages": ["anything"], "customer_id": "C1"})
    assert out["case_narrative"] == ""
    assert out["case_narrative_status"].startswith("unavailable")
    assert "RuntimeError" in out["case_narrative_status"]


def test_an_empty_briefing_is_treated_as_a_failure_not_as_a_summary():
    """A model that returns nothing has not summarised the case. Passing that through would put a blank
    narrative in front of a reviewer with a status claiming it was generated."""
    from kyc.agent.review import make_assemble_case_pack

    class _Silent:
        def invoke(self, _messages):
            return type("M", (), {"content": "   "})()

    out = make_assemble_case_pack(_Silent())({"messages": ["anything"]})
    assert out["case_narrative_status"].startswith("unavailable")


def test_a_review_with_no_transcript_briefs_nothing_rather_than_inventing_one():
    from kyc.agent.review import make_assemble_case_pack

    class _Exploding:
        def invoke(self, _messages):
            raise AssertionError("the model was called with no transcript to summarise")

    out = make_assemble_case_pack(_Exploding())({"messages": []})
    assert out["case_narrative"] == ""
    assert "no transcript" in out["case_narrative_status"]


def test_the_briefing_prompt_forbids_filling_a_gap_with_a_plausible_fact():
    """The reviewer acts on this. A summary that smooths over what was never established is worse than no
    summary at all, so the instruction is explicit — and 'no records found' has to be named as the POSITIVE
    finding it is, or a clean screen reads as a gap."""
    from kyc.agent.review import _NARRATIVE_PROMPT

    assert "never" in _NARRATIVE_PROMPT and "fill a gap" in _NARRATIVE_PROMPT
    assert "POSITIVE finding" in _NARRATIVE_PROMPT
    assert "The reviewer decides" in _NARRATIVE_PROMPT


# ── the resume: three outcomes, one of which is more work ──────────────────────────
def test_a_concluded_review_ends_the_graph():
    from kyc.agent.review import route_after_human_decision

    for outcome in ("concur", "override", "senior_approval"):
        assert route_after_human_decision(
            {"human_decision": {"outcome": outcome}, "review_rounds": 1}) == "__end__", outcome


def test_a_reroute_ends_the_run_because_the_agent_has_nothing_more_to_do():
    """The case is still owed a decision, but by a different PERSON. Re-running the agent would spend a
    second review on a file nobody said was incomplete."""
    from kyc.agent.review import route_after_human_decision

    assert route_after_human_decision(
        {"human_decision": {"outcome": "reroute"}, "review_rounds": 1}) == "__end__"


def test_a_request_for_more_evidence_goes_back_to_the_analyst():
    """The branch that makes this a workflow rather than a traced pause. Without it a reviewer can only
    accept or refuse what the agent already produced."""
    from kyc.agent.review import route_after_human_decision

    assert route_after_human_decision(
        {"human_decision": {"outcome": "request_info"}, "review_rounds": 1}) == "analyst"


def test_an_unrecognised_submission_stops_rather_than_re_running_the_review():
    """A payload the graph does not understand is a reason to let a person look, not to spend another round
    of model calls. Fail-closed in the direction of doing less, since the governed decision is already
    recorded either way."""
    from kyc.agent.review import route_after_human_decision

    for decision in ({}, {"outcome": ""}, {"outcome": "approve"}, {"raw": "yes"}):
        assert route_after_human_decision({"human_decision": decision}) == "__end__", decision


def test_the_re_review_loop_is_bounded():
    """A reviewer-driven loop must still terminate. Past the ceiling the request is recorded as a governed
    disposition — nothing is lost — but the agent is not run again, because a file needing a third round is
    telling you it cannot be settled by more automated diligence."""
    from kyc.agent.review import MAX_REVIEW_ROUNDS, make_apply_human_decision, route_after_human_decision

    at_ceiling = {"human_decision": {"outcome": "request_info", "rationale": "still not enough"},
                  "review_rounds": MAX_REVIEW_ROUNDS, "cdd_id": "CDD-1"}
    assert route_after_human_decision(at_ceiling) == "__end__"
    # and the node says WHY, in the transcript, so the trace shows the refusal rather than a silent stop
    out = make_apply_human_decision()(at_ceiling)
    assert out["conversation_complete"] is True
    assert "need to be resolved by a person" in out["messages"][0].content


def test_a_request_for_more_evidence_reopens_the_case_it_was_closing():
    """The previous pass concluded and recorded its findings. Left as they are the analyst would run once and
    fall straight back out through the same closing edge, so a re-review would produce nothing."""
    from kyc.agent.review import make_apply_human_decision

    out = make_apply_human_decision()({
        "human_decision": {"outcome": "request_info", "reviewer": "a@b.example",
                           "rationale": "Resolve the ownership chain to natural persons."},
        "review_rounds": 1, "cdd_id": "CDD-1"})
    assert out["conversation_complete"] is False
    assert out["analyst_findings"] == {}
    assert out["awaiting_human_review"] is False
    # the reviewer's ask reaches the agent verbatim — it is the instruction, not just a rationale. Asserted
    # across the whole batch rather than at a fixed index: the re-review brief travels beside it.
    assert any("Resolve the ownership chain to natural persons." in m.content for m in out["messages"])


def test_a_re_review_is_told_the_applicant_has_gone():
    """A re-review can be requested days after the conversation ended, and the agent re-enters under the
    CONVERSATIONAL prompt — so without being told otherwise it writes `<say>` text for a customer who left,
    and may ask them to upload something. Nobody is listening: the text is discarded and the request can never
    be answered, so a case could stall on evidence that was never going to arrive.

    The brief re-frames the audience. It arrives as a SystemMessage beside the reviewer's ask, so the original
    prompt (message[0], which the graph keys on) is untouched and the lane rules still hold."""
    from langchain_core.messages import SystemMessage

    from kyc.agent.review import _RE_REVIEW_BRIEF, make_apply_human_decision

    out = make_apply_human_decision()({
        "human_decision": {"outcome": "request_info", "reviewer": "a@b.example",
                           "rationale": "Re-run the registry lookup."},
        "review_rounds": 1, "cdd_id": "CDD-1"})
    assert isinstance(out["messages"][0], SystemMessage), (
        "the re-review carries no brief, so the agent still believes it is mid-conversation")
    # the three things that are actually different now
    assert "<say>" in _RE_REVIEW_BRIEF and "Do NOT use" in _RE_REVIEW_BRIEF
    assert "Do NOT ask the applicant" in _RE_REVIEW_BRIEF, (
        "nothing stops the agent asking for a document nobody can supply")
    assert "the reviewer is entitled to all of it" in _RE_REVIEW_BRIEF, (
        "the agent is still hiding screening detail from the person who asked to see it")
    # and it must still close the same way, or the pass produces no verdict
    assert "<decision>" in _RE_REVIEW_BRIEF


def test_the_re_review_brief_does_not_push_the_agent_toward_a_different_answer():
    """A second pass that could not resolve the gap must be free to reach the same verdict. A brief that
    implied a new conclusion was expected would manufacture one — the worst possible outcome, since the
    reviewer would read it as newly established evidence."""
    from kyc.agent.review import _RE_REVIEW_BRIEF

    assert "may well be the same one" in _RE_REVIEW_BRIEF
    for pushy in ("different verdict", "change your", "reconsider your conclusion"):
        assert pushy not in _RE_REVIEW_BRIEF.replace(
            "manufacturing a different verdict", ""), pushy


def test_the_human_step_never_derives_a_verdict_from_the_submission():
    """The node reports what a person decided; kyc.core.disposition and the governed writer decide what that
    MEANS. A node that mapped an outcome onto a verdict would be a second implementation of the rules, free
    to disagree with the one an auditor reads."""
    import inspect

    from kyc.agent import review

    body = inspect.getsource(review.make_apply_human_decision)
    for verdict in ('"clear"', '"fail"', '"reject"', '"onboard"'):
        assert verdict not in body, f"the resume node names {verdict} — it must not decide anything"


def test_the_verdict_writer_returns_everything_the_work_list_needs():
    """The review work list is built from what persist_live_decision RETURNS. It first shipped returning
    neither the customer nor the depth, so every live verdict enqueued as an incomplete row, the enqueue
    refused it, and the failure was swallowed by a best-effort try — a case in the governed record that no
    reviewer could see. Found only by driving a real walk-in.

    Asserted on the return statement's source: constructing the real dict needs a warehouse, and the defect
    was a missing KEY, which is visible in the code."""
    import inspect

    from kyc.persist_live import persist_live_decision

    src = inspect.getsource(persist_live_decision)
    ret = src[src.rindex("return {"):]
    for field in ("cdd_id", "customer_id", "cdd_decision", "cdd_type", "routed_to", "segment"):
        assert f'"{field}"' in ret, (
            f"persist_live_decision does not return {field!r} — the caller cannot queue the verdict for "
            f"review without it, and an incomplete row is refused, so the case would be invisible to "
            f"every reviewer")


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-q"]))
